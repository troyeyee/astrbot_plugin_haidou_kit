"""AstrBot plugin: Hextech ARAM rating cards and champion/augment tools."""

from __future__ import annotations

import asyncio
import re
import time
from pathlib import Path
from typing import Any

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent, MessageChain, filter
from astrbot.api.message_components import Image, Plain
from astrbot.api.star import Context, Star, StarTools

from .aramkit import AramKitClient, AramKitError, parse_riot_id
from .render import CardRenderer, RenderError
from .report import (
    PLATFORM_NAMES,
    build_augment_report,
    build_champion_report,
    build_player_report,
    build_rankings_report,
    detail_report_text,
    num,
    player_report_text,
)

PLUGIN_NAME = "astrbot_plugin_haidou_kit"
DISPLAY_NAME = "海斗工具箱"

PASSIVE_PATTERN = re.compile(
    r"^\s*(?:隐藏分|海斗查分|海斗战绩)\s*[:：]?\s*(.+#[A-Za-z0-9]+)\s*$"
)
BARE_PATTERN = re.compile(r"^\s*(?:隐藏分|海斗查分|海斗战绩)\s*$")
COMMAND_RE = re.compile(
    r"^\s*[\/!！]?\s*(?:hex|海克斯|海斗|hd)",
    re.IGNORECASE,
)
ALLOWED_COUNTS = (5, 10, 20)
SUBCOMMANDS = {
    "help": "help",
    "帮助": "help",
    "bind": "bind",
    "绑定": "bind",
    "unbind": "unbind",
    "解绑": "unbind",
    "hero": "champion",
    "champion": "champion",
    "英雄": "champion",
    "augment": "augment",
    "详情": "augment",
    "海克斯": "augment",
    "rank": "rank",
    "ranking": "rank",
    "排行": "rank",
    "排名": "rank",
    "version": "version",
    "版本": "version",
    "query": "query",
    "me": "query",
    "查询": "query",
    "战绩": "query",
}

DEFAULT_THRESHOLDS = {"S": 90, "A": 80, "B": 60, "C": 50, "D": 0}
DEFAULT_LABELS = {
    "S": "赤兔马",
    "A": "汗血宝马",
    "B": "上等马",
    "C": "中等马",
    "D": "下等马",
}

HELP_TEXT = """【海斗工具箱 / Hextech ARAM Kit】
所有指令都支持带或不带前导 `/`。中文前缀：海斗 / 海克斯；英文前缀：hex / hd。

玩家查询 / Player
  /海斗 名称#Tag [5|10|20]        /hex 名称#Tag [5|10|20]
  /海克斯 名称#Tag                /hex query 名称#Tag
  海斗 名称#Tag（可省略 /）        hex 名称#Tag
  末尾加 刷新 可强制刷新数据：/海斗 名称#Tag 5 刷新
  无参数时使用当前群/私聊绑定的账号

绑定 / Bind
  /海斗绑定 名称#Tag              /hex bind 名称#Tag
  /海克斯绑定 名称#Tag            /hexbind 名称#Tag
  /海斗解绑                       /hex unbind
  /海克斯解绑                     /hexunbind
  绑定按「平台 + 群聊 + 成员」隔离，只对当前群/私聊生效

英雄 / Champion
  /海斗英雄 阿狸                  /hex hero 阿狸
  /海克斯英雄 阿狸                /hexhero 阿狸
  无参数时使用绑定账号最近一局的英雄

海克斯 / Augment
  /海斗海克斯 泰坦的坚决           /hex augment 泰坦的坚决
  /海克斯详情 泰坦的坚决           /hexaugment 泰坦的坚决
  /海克斯 泰坦的坚决               （中文简写）
  无参数时使用绑定账号最近一局的海克斯

排行 / Ranking
  /海斗排行 英雄|海克斯|装备 [S/A/B] [页码]
  /海克斯排行 英雄|海克斯|装备 [S/A/B] [页码]
  /hex rank champion|augment|item [S/A/B] [page]

版本 / Version
  /海斗版本   /海克斯版本   /hex version

帮助 / Help
  /hexhelp   /海克斯帮助   /海斗帮助   /hex help

数据来源：ARAMKit（非官方数据，仅供参考）"""


