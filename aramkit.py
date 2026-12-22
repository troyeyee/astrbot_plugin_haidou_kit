"""ARAMKit data client with small, polite caches.

The plugin only calls public endpoints that power https://aramkit.cn. All
endpoint details are kept in this module so a future data-source change only
needs to be handled here.
"""

from __future__ import annotations

import asyncio
import gzip
import hashlib
import json
import re
import time
import zlib
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import aiohttp

SITE_PATH = "/zh-CN/champions"
DATA_VERSION_RE = re.compile(r"data/(\d+\.\d+-\d{8}-[a-f0-9]+)")
RESOURCE_VERSION_RE = re.compile(r"resources/(\d+\.\d+-[a-f0-9]+)")
COMMUNITY_DRAGON_BASE = (
    "https://raw.communitydragon.org/latest/plugins/rcp-be-lol-game-data/global/default"
)
WEB_RATING_SALT = "aramkit-web-rating-v1"
WEB_RATING_BITS = 12

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


class AramKitError(Exception):
    """A user-facing data source error."""

    def __init__(self, message: str, code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.code = code


class TTLCache:
    """A tiny JSON cache that survives plugin reloads."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self._mem: dict[str, tuple[float, Any]] = {}
        cutoff = time.time() - 7 * 86400
        for path in self.root.glob("*.json"):
            try:
                if path.stat().st_mtime < cutoff:
                    path.unlink()
            except OSError:
                pass

    def _path(self, key: str) -> Path:
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
        return self.root / f"{digest}.json"

    def get(self, key: str, ttl: float | None) -> Any | None:
        now = time.time()
        hit = self._mem.get(key)
        if hit is not None:
            ts, value = hit
            if ttl is None or now - ts < ttl:
                return value
        path = self._path(key)
        if not path.exists():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            ts = float(payload.get("ts", 0))
            if ttl is not None and now - ts >= ttl:
                return None
            value = payload.get("value")
            self._mem[key] = (ts, value)
            return value
        except (OSError, ValueError, TypeError):
            return None

    def set(self, key: str, value: Any) -> None:
        ts = time.time()
        self._mem[key] = (ts, value)
        try:
            self._path(key).write_text(
                json.dumps({"ts": ts, "value": value}, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError:
            pass

    def invalidate(self, key: str) -> None:
        self._mem.pop(key, None)
        try:
            self._path(key).unlink(missing_ok=True)
        except OSError:
            pass


def solve_web_rating_challenge(game_name: str, tag_line: str, bucket: int) -> int:
    """Solve ARAMKit's ``/web/rating`` proof-of-work challenge.

    Args:
        game_name: Riot ID display name.
        tag_line: Riot ID tag line.
        bucket: Minute bucket computed as ``int(time.time() // 60)``.

    Returns:
        The smallest nonce whose SHA-256 has the required leading zero bits.
    """
    prefix = hashlib.sha256(
        f"{WEB_RATING_SALT}\n{game_name}\n{tag_line}\n{bucket}".encode("utf-8")
    ).hexdigest()[:32]
    full_bytes, remaining_bits = divmod(WEB_RATING_BITS, 8)
    mask = (0xFF << (8 - remaining_bits)) & 0xFF if remaining_bits else 0
    nonce = 0
    while True:
        digest = hashlib.sha256(f"{prefix}:{nonce}".encode("ascii")).digest()
        if all(byte == 0 for byte in digest[:full_bytes]) and (
            not remaining_bits or (digest[full_bytes] & mask) == 0
        ):
            return nonce
        nonce += 1


class AramKitClient:
    """Async client for the rating API and versioned static data."""

    def __init__(
        self,
        *,
        api_base: str,
        data_base: str,
        site_base: str,
        timeout: float,
        max_concurrency: int,
        proxy: str,
        cache_dir: Path,
        rating_ttl: float = 60,
        rating_stale_ttl: float = 600,
        version_ttl: float = 6 * 3600,
        resource_ttl: float = 6 * 3600,
        detail_ttl: float = 24 * 3600,
        community_ttl: float = 7 * 24 * 3600,
    ) -> None:
        self.api_base = api_base.rstrip("/")
        self.data_base = data_base.rstrip("/")
        self.site_base = site_base.rstrip("/")
        self.timeout = timeout
        self.max_concurrency = max(1, max_concurrency)
        self.proxy = proxy or None
        self.rating_ttl = rating_ttl
        self.rating_stale_ttl = max(rating_ttl, rating_stale_ttl)
        self.version_ttl = version_ttl
        self.resource_ttl = resource_ttl
        self.detail_ttl = detail_ttl
        self.community_ttl = community_ttl
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._cache = TTLCache(cache_dir / "json")
        self._icon_dir = cache_dir / "icons"
        self._icon_dir.mkdir(parents=True, exist_ok=True)
        icon_cutoff = time.time() - 30 * 86400
        for path in self._icon_dir.iterdir():
            try:
                if path.is_file() and path.stat().st_mtime < icon_cutoff:
                    path.unlink()
            except OSError:
                pass
        self._semaphore = asyncio.Semaphore(self.max_concurrency)
        self._icon_semaphore = asyncio.Semaphore(max(4, self.max_concurrency * 3))
        self._session: aiohttp.ClientSession | None = None
        self._versions_lock = asyncio.Lock()
        self._rating_refresh_tasks: dict[str, asyncio.Task] = {}

    def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            connector = aiohttp.TCPConnector(
                limit=self.max_concurrency * 2,
                ttl_dns_cache=300,
            )
            self._session = aiohttp.ClientSession(
                connector=connector,
                timeout=timeout,
                auto_decompress=False,
                headers={
                    "User-Agent": USER_AGENT,
                    "Referer": f"{self.site_base}/",
                    "Origin": self.site_base,
                    "Accept": "application/json, text/html;q=0.9, */*;q=0.8",
                },
            )
        return self._session

    @staticmethod
    def _decode_body(raw: bytes, encoding: str | None) -> bytes:
        """Decode compressed HTTP bodies without relying on aiohttp's zstd support."""
        value = (encoding or "").strip().lower()
        if not value or value == "identity":
            return raw
        for item in reversed([part.strip() for part in value.split(",") if part.strip()]):
            if item in ("gzip", "x-gzip"):
                raw = gzip.decompress(raw)
            elif item == "deflate":
                try:
                    raw = zlib.decompress(raw)
                except zlib.error:
                    raw = zlib.decompress(raw, -zlib.MAX_WBITS)
            elif item == "br":
                try:
                    import brotli
                except ImportError as exc:
                    raise AramKitError(
                        "数据源使用了 br 压缩，但缺少 brotli 依赖"
                    ) from exc
                raw = brotli.decompress(raw)
            elif item == "zstd":
                try:
                    import zstandard
                except ImportError as exc:
                    raise AramKitError(
                        "数据源使用了 zstd 压缩，请安装 zstandard 依赖"
                    ) from exc
                raw = zstandard.ZstdDecompressor().decompress(
                    raw, max_output_size=64 * 1024 * 1024
                )
        return raw

    async def close(self) -> None:
        for task in list(self._rating_refresh_tasks.values()):
            task.cancel()
        self._rating_refresh_tasks.clear()
        if self._session is not None and not self._session.closed:
            await self._session.close()
        self._session = None

    @staticmethod
    def _cache_key(url: str, params: dict[str, Any] | None) -> str:
        if not params:
            return url
        return f"{url}?{urlencode(sorted(params.items()))}"

    async def _request_json(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        ttl: float | None,
        cache_key: str | None = None,
        retries: int = 2,
    ) -> Any:
        key = cache_key or self._cache_key(url, params)
        cached = self._cache.get(key, ttl)
        if cached is not None:
            return cached

        last_error: Exception | None = None
        for attempt in range(retries + 1):
            try:
                async with self._semaphore:
                    async with self._get_session().get(
                        url,
                        params=params,
                        proxy=self.proxy,
                    ) as response:
                        raw = await response.read()
                        decoded = self._decode_body(
                            raw, response.headers.get("Content-Encoding")
                        )
                        text = decoded.decode("utf-8", errors="replace")
                        try:
                            payload = json.loads(text)
                        except ValueError:
                            raise AramKitError(
                                f"数据源返回了非 JSON 内容（HTTP {response.status}）"
                            ) from None

                        if isinstance(payload, dict):
                            code = payload.get("code")
                            if code is not None and code != 200:
                                raise AramKitError(
                                    str(
                                        payload.get("message")
                                        or f"查询失败（code={code}）"
                                    ),
                                    code=int(code) if str(code).isdigit() else None,
                                )
                            if response.status >= 400:
                                raise AramKitError(
                                    f"数据源请求失败（HTTP {response.status}）"
                                )
                            data = payload.get("data", payload)
                        else:
                            if response.status >= 400:
                                raise AramKitError(
                                    f"数据源请求失败（HTTP {response.status}）"
                                )
                            data = payload

                        if data is None:
                            raise AramKitError("数据源没有返回内容")
                        self._cache.set(key, data)
                        return data
            except AramKitError:
                raise
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                last_error = exc
                if attempt < retries:
                    await asyncio.sleep(0.8 * (attempt + 1))
        raise AramKitError(f"连接数据源失败：{last_error}")

    async def _fetch_text(self, url: str, *, retries: int = 2) -> str:
        last_error: Exception | None = None
        for attempt in range(retries + 1):
            try:
                async with self._semaphore:
                    async with self._get_session().get(
                        url,
                        proxy=self.proxy,
                    ) as response:
                        if response.status >= 400:
                            raise AramKitError(
                                f"数据源请求失败（HTTP {response.status}）"
                            )
                        raw = await response.read()
                        decoded = self._decode_body(
                            raw, response.headers.get("Content-Encoding")
                        )
                        return decoded.decode("utf-8", errors="replace")
            except AramKitError:
                raise
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                last_error = exc
                if attempt < retries:
                    await asyncio.sleep(0.8 * (attempt + 1))
        raise AramKitError(f"连接数据源失败：{last_error}")

    @staticmethod
    def _patch_key(version: str) -> tuple[int, ...]:
        patch = version.split("-", 1)[0]
        return tuple(int(part) for part in patch.split(".") if part.isdigit())

    async def get_versions(self, *, force: bool = False) -> tuple[str, str]:
        """Return (data_version, resource_version) for the current patch."""
        key = "versions"
        if not force:
            cached = self._cache.get(key, self.version_ttl)
            if isinstance(cached, list) and len(cached) == 2:
                return str(cached[0]), str(cached[1])

        async with self._versions_lock:
            if not force:
                cached = self._cache.get(key, self.version_ttl)
                if isinstance(cached, list) and len(cached) == 2:
                    return str(cached[0]), str(cached[1])

            html = await self._fetch_text(f"{self.site_base}{SITE_PATH}")
            data_versions = DATA_VERSION_RE.findall(html)
            resource_versions = RESOURCE_VERSION_RE.findall(html)

            if not data_versions or not resource_versions:
                last = self._cache.get("versions:last", None)
                if isinstance(last, list) and len(last) == 2:
                    return str(last[0]), str(last[1])
                raise AramKitError("无法解析 ARAMKit 数据版本，请稍后重试")

            data_version = max(
                set(data_versions),
                key=lambda value: (
                    self._patch_key(value),
                    value.split("-")[1],
                ),
            )
            resource_version = max(
                set(resource_versions),
                key=lambda value: (
                    self._patch_key(value),
                    resource_versions.count(value),
                    value,
                ),
            )

            versions = [data_version, resource_version]
            self._cache.set(key, versions)
            self._cache.set("versions:last", versions)
            return data_version, resource_version

    async def _static_json(self, path: str, *, ttl: float) -> Any:
        data_version, _ = await self.get_versions()
        url = f"{self.data_base}/data/{data_version}/stats/all/{path}"
        try:
            return await self._request_json(url, ttl=ttl)
        except AramKitError as exc:
            if exc.code not in (400, 404, None):
                raise
            data_version, _ = await self.get_versions(force=True)
            url = f"{self.data_base}/data/{data_version}/stats/all/{path}"
            return await self._request_json(url, ttl=ttl)

    async def _fetch_web_rating(
        self,
        game_name: str,
        tag_line: str,
        *,
        ttl: float,
        cache_key: str,
    ) -> dict[str, Any]:
        """Fetch rating data through ARAMKit's proof-of-work web endpoint."""
        now_bucket = int(time.time() // 60)
        last_error: AramKitError | None = None
        for bucket in (now_bucket, now_bucket - 1, now_bucket + 1):
            nonce = solve_web_rating_challenge(game_name, tag_line, bucket)
            try:
                data = await self._request_json(
                    f"{self.api_base}/web/rating",
                    params={
                        "gameName": game_name,
                        "tagLine": tag_line,
                        "bucket": str(bucket),
                        "nonce": str(nonce),
                    },
                    ttl=ttl,
                    cache_key=cache_key,
                )
            except AramKitError as exc:
                if exc.code in (400, 404):
                    raise
                last_error = exc
                continue
            if not isinstance(data, dict) or "matches" not in data:
                raise AramKitError("数据源返回的玩家数据格式异常")
            return data
        if last_error is not None:
            raise last_error
        raise AramKitError("数据源请求校验失败，请稍后重试")

    async def get_rating(
        self,
        game_name: str,
        tag_line: str,
        *,
        force: bool = False,
    ) -> dict[str, Any]:
        """Fetch a player's rating and recent matches."""
        key = f"rating:web:{game_name.lower()}#{tag_line}"
        if force:
            self._cache.invalidate(key)
        else:
            cached = self._cache.get(key, self.rating_ttl)
            if isinstance(cached, dict) and "matches" in cached:
                return cached
            if self.rating_stale_ttl > self.rating_ttl:
                stale = self._cache.get(key, self.rating_stale_ttl)
                if isinstance(stale, dict) and "matches" in stale:
                    task = self._rating_refresh_tasks.get(key)
                    if task is None or task.done():

                        async def refresh() -> None:
                            try:
                                await self._fetch_web_rating(
                                    game_name,
                                    tag_line,
                                    ttl=self.rating_ttl,
                                    cache_key=key,
                                )
                            except Exception:
                                pass
                            finally:
                                self._rating_refresh_tasks.pop(key, None)

                        self._rating_refresh_tasks[key] = asyncio.create_task(refresh())
                    return stale
        return await self._fetch_web_rating(
            game_name,
            tag_line,
            ttl=self.rating_ttl,
            cache_key=key,
        )

    async def get_resource(self, name: str) -> dict[str, Any]:
        _, resource_version = await self.get_versions()
        url = (
            f"{self.data_base}/resources/{resource_version}/zh-CN/resources/{name}.json"
        )
        try:
            data = await self._request_json(url, ttl=self.resource_ttl)
        except AramKitError as exc:
            if exc.code not in (400, 404, None):
                raise
            _, resource_version = await self.get_versions(force=True)
            url = (
                f"{self.data_base}/resources/{resource_version}"
                f"/zh-CN/resources/{name}.json"
            )
            data = await self._request_json(url, ttl=self.resource_ttl)
        if not isinstance(data, dict):
            raise AramKitError(f"资源 {name} 格式异常")
        return data

    async def get_champion_rankings(self) -> dict[str, Any]:
        return await self._static_json("champion-rankings.json", ttl=self.detail_ttl)

    async def get_augment_rankings(self) -> dict[str, Any]:
        return await self._static_json("augment-rankings.json", ttl=self.detail_ttl)

    async def get_item_rankings(self) -> dict[str, Any]:
        return await self._static_json("item-rankings.json", ttl=self.detail_ttl)

    async def get_champion_detail(self, champion_id: int) -> dict[str, Any]:
        return await self._static_json(
            f"champion-details/{int(champion_id)}.json",
            ttl=self.detail_ttl,
        )

    async def get_augment_detail(self, augment_id: int) -> dict[str, Any]:
        return await self._static_json(
            f"augment-details/{int(augment_id)}.json",
            ttl=self.detail_ttl,
        )

    async def get_community_augments(self) -> dict[str, dict]:
        """Fetch CommunityDragon augment names/icons for ARAMKit gaps."""
        url = f"{COMMUNITY_DRAGON_BASE}/v1/cherry-augments.json"
        payload = await self._request_json(url, ttl=self.community_ttl)
        if not isinstance(payload, list):
            return {}
        result: dict[str, dict] = {}
        for row in payload:
            if not isinstance(row, dict):
                continue
            augment_id = str(row.get("id") or "")
            if not augment_id:
                continue
            name = str(row.get("nameTRA") or row.get("simpleNameTRA") or "").strip()
            name_id = str(row.get("augmentNameId") or "")
            if not name:
                name = (
                    "五杀强化" if "Pentakill" in name_id else f"海克斯强化 {augment_id}"
                )
            icon_path = str(
                row.get("augmentSmallIconPath") or row.get("augmentLargeIconPath") or ""
            )
            icon = ""
            if icon_path:
                icon_path = icon_path.removeprefix("/lol-game-data/").lower()
                icon_path = icon_path.replace("assets/assets/", "assets/", 1)
                icon = f"{COMMUNITY_DRAGON_BASE}/{icon_path}"
            result[augment_id] = {
                "name": name,
                "icon": icon,
                "slug": name_id.lower(),
                "rarity": str(row.get("rarity") or ""),
            }
        return result

    async def get_icon(self, icon_path: str) -> bytes | None:
        """Download and cache an icon; return None when unavailable."""
        if not icon_path:
            return None
        suffix = Path(icon_path).suffix or ".webp"
        digest = hashlib.sha256(icon_path.encode("utf-8")).hexdigest()
        path = self._icon_dir / f"{digest}{suffix}"
        if path.exists():
            try:
                return path.read_bytes()
            except OSError:
                pass

        if icon_path.startswith(("http://", "https://")):
            url = icon_path
        else:
            url = f"{self.data_base}/{icon_path.lstrip('/')}"
        try:
            async with self._icon_semaphore:
                async with self._get_session().get(
                    url,
                    proxy=self.proxy,
                ) as response:
                    if response.status != 200:
                        return None
                    raw = await response.read()
                    content = self._decode_body(
                        raw, response.headers.get("Content-Encoding")
                    )
        except (aiohttp.ClientError, asyncio.TimeoutError, AramKitError):
            return None

        if not content or len(content) > 2_000_000:
            return None
        try:
            path.write_bytes(content)
        except OSError:
            pass
        return content


def parse_riot_id(text: str) -> tuple[str, str] | None:
    """Parse ``gameName#tagLine`` with full-width and spacing tolerance."""
    value = (text or "").replace("＃", "#").strip()
    if not value:
        return None
    if "#" not in value:
        return None
    game_name, tag_line = value.rsplit("#", 1)
    game_name = game_name.strip()
    tag_line = tag_line.strip()
    if not game_name or not tag_line:
        return None
    if len(game_name) > 32 or len(tag_line) > 12:
        return None
    if not re.fullmatch(r"[A-Za-z0-9]+", tag_line):
        return None
    return game_name, tag_line
