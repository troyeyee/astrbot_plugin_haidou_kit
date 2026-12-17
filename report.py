"""Turn ARAMKit payloads into display-ready view models."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from zoneinfo import ZoneInfo

CN_TZ = ZoneInfo("Asia/Shanghai")

GRADE_COLORS = {
    "S": "#b8860b",
    "A": "#7c3aed",
    "B": "#2563eb",
    "C": "#6b7280",
    "D": "#dc2626",
    "—": "#9ca3af",
}

# Tencent CN platform IDs. Unknown IDs are displayed as-is.
PLATFORM_NAMES = {
    "HN1": "艾欧尼亚",
    "HN2": "比尔吉沃特",
    "HN3": "祖安",
    "HN4": "诺克萨斯",
    "HN5": "班德尔城",
    "HN6": "德玛西亚",
    "HN7": "皮尔特沃夫",
    "HN8": "战争学院",
    "HN9": "弗雷尔卓德",
    "HN10": "巨神峰",
    "HN11": "雷瑟守备",
    "HN12": "无畏先锋",
    "HN13": "裁决之地",
    "HN14": "黑色玫瑰",
    "HN15": "暗影岛",
    "HN16": "恕瑞玛",
    "HN17": "钢铁烈阳",
    "HN18": "水晶之痕",
    "HN19": "均衡教派",
    "HN20": "影流",
    "HN21": "守望之海",
    "HN22": "征服之海",
    "HN23": "卡拉曼达",
    "HN24": "巨龙之巢",
    "HN25": "教育网专区",
    "HN26": "男爵领域",
    "HN27": "峡谷之巅",
}


def num(value: Any) -> float:
    """Convert API numbers defensively."""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def pct(value: float, digits: int = 1) -> str:
    """Format a ratio as a percentage."""
    return f"{value * 100:.{digits}f}%"


def one_decimal(value: float) -> str:
    """Round half up to one decimal, matching the reference card."""
    return str(Decimal(str(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def ratio(part: float, total: float) -> float:
    """Safe division for share metrics."""
    return part / total if total else 0.0


def fmt_duration(seconds: float) -> str:
    """Format seconds as ``MM:SS``."""
    total = int(round(seconds))
    return f"{total // 60}:{total % 60:02d}"


def fmt_amount(value: float) -> str:
    """Format large numbers with a Chinese 万 suffix."""
    if value >= 10000:
        return f"{value / 10000:.1f}万"
    return str(int(round(value)))


def parse_dt(value: Any) -> datetime | None:
    """Parse an ISO timestamp from the API."""
    if not value or not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(CN_TZ)


def fmt_time(value: datetime | None) -> str:
    """Format a timestamp for the card."""
    return value.strftime("%m-%d %H:%M") if value else "—"


def fmt_ago(value: datetime | None, now: datetime) -> str:
    """Format a relative timestamp."""
    if value is None:
        return ""
    seconds = max(0, int((now - value).total_seconds()))
    if seconds < 60:
        return "刚刚"
    if seconds < 3600:
        return f"{seconds // 60}分钟前"
    if seconds < 86400:
        return f"{seconds // 3600}小时前"
    if seconds < 86400 * 7:
        return f"{seconds // 86400}天前"
    return value.strftime("%m-%d")


def grade_for(score: Any, thresholds: dict[str, Any], labels: dict[str, Any]) -> dict:
    """Map a 0-100 performance score to a configurable grade."""
    if score is None:
        return {
            "letter": "—",
            "label": str(labels.get("—", "未评级")),
            "color": GRADE_COLORS["—"],
        }
    value = num(score)
    ordered = sorted(
        ((str(letter), num(limit)) for letter, limit in thresholds.items()),
        key=lambda item: item[1],
        reverse=True,
    )
    for letter, limit in ordered:
        if value >= limit:
            return {
                "letter": letter,
                "label": str(labels.get(letter, letter)),
                "color": GRADE_COLORS.get(letter, GRADE_COLORS["—"]),
            }
    return {
        "letter": "—",
        "label": str(labels.get("—", "未评级")),
        "color": GRADE_COLORS["—"],
    }


def champion_info(resources: dict, champion_id: Any) -> dict:
    """Resolve a champion id to name/icon data."""
    key = str(champion_id or "")
    row = (resources.get("champions") or {}).get(key) or {}
    return {
        "id": key,
        "name": row.get("name") or f"英雄 {key or '?'}",
        "title": row.get("title") or "",
        "icon": row.get("icon") or "",
    }


def augment_info(resources: dict, augment_id: Any) -> dict:
    """Resolve an augment id to name/icon/tooltip data."""
    key = str(augment_id or "")
    row = (resources.get("augments") or {}).get(key) or {}
    return {
        "id": key,
        "name": row.get("name") or f"海克斯 {key or '?'}",
        "icon": row.get("icon") or "",
        "rarity": row.get("rarity") or "",
        "description": tooltip_text(row.get("tooltip") or {}),
    }


def item_info(resources: dict, item_id: Any) -> dict:
    """Resolve an item id to name/icon data."""
    key = str(item_id or "")
    row = (resources.get("items") or {}).get(key) or {}
    return {
        "id": key,
        "name": row.get("name") or f"装备 {key or '?'}",
        "icon": row.get("icon") or "",
    }


def spell_info(resources: dict, spell_id: Any) -> dict:
    """Resolve a summoner spell id to name/icon data."""
    key = str(spell_id or "")
    row = (resources.get("spells") or {}).get(key) or {}
    return {
        "id": key,
        "name": row.get("name") or f"技能 {key or '?'}",
        "icon": row.get("icon") or "",
    }


def tooltip_text(tooltip: dict) -> str:
    """Flatten ARAMKit tooltip blocks into plain text."""
    parts: list[str] = []
    for block in tooltip.get("blocks") or []:
        for span in block.get("spans") or []:
            if span.get("type") == "text":
                parts.append(str(span.get("text") or ""))
            elif span.get("type") == "icon":
                parts.append(str(span.get("label") or ""))
    return "".join(parts).strip()


def build_player_report(
    data: dict,
    resources: dict,
    *,
    limit: int,
    thresholds: dict[str, Any],
    labels: dict[str, Any],
    display_limit: int | None = None,
    platform_names: dict[str, str] | None = None,
    bot_name: str = "海斗工具箱",
    now: datetime | None = None,
) -> dict:
    """Build the player card view model.

    Args:
        data: ``/rating`` response data.
        resources: Static resource maps.
        limit: Maximum matches used for the summary statistics.
        thresholds: Grade score thresholds.
        labels: Grade labels.
        display_limit: Maximum match rows rendered in the card. Defaults to
            ``limit``. The summary still uses up to ``limit`` matches.
        platform_names: Optional platform id to server name map.
        bot_name: Footer bot name.
        now: Injectable clock for tests.

    Returns:
        A template-ready dict.
    """
    now = now or datetime.now(CN_TZ)
    platform_names = platform_names or PLATFORM_NAMES
    all_matches = list(data.get("matches") or [])
    all_matches.sort(
        key=lambda match: str(match.get("gameCreationTime") or ""),
        reverse=True,
    )
    raw_matches = all_matches[: max(1, int(limit))]

    matches: list[dict] = []
    wins = 0
    total_k = total_d = total_a = 0.0
    total_damage = total_gold = total_duration = 0.0
    kp_values: list[float] = []
    damage_shares: list[float] = []
    tank_shares: list[float] = []
    gold_shares: list[float] = []
    cs_shares: list[float] = []
    performance_values: list[float] = []
    side_groups: dict[str, list[bool]] = {"蓝方": [], "红方": []}

    for raw in raw_matches:
        participants = raw.get("participants") or []
        self_p = next((p for p in participants if p.get("isSelf")), None)
        if self_p is None:
            self_p = next(
                (
                    p
                    for p in participants
                    if p.get("gameName") == data.get("gameName")
                    and str(p.get("tagLine")) == str(data.get("tagLine"))
                ),
                None,
            )
        if self_p is None:
            continue

        team_id = self_p.get("teamId")
        team = [p for p in participants if p.get("teamId") == team_id]
        team_kills = sum(num(p.get("kills")) for p in team)
        team_damage = sum(num(p.get("totalDamage")) for p in team)
        team_taken = sum(num(p.get("totalDamageTaken")) for p in team)
        team_gold = sum(num(p.get("goldEarned")) for p in team)
        team_cs = sum(num(p.get("totalMinionsKilled")) for p in team)

        self_k = num(self_p.get("kills"))
        self_d = num(self_p.get("deaths"))
        self_a = num(self_p.get("assists"))
        self_damage = num(self_p.get("totalDamage"))
        self_taken = num(self_p.get("totalDamageTaken"))
        self_gold = num(self_p.get("goldEarned"))
        self_cs = num(self_p.get("totalMinionsKilled"))

        kp = self_p.get("killParticipation")
        if kp is None:
            kp = ratio(self_k + self_a, team_kills)
        kp = num(kp)
        damage_share = ratio(self_damage, team_damage)
        tank_share = ratio(self_taken, team_taken)
        gold_share = ratio(self_gold, team_gold)
        cs_share = ratio(self_cs, team_cs)
        conversion = ratio(self_damage, self_gold)
        kda = ratio(self_k + self_a, max(1.0, self_d))

        win = int(num(raw.get("matchResult"))) % 2 == 0
        side = (
            "蓝方"
            if team_id == 100
            else ("红方" if team_id == 200 else f"队伍{team_id}")
        )
        if side in side_groups:
            side_groups[side].append(win)

        created = parse_dt(raw.get("gameCreationTime"))
        performance_score = self_p.get("performanceScore")
        champion = champion_info(resources, self_p.get("championId"))

        items = [
            item_info(resources, self_p.get(f"item{i}"))
            for i in range(6)
            if num(self_p.get(f"item{i}")) > 0
        ]
        augments = [
            augment_info(resources, self_p.get(f"augment{i}"))
            for i in range(6)
            if num(self_p.get(f"augment{i}")) > 0
        ]
        spells = [
            spell_info(resources, self_p.get(f"spell{i}"))
            for i in range(2)
            if num(self_p.get(f"spell{i}")) > 0
        ]

        teammates = []
        for player in team:
            if player is self_p:
                continue
            rating = player.get("rating")
            mates_champion = champion_info(resources, player.get("championId"))
            teammates.append(
                {
                    "name": str(player.get("gameName") or ""),
                    "tag": str(player.get("tagLine") or ""),
                    "label": f"{player.get('gameName') or ''}#{player.get('tagLine') or ''}",
                    "rating_text": str(int(num(rating)))
                    if rating is not None
                    else "未收录",
                    "champion": mates_champion,
                }
            )

        ally_avg = (
            raw.get("blueAvgRating") if team_id == 100 else raw.get("redAvgRating")
        )
        enemy_avg = (
            raw.get("redAvgRating") if team_id == 100 else raw.get("blueAvgRating")
        )

        matches.append(
            {
                "index_text": f"#{len(matches) + 1:02d}",
                "win": win,
                "result": "胜利" if win else "失败",
                "side": side,
                "time_text": fmt_time(created),
                "ago": fmt_ago(created, now),
                "duration_text": f"{max(1, round(num(raw.get('durationSeconds')) / 60))}分钟",
                "champion": champion,
                "kills": int(self_k),
                "deaths": int(self_d),
                "assists": int(self_a),
                "kda_text": f"{kda:.2f}",
                "kill_participation_text": pct(kp, 0),
                "gold_share_text": pct(gold_share, 0),
                "damage_share_text": pct(damage_share, 0),
                "tank_share_text": pct(tank_share, 0),
                "damage_conversion_text": pct(conversion, 0),
                "damage_text": fmt_amount(self_damage),
                "gold_text": fmt_amount(self_gold),
                "performance_score": int(num(performance_score))
                if performance_score is not None
                else None,
                "grade": grade_for(performance_score, thresholds, labels),
                "avg_rating": int(num(raw.get("avgRating")))
                if raw.get("avgRating") is not None
                else None,
                "ally_avg": int(num(ally_avg)) if ally_avg is not None else None,
                "enemy_avg": int(num(enemy_avg)) if enemy_avg is not None else None,
                "items": items,
                "empty_item_slots": max(0, 6 - len(items)),
                "augments": augments,
                "spells": spells,
                "teammates": teammates,
            }
        )

        wins += 1 if win else 0
        total_k += self_k
        total_d += self_d
        total_a += self_a
        total_damage += self_damage
        total_gold += self_gold
        total_duration += num(raw.get("durationSeconds"))
        kp_values.append(kp)
        damage_shares.append(damage_share)
        tank_shares.append(tank_share)
        gold_shares.append(gold_share)
        cs_shares.append(cs_share)
        if performance_score is not None:
            performance_values.append(num(performance_score))

    count = len(matches)
    win_rate = ratio(wins, count)
    avg_kda = ratio(total_k + total_a, max(1.0, total_d))
    avg_duration = ratio(total_duration, count)
    conversion = ratio(total_damage, total_gold)

    summary_stats = [
        {"label": "场均 KDA", "value": f"{avg_kda:.2f}"},
        {"label": "参团率", "value": pct(ratio(sum(kp_values), count))},
        {"label": "伤害比", "value": pct(ratio(sum(damage_shares), count))},
        {"label": "承伤比", "value": pct(ratio(sum(tank_shares), count))},
        {"label": "经济比", "value": pct(ratio(sum(gold_shares), count))},
        {"label": "补刀比", "value": pct(ratio(sum(cs_shares), count))},
        {"label": "伤害转化", "value": pct(conversion)},
        {"label": "场均时长", "value": fmt_duration(avg_duration)},
    ]

    side_rows = []
    for name in ("蓝方", "红方"):
        group = side_groups[name]
        games = len(group)
        side_wins = sum(1 for won in group if won)
        side_rows.append(
            {
                "name": name,
                "games": games,
                "record": f"{side_wins}胜{games - side_wins}负",
                "share": pct(ratio(games, count)) if count else "0.0%",
                "win_rate": pct(ratio(side_wins, games)) if games else "—",
            }
        )

    rating = data.get("rating")
    rating_type = data.get("ratingType", 0)
    margin = data.get("marginOfError")
    performance = data.get("performanceScore")
    last_match = parse_dt(data.get("remoteLastMatchTime"))
    if last_match is None and matches:
        last_match = parse_dt(raw_matches[0].get("gameCreationTime"))

    platform_id = str(data.get("platformId") or "")
    display_id = f"{data.get('gameName') or ''}#{data.get('tagLine') or ''}"

    return {
        "player": {
            "display_id": display_id,
            "game_name": str(data.get("gameName") or ""),
            "tag_line": str(data.get("tagLine") or ""),
            "platform": platform_names.get(platform_id, platform_id or "未知大区"),
            "platform_id": platform_id,
            "last_match": fmt_time(last_match),
            "sample": count,
            "rating_text": str(int(num(rating))) if rating is not None else "—",
            "rating_label": "推算隐藏分" if rating_type else "隐藏分",
            "rating_type": rating_type,
            "margin_text": f"±{int(num(margin))}" if margin is not None else "",
            "performance_score": int(num(performance))
            if performance is not None
            else None,
            "performance_text": f"{int(num(performance))}/100"
            if performance is not None
            else "—/100",
            "grade": grade_for(performance, thresholds, labels),
            "tags": [str(tag) for tag in (data.get("performanceComment") or [])][:4],
        },
        "summary": {
            "sample": count,
            "wins": wins,
            "losses": count - wins,
            "win_rate": pct(win_rate),
            "win_rate_value": round(win_rate * 100, 1),
            "record": f"{wins}胜{count - wins}负",
            "avg_performance": (
                one_decimal(sum(performance_values) / len(performance_values))
                if performance_values
                else "—"
            ),
            "stats": summary_stats,
            "side_rows": side_rows,
        },
        "matches": (
            matches[: max(1, int(display_limit))]
            if display_limit is not None
            else matches
        ),
        "footer": {
            "bot_name": bot_name,
            "query_time": now.strftime("%Y-%m-%d %H:%M:%S"),
            "source": "数据源自 ARAMKit",
            "disclaimer": "该查询仅为海克斯乱斗模式隐藏分，非官方数据，仅供娱乐参考。",
        },
    }


def _rank_row(
    row: dict,
    resources: dict,
    kind: str,
    *,
    name_override: str | None = None,
    icon_override: str | None = None,
) -> dict:
    """Enrich a ranking row for the generic detail template."""
    item_id = (
        row.get("id")
        or row.get("championId")
        or row.get("augmentId")
        or row.get("itemId")
    )
    if kind == "champion":
        info = champion_info(resources, item_id)
    elif kind == "augment":
        info = augment_info(resources, item_id)
    elif kind == "item":
        info = item_info(resources, item_id)
    else:
        info = {"name": str(item_id), "icon": ""}
    meta_bits = []
    if row.get("winRate") is not None:
        meta_bits.append(f"胜率 {pct(num(row.get('winRate')))}")
    if row.get("pickRate") is not None:
        meta_bits.append(f"选取 {pct(num(row.get('pickRate')))}")
    if row.get("sampleCount") is not None:
        meta_bits.append(f"样本 {fmt_amount(num(row.get('sampleCount')))}")
    return {
        "id": item_id,
        "name": name_override or info.get("name", "—"),
        "icon": icon_override if icon_override is not None else info.get("icon", ""),
        "meta": " · ".join(meta_bits),
        "badge": {
            "letter": str(row.get("tier") or ""),
            "label": "",
            "color": GRADE_COLORS.get(str(row.get("tier") or ""), GRADE_COLORS["—"]),
        },
        "win_rate": pct(num(row.get("winRate")))
        if row.get("winRate") is not None
        else "—",
        "pick_rate": pct(num(row.get("pickRate")))
        if row.get("pickRate") is not None
        else "—",
        "sample": fmt_amount(num(row.get("sampleCount"))),
    }


def _item_set_name(ids: list[Any], resources: dict) -> str:
    names = [item_info(resources, item_id).get("name", "") for item_id in ids]
    return " → ".join(name for name in names if name)


def build_champion_report(detail: dict, resources: dict, *, limit: int = 10) -> dict:
    """Build a champion overview card."""
    champ = detail.get("champion") or {}
    stats = champ.get("stats") or {}
    tier = str(champ.get("tier") or "")
    champion = champion_info(resources, champ.get("id"))

    sections = []
    augment_rows = [
        _rank_row(row, resources, "augment")
        for row in ((detail.get("augments") or {}).get("all") or [])[:limit]
    ]
    if augment_rows:
        sections.append({"title": "推荐海克斯", "rows": augment_rows})

    combo_rows = []
    for row in (detail.get("augmentCombinations") or [])[:5]:
        ids = row.get("augmentIds") or []
        names = [
            augment_info(resources, augment_id).get("name", "") for augment_id in ids
        ]
        combo_rows.append(
            {
                "icon": augment_info(resources, ids[0]).get("icon", "") if ids else "",
                "name": " + ".join(name for name in names if name),
                "meta": f"胜率 {pct(num(row.get('winRate')))} · 样本 {fmt_amount(num(row.get('sampleCount')))}",
                "badge": {"letter": "", "label": "", "color": GRADE_COLORS["—"]},
            }
        )
    if combo_rows:
        sections.append({"title": "海克斯组合", "rows": combo_rows})

    skill_rows = [
        {
            "icon": "",
            "name": str(row.get("order") or ""),
            "meta": f"胜率 {pct(num(row.get('winRate')))} · 选取 {pct(num(row.get('pickRate')))}",
            "badge": {"letter": "", "label": "", "color": GRADE_COLORS["—"]},
        }
        for row in (detail.get("skills") or [])[:3]
    ]
    if skill_rows:
        sections.append({"title": "技能加点", "rows": skill_rows})

    item_rows = [
        _rank_row(row, resources, "item")
        for row in (
            ((detail.get("items") or {}).get("filtered") or {}).get("all") or []
        )[:8]
    ]
    if item_rows:
        sections.append({"title": "核心装备", "rows": item_rows})

    build_rows = []
    archetypes = ((detail.get("builds") or {}).get("filtered") or {}).get(
        "archetypes"
    ) or []
    for archetype in archetypes[:2]:
        for profile in (archetype.get("profiles") or [])[:2]:
            ids = [item.get("id") for item in (profile.get("itemSet") or [])]
            build_rows.append(
                {
                    "icon": item_info(resources, ids[0]).get("icon", "") if ids else "",
                    "name": _item_set_name(ids, resources) or "推荐出装",
                    "meta": f"胜率 {pct(num(profile.get('winRate')))} · 选取 {pct(num(profile.get('pickRate')))}",
                    "badge": {"letter": "", "label": "", "color": GRADE_COLORS["—"]},
                }
            )
    if build_rows:
        sections.append({"title": "出装路线", "rows": build_rows[:5]})

    spell_rows = []
    for row in (detail.get("summoners") or [])[:3]:
        spells = [
            spell_info(resources, entry.get("id"))
            for entry in (row.get("spells") or [])
        ]
        spell_rows.append(
            {
                "icon": spells[0].get("icon", "") if spells else "",
                "name": " + ".join(spell.get("name", "") for spell in spells),
                "meta": f"胜率 {pct(num(row.get('winRate')))} · 选取 {pct(num(row.get('pickRate')))}",
                "badge": {"letter": "", "label": "", "color": GRADE_COLORS["—"]},
            }
        )
    if spell_rows:
        sections.append({"title": "召唤师技能", "rows": spell_rows})

    return {
        "title": f"{champion.get('name', '')} {champion.get('title', '')}".strip(),
        "subtitle": "海克斯大乱斗 · 英雄报告",
        "icon": champion.get("icon", ""),
        "badge": {
            "letter": tier,
            "label": "梯队",
            "color": GRADE_COLORS.get(tier, GRADE_COLORS["—"]),
        },
        "stats": [
            {"label": "胜率", "value": pct(num(stats.get("winRate")))},
            {"label": "选取率", "value": pct(num(stats.get("pickRate")))},
            {"label": "KDA", "value": f"{num(stats.get('kda')):.2f}"},
            {"label": "样本", "value": fmt_amount(num(stats.get("sampleCount")))},
        ],
        "sections": sections,
        "footer": {
            "bot_name": "海斗工具箱",
            "query_time": datetime.now(CN_TZ).strftime("%Y-%m-%d %H:%M:%S"),
            "source": "数据源自 ARAMKit",
            "disclaimer": "版本数据随 ARAMKit 更新，非官方数据，仅供娱乐参考。",
        },
    }


def build_augment_report(detail: dict, resources: dict, *, limit: int = 10) -> dict:
    """Build an augment overview card."""
    aug = detail.get("augment") or {}
    info = augment_info(resources, aug.get("id"))
    tier = str(aug.get("tier") or "")

    sections = []
    champion_rows = [
        _rank_row(row, resources, "champion")
        for row in ((detail.get("champions") or {}).get("all") or [])[:limit]
    ]
    if champion_rows:
        sections.append({"title": "适配英雄", "rows": champion_rows})

    combo_rows = []
    for row in (detail.get("combinations") or [])[:5]:
        ids = row.get("augmentIds") or []
        names = [
            augment_info(resources, augment_id).get("name", "") for augment_id in ids
        ]
        combo_rows.append(
            {
                "icon": augment_info(resources, ids[0]).get("icon", "") if ids else "",
                "name": " + ".join(name for name in names if name),
                "meta": f"胜率 {pct(num(row.get('winRate')))} · 选取 {pct(num(row.get('pickRate')))}",
                "badge": {"letter": "", "label": "", "color": GRADE_COLORS["—"]},
            }
        )
    if combo_rows:
        sections.append({"title": "海克斯组合", "rows": combo_rows})

    item_rows = [
        _rank_row(row, resources, "item")
        for row in ((detail.get("items") or {}).get("all") or [])[:8]
    ]
    if item_rows:
        sections.append({"title": "搭配装备", "rows": item_rows})

    return {
        "title": info.get("name", "海克斯详情"),
        "subtitle": "海克斯大乱斗 · 海克斯详情",
        "icon": info.get("icon", ""),
        "badge": {
            "letter": tier,
            "label": "梯队",
            "color": GRADE_COLORS.get(tier, GRADE_COLORS["—"]),
        },
        "description": info.get("description", ""),
        "stats": [
            {"label": "胜率", "value": pct(num(aug.get("winRate")))},
            {"label": "选取率", "value": pct(num(aug.get("pickRate")))},
            {"label": "样本", "value": fmt_amount(num(aug.get("sampleCount")))},
            {
                "label": "排名",
                "value": f"#{int(num(aug.get('rank')))}" if aug.get("rank") else "—",
            },
        ],
        "sections": sections,
        "footer": {
            "bot_name": "海斗工具箱",
            "query_time": datetime.now(CN_TZ).strftime("%Y-%m-%d %H:%M:%S"),
            "source": "数据源自 ARAMKit",
            "disclaimer": "版本数据随 ARAMKit 更新，非官方数据，仅供娱乐参考。",
        },
    }


def build_rankings_report(
    kind: str,
    payload: dict,
    resources: dict,
    *,
    tier: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> dict:
    """Build a paginated ranking card for champions/augments/items."""
    kind_names = {"champion": "英雄", "augment": "海克斯", "item": "装备"}
    kind_name = kind_names.get(kind, kind)
    rows = payload.get("rows") or payload.get("all") or []
    if tier:
        rows = [
            row for row in rows if str(row.get("tier") or "").upper() == tier.upper()
        ]
    page = max(1, int(page))
    page_size = max(1, int(page_size))
    total = len(rows)
    start = (page - 1) * page_size
    page_rows = rows[start : start + page_size]

    return {
        "title": f"{kind_name}排行",
        "subtitle": f"海克斯大乱斗 · 第 {page} 页"
        + (f" · {tier} 梯队" if tier else ""),
        "icon": "",
        "badge": {"letter": "", "label": "", "color": GRADE_COLORS["—"]},
        "stats": [
            {"label": "条目", "value": str(total)},
            {
                "label": "页码",
                "value": f"{page}/{(total + page_size - 1) // page_size or 1}",
            },
        ],
        "sections": [
            {
                "title": f"{kind_name}排行",
                "rows": [_rank_row(row, resources, kind) for row in page_rows],
            }
        ],
        "footer": {
            "bot_name": "海斗工具箱",
            "query_time": datetime.now(CN_TZ).strftime("%Y-%m-%d %H:%M:%S"),
            "source": "数据源自 ARAMKit",
            "disclaimer": "版本数据随 ARAMKit 更新，非官方数据，仅供娱乐参考。",
        },
    }


def player_report_text(report: dict) -> str:
    """Compact text fallback for the player card."""
    player = report.get("player") or {}
    summary = report.get("summary") or {}
    matches = report.get("matches") or []
    lines = [
        f"【{player.get('display_id', '')}】{player.get('platform', '')}",
        f"{player.get('rating_label', '隐藏分')} {player.get('rating_text', '—')} "
        f"{player.get('margin_text', '')}｜表现分 {player.get('performance_text', '—')}"
        f"｜{player.get('grade', {}).get('letter', '—')} {player.get('grade', {}).get('label', '')}",
        f"近 {summary.get('sample', 0)} 场 {summary.get('record', '')}"
        f"｜胜率 {summary.get('win_rate', '—')}",
    ]
    stats = "｜".join(
        f"{item.get('label')} {item.get('value')}"
        for item in summary.get("stats") or []
    )
    if stats:
        lines.append(stats)
    for match in matches[:5]:
        lines.append(
            f"{match.get('time_text')} {match.get('result')} {match.get('side')} "
            f"{match.get('champion', {}).get('name')} "
            f"{match.get('kills')}/{match.get('deaths')}/{match.get('assists')} "
            f"表现分 {match.get('performance_score')}"
        )
    lines.append(
        f"{report.get('footer', {}).get('source', '')}｜{report.get('footer', {}).get('disclaimer', '')}"
    )
    return "\n".join(lines)


def detail_report_text(report: dict) -> str:
    """Compact text fallback for champion/augment/ranking cards."""
    lines = [
        f"【{report.get('title', '')}】{report.get('subtitle', '')}",
        "｜".join(
            f"{item.get('label')} {item.get('value')}"
            for item in report.get("stats") or []
        ),
    ]
    description = report.get("description")
    if description:
        lines.append(description)
    for section in report.get("sections") or []:
        lines.append(f"· {section.get('title', '')}")
        for row in (section.get("rows") or [])[:8]:
            badge = row.get("badge") or {}
            prefix = f"{badge.get('letter')} " if badge.get("letter") else ""
            lines.append(
                f"  {prefix}{row.get('name', '')} {row.get('meta', '')}".strip()
            )
    lines.append(
        f"{report.get('footer', {}).get('source', '')}｜{report.get('footer', {}).get('disclaimer', '')}"
    )
    return "\n".join(lines)