class HaidouKitPlugin(Star):
    """Hextech ARAM rating cards and champion/augment tools."""

    def __init__(self, context: Context, config: Any = None) -> None:
        super().__init__(context)
        self.context = context
        self.config = config or {}

        self.default_matches = self._int_cfg("Query", "default_matches", 5, 1, 20)
        self.max_matches = self._int_cfg("Query", "max_matches", 20, 1, 20)
        self.stats_matches = self._int_cfg("Query", "stats_matches", 20, 1, 20)
        self.cooldown_seconds = self._int_cfg("Query", "cooldown_seconds", 10, 0, 120)
        self.cache_ttl = self._int_cfg("Query", "cache_ttl_seconds", 60, 0, 600)
        self.stale_cache_ttl = self._int_cfg(
            "Query", "stale_cache_ttl_seconds", 600, 0, 3600
        )
        self.render_quality = self._int_cfg("Render", "render_quality", 80, 40, 95)
        self.render_cache_ttl = self._int_cfg(
            "Render", "render_cache_ttl_seconds", 7 * 86400, 0, 30 * 86400
        )
        self.passive_trigger = bool(self._cfg("Query", "passive_trigger", True))
        self.bind_enabled = bool(self._cfg("Query", "bind_enabled", True))
        self.bot_name = str(
            self._cfg("Basic", "bot_name", DISPLAY_NAME) or DISPLAY_NAME
        )
        self.llm_tool_enabled = bool(self._cfg("Features", "enable_llm_tool", True))

        thresholds = self._cfg("Tier", "thresholds", DEFAULT_THRESHOLDS)
        labels = self._cfg("Tier", "labels", DEFAULT_LABELS)
        self.thresholds = {
            **DEFAULT_THRESHOLDS,
            **(thresholds if isinstance(thresholds, dict) else {}),
        }
        self.labels = {
            **DEFAULT_LABELS,
            **(labels if isinstance(labels, dict) else {}),
        }

        self.data_dir = Path(StarTools.get_data_dir(PLUGIN_NAME))
        self.data_dir.mkdir(parents=True, exist_ok=True)

        self.client = AramKitClient(
            api_base=str(self._cfg("DataSource", "api_base", "https://api.aramkit.cn")),
            data_base=str(
                self._cfg("DataSource", "data_base", "https://data.aramkit.cn")
            ),
            site_base=str(self._cfg("DataSource", "site_base", "https://aramkit.cn")),
            timeout=self._float_cfg("DataSource", "request_timeout", 15, 5, 60),
            max_concurrency=self._int_cfg("DataSource", "max_concurrency", 3, 1, 10),
            proxy=str(self._cfg("DataSource", "proxy", "") or ""),
            cache_dir=self.data_dir / "cache",
            rating_ttl=float(self.cache_ttl),
            rating_stale_ttl=float(self.stale_cache_ttl),
        )
        scale_raw = (
            str(self._cfg("Render", "device_scale_factor_level", "normal") or "normal")
            .strip()
            .lower()
        )
        scale = {
            "low": "normal",
            "medium": "normal",
            "normal": "normal",
            "high": "high",
            "ultra": "ultra",
        }.get(scale_raw, "normal")
        self.renderer = CardRenderer(
            self.client,
            Path(__file__).parent,
            self.data_dir / "tmp",
            logger,
            device_scale_factor_level=scale,
            icon_mode=str(self._cfg("Render", "icon_mode", "base64") or "base64"),
            render_cache_dir=self.data_dir / "cache" / "render",
            quality=self.render_quality,
            cache_ttl_seconds=float(self.render_cache_ttl),
        )

        self._resources: dict[str, dict] | None = None
        self._resources_at = 0.0
        self._resources_lock = asyncio.Lock()
        self._last_query: dict[str, float] = {}
        self._warmup_task: asyncio.Task | None = None

    def _cfg(self, section: str, key: str, default: Any) -> Any:
        sec = self.config.get(section) if hasattr(self.config, "get") else None
        if isinstance(sec, dict):
            return sec.get(key, default)
        return default

    def _int_cfg(
        self, section: str, key: str, default: int, minimum: int, maximum: int
    ) -> int:
        try:
            value = int(self._cfg(section, key, default))
        except (TypeError, ValueError):
            value = default
        return max(minimum, min(maximum, value))

    def _float_cfg(
        self, section: str, key: str, default: float, minimum: float, maximum: float
    ) -> float:
        try:
            value = float(self._cfg(section, key, default))
        except (TypeError, ValueError):
            value = default
        return max(minimum, min(maximum, value))

    async def initialize(self) -> None:
        async def warmup() -> None:
            try:
                await self._get_resources()
            except Exception as exc:
                self.logger.debug("Haidou warmup failed: %s", exc)

        self._warmup_task = asyncio.create_task(warmup())

    async def terminate(self) -> None:
        if self._warmup_task is not None:
            self._warmup_task.cancel()
        await self.client.close()

    # ------------------------------------------------------------------ utils

    def _cooldown_remaining(self, event: AstrMessageEvent) -> int:
        if self.cooldown_seconds <= 0:
            return 0
        key = f"{event.get_platform_id()}:{event.get_sender_id()}"
        now = time.time()
        last = self._last_query.get(key, 0.0)
        remaining = int(self.cooldown_seconds - (now - last))
        if remaining > 0:
            return remaining
        self._last_query[key] = now
        return 0

    async def _send_text(self, event: AstrMessageEvent, text: str) -> None:
        await event.send(MessageChain([Plain(text)]))

    async def _send_image(self, event: AstrMessageEvent, image: str) -> None:
        if image.startswith("http://") or image.startswith("https://"):
            component = Image.fromURL(image)
        else:
            component = Image.fromFileSystem(image)
        await event.send(MessageChain([component]))

    async def _get_resources(self) -> dict[str, dict]:
        now = time.time()
        if self._resources is not None and now - self._resources_at < 6 * 3600:
            return self._resources
        async with self._resources_lock:
            now = time.time()
            if self._resources is not None and now - self._resources_at < 6 * 3600:
                return self._resources
            names = ("champions", "augments", "items", "summoner-spells")
            results = await asyncio.gather(
                *(self.client.get_resource(name) for name in names),
                return_exceptions=True,
            )
            resources: dict[str, dict] = {}
            all_ok = True
            for name, result in zip(names, results):
                if isinstance(result, BaseException):
                    self.logger.warning("Failed to load resource %s: %s", name, result)
                    resources[name] = {}
                    all_ok = False
                else:
                    resources[name] = result
            self._resources = {
                "champions": resources["champions"],
                "augments": resources["augments"],
                "items": resources["items"],
                "spells": resources["summoner-spells"],
            }
            self._resources_at = now if all_ok else 0.0
            return self._resources

    @staticmethod
    def _binding_key(event: AstrMessageEvent) -> str:
        platform = event.get_platform_id() or "default"
        group = event.get_group_id() or "private"
        sender = event.get_sender_id() or "unknown"
        return f"bind:{platform}:{group}:{sender}"

    @staticmethod
    def _binding_scope(event: AstrMessageEvent) -> str:
        return "当前群" if event.get_group_id() else "当前私聊"

    async def _binding(self, event: AstrMessageEvent) -> tuple[str, str] | None:
        data = await self.get_kv_data(self._binding_key(event), None)
        if isinstance(data, dict):
            game_name = str(data.get("gameName") or "").strip()
            tag_line = str(data.get("tagLine") or "").strip()
            if game_name and tag_line:
                return game_name, tag_line
        return None

    def _match_count(self, count: int) -> int:
        count = max(1, min(self.max_matches, int(count)))
        return min(ALLOWED_COUNTS, key=lambda value: abs(value - count))

    @staticmethod
    def _is_player_query(text: str) -> bool:
        value = (text or "").strip()
        if not value:
            return False
        parts = value.rsplit(None, 1)
        if len(parts) == 2 and parts[1].isdigit():
            value = parts[0].strip()
        return parse_riot_id(value) is not None

    async def _resolve_target(
        self, event: AstrMessageEvent, text: str
    ) -> tuple[str, str, int] | str:
        value = (text or "").strip()
        count = self.default_matches
        if value:
            parts = value.rsplit(None, 1)
            if len(parts) == 2 and parts[1].isdigit():
                value = parts[0].strip()
                count = int(parts[1])
        else:
            binding = await self._binding(event)
            if binding:
                return binding[0], binding[1], self._match_count(count)
            return (
                "还没有绑定账号。请发送：\n/海克斯绑定 名称#Tag\n或 /hex bind 名称#Tag"
            )
        count = self._match_count(count)
        parsed = parse_riot_id(value)
        if parsed is None:
            return (
                "玩家 ID 格式不正确，请使用 名称#Tag，例如：\n/海克斯 DemoPlayer#00001"
            )
        return parsed[0], parsed[1], count

    async def _bound_latest_match(
        self,
        event: AstrMessageEvent,
        binding: tuple[str, str] | None = None,
    ) -> tuple[dict, dict] | str:
        binding = binding or await self._binding(event)
        if not binding:
            return "还没有绑定账号。请发送：\n/海克斯绑定 名称#Tag"
        try:
            data = await self.client.get_rating(binding[0], binding[1])
        except AramKitError as exc:
            return f"查询绑定账号失败：{exc.message}"
        matches = list(data.get("matches") or [])
        if not matches:
            return f"绑定账号 {binding[0]}#{binding[1]} 近期没有海斗对局。"
        matches.sort(
            key=lambda match: str(match.get("gameCreationTime") or ""),
            reverse=True,
        )
        for raw in matches:
            participants = raw.get("participants") or []
            self_p = next(
                (player for player in participants if player.get("isSelf")),
                None,
            )
            if self_p is not None:
                return raw, self_p
        return "绑定账号近期没有可用的对局数据。"

    async def _merge_community_augments(
        self,
        resources: dict[str, dict],
        missing: set[str],
    ) -> None:
        if not missing:
            return
        try:
            community = await asyncio.wait_for(
                self.client.get_community_augments(),
                timeout=12,
            )
        except (AramKitError, asyncio.TimeoutError) as exc:
            self.logger.warning("CommunityDragon augment fallback failed: %s", exc)
            return
        augments = resources.setdefault("augments", {})
        for augment_id in missing:
            row = community.get(str(augment_id))
            if row:
                augments[str(augment_id)] = row

    async def _player_report(
        self,
        game_name: str,
        tag_line: str,
        count: int,
        *,
        force: bool = False,
    ) -> dict:
        if force:
            data, resources = await asyncio.gather(
                self.client.get_rating(game_name, tag_line, force=True),
                self._get_resources(),
            )
        else:
            data, resources = await asyncio.gather(
                self.client.get_rating(game_name, tag_line),
                self._get_resources(),
            )
        known_augments = resources.get("augments") or {}
        missing: set[str] = set()
        for raw in data.get("matches") or []:
            participants = raw.get("participants") or []
            self_p = next(
                (player for player in participants if player.get("isSelf")),
                None,
            )
            if self_p is None:
                continue
            for index in range(6):
                augment_id = str(self_p.get(f"augment{index}") or "")
                if (
                    augment_id
                    and augment_id != "0"
                    and augment_id not in known_augments
                ):
                    missing.add(augment_id)
        if missing:
            await self._merge_community_augments(resources, missing)
        return build_player_report(
            data,
            resources,
            limit=self.stats_matches,
            display_limit=count,
            thresholds=self.thresholds,
            labels=self.labels,
            platform_names=PLATFORM_NAMES,
            bot_name=self.bot_name,
        )

    async def _send_player(
        self,
        event: AstrMessageEvent,
        game_name: str,
        tag_line: str,
        count: int,
        *,
        loading: bool = True,
        force: bool = False,
    ) -> dict | None:
        if loading:
            await self._send_text(event, f"【正在查询：{game_name}#{tag_line}】")
        try:
            report = await self._player_report(game_name, tag_line, count, force=force)
        except AramKitError as exc:
            await self._send_text(event, f"查询失败：{exc.message}")
            return None

        if not report.get("matches"):
            player = report.get("player") or {}
            rating = player.get("rating_text", "—")
            await self._send_text(
                event,
                f"未找到 {game_name}#{tag_line} 近期的海斗对局。\n"
                f"隐藏分：{rating}（{player.get('rating_label', '隐藏分')}）",
            )
            return report

        try:
            image = await self.renderer.render_player(self, report)
        except RenderError as exc:
            self.logger.warning("Player card render failed: %s", exc)
            await self._send_text(event, player_report_text(report))
            return report

        try:
            await self._send_image(event, image)
        except Exception as exc:
            self.logger.warning("Send image failed: %s", exc)
            await self._send_text(event, player_report_text(report))
        return report

    async def _send_detail(
        self,
        event: AstrMessageEvent,
        report: dict,
    ) -> None:
        try:
            image = await self.renderer.render_detail(self, report)
        except RenderError as exc:
            self.logger.warning("Detail card render failed: %s", exc)
            await self._send_text(event, detail_report_text(report))
            return
        try:
            await self._send_image(event, image)
        except Exception as exc:
            self.logger.warning("Send image failed: %s", exc)
            await self._send_text(event, detail_report_text(report))

    # --------------------------------------------------------------- commands

    @staticmethod
    def _parse_command(event: AstrMessageEvent) -> dict[str, Any] | None:
        """Parse Chinese/English prefixes, optional slash, and subcommands."""
        raw = (event.get_message_str() or "").strip()
        if not raw:
            return None
        explicit = bool(
            getattr(event, "is_wake", False)
            or getattr(event, "is_at_or_wake_command", False)
        )
        text = raw.lstrip("/!！").strip()
        if not text:
            return None
        parts = re.split(r"\s+", text, maxsplit=1)
        head = parts[0]
        rest = parts[1].strip() if len(parts) > 1 else ""
        lower = head.lower()
        prefixes = (
            ("hex", "hex"),
            ("海克斯", "haix"),
            ("海斗", "haidou"),
            ("hd", "haidou"),
        )
        for prefix, family in prefixes:
            if lower == prefix:
                action = ""
                if rest:
                    first, _, tail = rest.partition(" ")
                    mapped = SUBCOMMANDS.get(first.lower())
                    if mapped:
                        action = mapped
                        rest = tail.strip()
                return {
                    "family": family,
                    "action": action,
                    "args": rest,
                    "explicit": explicit,
                }
            if lower.startswith(prefix):
                suffix = lower[len(prefix) :]
                mapped = SUBCOMMANDS.get(suffix)
                if mapped:
                    return {
                        "family": family,
                        "action": mapped,
                        "args": rest,
                        "explicit": explicit,
                    }
        return None

    @filter.regex(COMMAND_RE.pattern)
    async def dispatch(self, event: AstrMessageEvent) -> None:
        """Dispatch Chinese/English commands with or without a leading slash."""
        request = self._parse_command(event)
        if request is None:
            return
        handled = await self._run_command(event, request)
        if handled:
            event.stop_event()

    async def _run_command(
        self, event: AstrMessageEvent, request: dict[str, Any]
    ) -> bool:
        action = request["action"]
        args = request["args"]
        explicit = bool(request["explicit"])
        if action == "help":
            await self._send_text(event, HELP_TEXT)
            return True
        if action == "bind":
            return await self._bind(event, args)
        if action == "unbind":
            return await self._unbind(event)
        if action == "champion":
            return await self._champion(event, args, explicit)
        if action == "augment":
            return await self._augment(event, args, explicit)
        if action == "rank":
            return await self._rankings(event, args)
        if action == "version":
            return await self._version(event)
        if action == "query":
            return await self._query(event, args, explicit)

        # Bare prefix: decide from the argument shape.
        if args and self._is_player_query(args):
            return await self._query(event, args, explicit)
        if args:
            if request["family"] == "haix":
                return await self._augment(event, args, explicit)
            return await self._champion(event, args, explicit)
        return await self._query(event, "", explicit)

    async def _query(self, event: AstrMessageEvent, args: str, explicit: bool) -> bool:
        force = False
        kept: list[str] = []
        for token in (args or "").split():
            if token.lower() in {"刷新", "refresh", "force"}:
                force = True
            else:
                kept.append(token)
        args = " ".join(kept)
        target = await self._resolve_target(event, args)
        if isinstance(target, str):
            if args and not explicit:
                return False
            await self._send_text(event, target)
            return True
        remaining = self._cooldown_remaining(event)
        if remaining:
            await self._send_text(event, f"查询太频繁，请 {remaining} 秒后再试。")
            return True
        await self._send_player(event, target[0], target[1], target[2], force=force)
        return True

    async def _bind(self, event: AstrMessageEvent, args: str) -> bool:
        if not self.bind_enabled:
            await self._send_text(event, "账号绑定功能已关闭。")
            return True
        parsed = parse_riot_id(args)
        if parsed is None:
            await self._send_text(
                event,
                "请使用：\n/海克斯绑定 名称#Tag\n/hex bind 名称#Tag",
            )
            return True
        await self.put_kv_data(
            self._binding_key(event),
            {"gameName": parsed[0], "tagLine": parsed[1]},
        )
        await self._send_text(event, f"绑定成功：{parsed[0]}#{parsed[1]}")
        return True

    async def _unbind(self, event: AstrMessageEvent) -> bool:
        scope = self._binding_scope(event)
        await self.delete_kv_data(self._binding_key(event))
        await self._send_text(event, f"已解除{scope}绑定。")
        return True

    async def _champion(
        self, event: AstrMessageEvent, args: str, explicit: bool
    ) -> bool:
        query = args.strip()
        champion_id: int | None = None
        if query:
            resources = await self._get_resources()
            champion_id = self._find_champion(resources["champions"], query)
            if champion_id is None:
                if explicit:
                    await self._send_text(event, f"没有找到英雄：{query}")
                    return True
                return False
            await self._send_text(event, f"【正在查询英雄：{query}】")
        else:
            binding = await self._binding(event)
            if not binding:
                await self._send_text(
                    event,
                    "还没有绑定账号。请发送：\n"
                    "/海克斯绑定 名称#Tag\n"
                    "或直接查询：/海斗英雄 阿狸",
                )
                return True
            await self._send_text(event, "【正在查询：绑定账号最近使用的英雄】")
            latest = await self._bound_latest_match(event, binding)
            if isinstance(latest, str):
                await self._send_text(event, latest)
                return True
            _, self_p = latest
            champion_id = int(num(self_p.get("championId")))
            if not champion_id:
                await self._send_text(event, "最近一局没有英雄数据。")
                return True
            resources = await self._get_resources()
        try:
            detail = await self.client.get_champion_detail(champion_id)
            report = build_champion_report(detail, resources)
            report["footer"]["bot_name"] = self.bot_name
            await self._send_detail(event, report)
        except AramKitError as exc:
            await self._send_text(event, f"查询失败：{exc.message}")
        return True

    async def _augment(
        self, event: AstrMessageEvent, args: str, explicit: bool
    ) -> bool:
        query = args.strip()
        augment_id: int | None = None
        if query:
            resources = await self._get_resources()
            augment_id = self._find_augment(resources["augments"], query)
            if augment_id is None:
                if explicit:
                    await self._send_text(event, f"没有找到海克斯：{query}")
                    return True
                return False
            await self._send_text(event, f"【正在查询海克斯：{query}】")
        else:
            binding = await self._binding(event)
            if not binding:
                await self._send_text(
                    event,
                    "还没有绑定账号。请发送：\n"
                    "/海克斯绑定 名称#Tag\n"
                    "或直接查询：/海斗海克斯 泰坦的坚决",
                )
                return True
            await self._send_text(event, "【正在查询：绑定账号最近一局的海克斯】")
            latest = await self._bound_latest_match(event, binding)
            if isinstance(latest, str):
                await self._send_text(event, latest)
                return True
            _, self_p = latest
            resources = await self._get_resources()
            known_augments = resources.get("augments") or {}
            augment_ids = [
                int(num(self_p.get(f"augment{i}")))
                for i in range(6)
                if num(self_p.get(f"augment{i}")) > 0
            ]
            augment_id = next(
                (item for item in augment_ids if str(item) in known_augments),
                augment_ids[0] if augment_ids else None,
            )
            if not augment_id:
                await self._send_text(event, "最近一局没有海克斯数据。")
                return True
        try:
            detail = await self.client.get_augment_detail(augment_id)
            report = build_augment_report(detail, resources)
            report["footer"]["bot_name"] = self.bot_name
            await self._send_detail(event, report)
        except AramKitError as exc:
            await self._send_text(event, f"查询失败：{exc.message}")
        return True

    async def _rankings(self, event: AstrMessageEvent, args: str) -> bool:
        kind = "champion"
        tier = None
        page = 1
        kind_map = {
            "英雄": "champion",
            "champion": "champion",
            "hero": "champion",
            "海克斯": "augment",
            "augment": "augment",
            "装备": "item",
            "item": "item",
        }
        for token in args.split():
            mapped = kind_map.get(token.lower())
            if mapped:
                kind = mapped
            elif token.upper() in ("S", "A", "B", "C", "D"):
                tier = token.upper()
            elif token.isdigit():
                page = int(token)
        await self._send_text(event, "【正在查询排行榜…】")
        try:
            resources = await self._get_resources()
            if kind == "champion":
                payload = await self.client.get_champion_rankings()
            elif kind == "augment":
                payload = await self.client.get_augment_rankings()
            else:
                payload = await self.client.get_item_rankings()
            report = build_rankings_report(
                kind,
                payload,
                resources,
                tier=tier,
                page=page,
                page_size=10,
            )
            report["footer"]["bot_name"] = self.bot_name
            await self._send_detail(event, report)
        except AramKitError as exc:
            await self._send_text(event, f"查询失败：{exc.message}")
        return True

    async def _version(self, event: AstrMessageEvent) -> bool:
        try:
            data_version, resource_version = await self.client.get_versions()
            parts = data_version.split("-")
            patch = parts[0] if parts else data_version
            date = parts[1] if len(parts) > 1 else ""
            if len(date) == 8 and date.isdigit():
                date = f"{date[:4]}-{date[4:6]}-{date[6:]}"
            await self._send_text(
                event,
                f"海斗数据版本：{patch}\n"
                f"数据构建：{date or '—'}\n"
                f"资源版本：{resource_version}\n"
                f"数据来源：https://aramkit.cn",
            )
        except AramKitError as exc:
            await self._send_text(event, f"获取版本失败：{exc.message}")
        return True

    # ------------------------------------------------------------- listeners

    @filter.regex(PASSIVE_PATTERN.pattern)
    async def passive(self, event: AstrMessageEvent) -> None:
        """Passive trigger: 隐藏分 name#tag."""
        if not self.passive_trigger:
            return
        match = PASSIVE_PATTERN.match((event.get_message_str() or "").strip())
        if not match:
            return
        parsed = parse_riot_id(match.group(1))
        if parsed is None:
            return
        remaining = self._cooldown_remaining(event)
        if remaining:
            return
        await self._send_player(
            event,
            parsed[0],
            parsed[1],
            self._match_count(self.default_matches),
        )
        event.stop_event()

    @filter.regex(BARE_PATTERN.pattern)
    async def passive_bound(self, event: AstrMessageEvent) -> None:
        """Passive trigger: bare 隐藏分 keyword uses the group binding."""
        if not self.passive_trigger:
            return
        if not BARE_PATTERN.match((event.get_message_str() or "").strip()):
            return
        binding = await self._binding(event)
        if not binding:
            return
        remaining = self._cooldown_remaining(event)
        if remaining:
            return
        await self._send_player(
            event,
            binding[0],
            binding[1],
            self._match_count(self.default_matches),
        )
        event.stop_event()

    @filter.llm_tool(name="query_haidou_rating")
    async def query_haidou_rating(self, event: AstrMessageEvent, player: str) -> str:
        """查询玩家海克斯大乱斗隐藏分与近期战绩。

        Args:
            player(string): 玩家 Riot ID，格式为 名称#Tag，例如 DemoPlayer#00001

        Returns:
            查询结果摘要；图片会直接发送到当前会话。
        """
        if not self.llm_tool_enabled:
            return "海斗查询工具未启用。"
        parsed = parse_riot_id(player)
        if parsed is None:
            return "玩家 ID 格式不正确，请使用 名称#Tag。"
        remaining = self._cooldown_remaining(event)
        if remaining:
            return f"查询太频繁，请 {remaining} 秒后再试。"
        report = await self._send_player(
            event,
            parsed[0],
            parsed[1],
            self.default_matches,
            loading=False,
        )
        if report is None:
            return "查询失败，请稍后重试。"
        return player_report_text(report)

    # --------------------------------------------------------------- lookups

    @staticmethod
    def _find_champion(champions: dict, query: str) -> int | None:
        value = query.strip().lower()
        if not value:
            return None
        if value.isdigit() and value in champions:
            return int(value)
        for champion_id, row in champions.items():
            fields = (
                str(row.get("name") or ""),
                str(row.get("title") or ""),
                str(row.get("slug") or ""),
                str(row.get("riotId") or ""),
            )
            if value in (field.lower() for field in fields):
                return int(champion_id)
        for champion_id, row in champions.items():
            haystack = "".join(
                str(row.get(field) or "")
                for field in ("name", "title", "slug", "riotId")
            ).lower()
            if value in haystack:
                return int(champion_id)
        return None

    @staticmethod
    def _find_augment(augments: dict, query: str) -> int | None:
        value = query.strip().lower()
        if not value:
            return None
        if value.isdigit() and value in augments:
            return int(value)
        for augment_id, row in augments.items():
            fields = (str(row.get("name") or ""), str(row.get("slug") or ""))
            if value in (field.lower() for field in fields):
                return int(augment_id)
        for augment_id, row in augments.items():
            haystack = (str(row.get("name") or "") + str(row.get("slug") or "")).lower()
            if value in haystack:
                return int(augment_id)
        return None
