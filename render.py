"""HTML card rendering and icon inlining."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import time
from pathlib import Path
from typing import Any

from astrbot.api import logger as astrbot_logger

try:  # package import inside AstrBot
    from .aramkit import AramKitClient
except ImportError:  # direct script import for previews/tests
    from aramkit import AramKitClient

_PLACEHOLDER_SVG = (
    "<svg xmlns='http://www.w3.org/2000/svg' width='64' height='64'>"
    "<rect width='64' height='64' rx='10' fill='#e2e8f0'/></svg>"
)
PLACEHOLDER = "data:image/svg+xml;base64," + base64.b64encode(
    _PLACEHOLDER_SVG.encode("utf-8")
).decode("ascii")

_MIME = {
    ".webp": "image/webp",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".svg": "image/svg+xml",
}


class RenderError(Exception):
    """Raised when the card cannot be rendered."""


class CardRenderer:
    """Load Jinja templates and resolve icons to data URIs."""

    def __init__(
        self,
        client: AramKitClient,
        template_dir: Path,
        tmp_dir: Path,
        logger: Any = None,
        *,
        device_scale_factor_level: str = "high",
        icon_mode: str = "url",
        render_cache_dir: Path | None = None,
        quality: int = 80,
        cache_ttl_seconds: float = 7 * 86400,
        cache_max_files: int = 300,
    ) -> None:
        self.client = client
        self.template_dir = template_dir
        self.tmp_dir = tmp_dir
        self.tmp_dir.mkdir(parents=True, exist_ok=True)
        self.logger = logger or astrbot_logger
        scale = str(device_scale_factor_level or "normal").strip().lower()
        if scale in ("low", "medium"):
            scale = "normal"
        self.device_scale_factor_level = (
            scale if scale in ("normal", "high", "ultra") else "normal"
        )
        self.icon_mode = icon_mode
        self.cache_dir = render_cache_dir or (self.tmp_dir / "cache")
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.quality = max(40, min(95, int(quality)))
        self.cache_ttl_seconds = max(0.0, float(cache_ttl_seconds))
        self.cache_max_files = max(10, int(cache_max_files))
        self._templates: dict[str, str] = {}
        self._render_locks: dict[str, asyncio.Lock] = {}

    def _template(self, name: str) -> str:
        if name not in self._templates:
            self._templates[name] = (self.template_dir / name).read_text(
                encoding="utf-8"
            )
        return self._templates[name]

    async def _resolve_icons(self, paths: set[str]) -> dict[str, str]:
        wanted = sorted({path for path in paths if path})
        if not wanted:
            return {}
        if self.icon_mode != "base64":
            return {
                path: (
                    path
                    if path.startswith(("http://", "https://"))
                    else f"{self.client.data_base}/{path.lstrip('/')}"
                )
                for path in wanted
            }
        contents = await asyncio.gather(
            *(self.client.get_icon(path) for path in wanted),
            return_exceptions=True,
        )
        icons: dict[str, str] = {}
        for path, content in zip(wanted, contents):
            if isinstance(content, BaseException) or not content:
                continue
            mime = _MIME.get(Path(path).suffix.lower(), "image/webp")
            icons[path] = f"data:{mime};base64," + base64.b64encode(content).decode(
                "ascii"
            )
        return icons

    @staticmethod
    def _player_icon_paths(report: dict) -> set[str]:
        paths: set[str] = set()
        for match in report.get("matches") or []:
            paths.add((match.get("champion") or {}).get("icon", ""))
            for item in match.get("items") or []:
                paths.add(item.get("icon", ""))
            for augment in match.get("augments") or []:
                paths.add(augment.get("icon", ""))
            for mate in match.get("teammates") or []:
                paths.add((mate.get("champion") or {}).get("icon", ""))
        return paths

    @staticmethod
    def _detail_icon_paths(report: dict) -> set[str]:
        paths = {report.get("icon", "")}
        for section in report.get("sections") or []:
            for row in section.get("rows") or []:
                paths.add(row.get("icon", ""))
        return paths

    async def _render_template(
        self,
        plugin: Any,
        template_name: str,
        report: dict,
        icon_paths: set[str],
        *,
        timeout: float = 120,
    ) -> str:
        now = time.time()
        cutoff = now - 3600
        for old in self.tmp_dir.glob("haidou_*.png"):
            try:
                if old.stat().st_mtime < cutoff:
                    old.unlink()
            except OSError:
                pass
        if self.cache_ttl_seconds > 0:
            cache_cutoff = now - self.cache_ttl_seconds
            entries: list[tuple[float, Path]] = []
            for cached in self.cache_dir.glob("haidou_*.jpg"):
                try:
                    mtime = cached.stat().st_mtime
                except OSError:
                    continue
                if mtime < cache_cutoff:
                    try:
                        cached.unlink()
                    except OSError:
                        pass
                else:
                    entries.append((mtime, cached))
            if len(entries) > self.cache_max_files:
                entries.sort(key=lambda item: item[0])
                for _, stale in entries[: len(entries) - self.cache_max_files]:
                    try:
                        stale.unlink()
                    except OSError:
                        pass

        body = self._template(template_name)
        key_report = dict(report)
        footer = dict(key_report.get("footer") or {})
        footer.pop("query_time", None)
        key_report["footer"] = footer
        if isinstance(key_report.get("matches"), list):
            key_report["matches"] = [
                {k: v for k, v in match.items() if k != "ago"}
                if isinstance(match, dict)
                else match
                for match in key_report["matches"]
            ]
        cache_key = hashlib.sha256(
            (
                template_name
                + "\n"
                + body
                + "\n"
                + json.dumps(
                    key_report, ensure_ascii=False, sort_keys=True, default=str
                )
                + f"\n{self.icon_mode}|{self.device_scale_factor_level}|{self.quality}"
            ).encode("utf-8")
        ).hexdigest()
        cache_path = self.cache_dir / f"haidou_{cache_key}.jpg"
        try:
            if cache_path.exists() and cache_path.stat().st_size >= 1024:
                return str(cache_path)
        except OSError:
            pass

        lock = self._render_locks.setdefault(cache_key, asyncio.Lock())
        async with lock:
            try:
                if cache_path.exists() and cache_path.stat().st_size >= 1024:
                    return str(cache_path)
            except OSError:
                pass
            report = dict(report)
            report["placeholder"] = PLACEHOLDER
            report["icons"] = await self._resolve_icons(icon_paths)
            options = {
                "type": "jpeg",
                "full_page": True,
                "device_scale_factor_level": self.device_scale_factor_level,
                "quality": self.quality,
            }
            try:
                image = await asyncio.wait_for(
                    plugin.html_render(
                        body,
                        report,
                        return_url=False,
                        options=options,
                    ),
                    timeout=timeout,
                )
            except asyncio.TimeoutError as exc:
                raise RenderError("图片渲染超时") from exc
            except Exception as exc:
                raise RenderError(f"图片渲染失败：{exc}") from exc

            if isinstance(image, bytes):
                if len(image) < 1024:
                    detail = image.decode("utf-8", errors="ignore").strip()[:300]
                    raise RenderError(f"图片渲染服务返回异常：{detail or '空图片'}")
                try:
                    tmp_path = cache_path.with_suffix(".tmp")
                    tmp_path.write_bytes(image)
                    tmp_path.replace(cache_path)
                    return str(cache_path)
                except OSError:
                    fallback = self.tmp_dir / cache_path.name
                    fallback.write_bytes(image)
                    return str(fallback)
            if isinstance(image, str) and image:
                if not image.startswith(("http://", "https://")):
                    path = Path(image)
                    if path.exists() and path.stat().st_size < 1024:
                        try:
                            detail = path.read_text(
                                encoding="utf-8", errors="ignore"
                            ).strip()[:300]
                        except OSError:
                            detail = ""
                        raise RenderError(f"图片渲染服务返回异常：{detail or '空图片'}")
                return image
            raise RenderError("图片渲染服务没有返回结果")

    async def render_player(self, plugin: Any, report: dict) -> str:
        """Render the player rating card."""
        return await self._render_template(
            plugin,
            "template.html",
            report,
            self._player_icon_paths(report),
        )

    async def render_detail(self, plugin: Any, report: dict) -> str:
        """Render a champion/augment/ranking card."""
        return await self._render_template(
            plugin,
            "detail.html",
            report,
            self._detail_icon_paths(report),
        )
