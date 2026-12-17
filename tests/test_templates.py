from __future__ import annotations

from jinja2 import Environment, FileSystemLoader, select_autoescape

from helpers import PLUGIN_DIR, load_player_report
from report import (
    build_augment_report,
    build_champion_report,
    build_rankings_report,
)

PLACEHOLDER = "data:image/svg+xml;base64,PHN2Zy8+"

DETAIL_RESOURCES = {
    "champions": {
        "103": {
            "name": "九尾妖狐",
            "title": "阿狸",
            "icon": "assets/champion/103.webp",
        },
        "157": {
            "name": "疾风剑豪",
            "title": "亚索",
            "icon": "assets/champion/157.webp",
        },
    },
    "augments": {
        "1156": {"name": "回归基本功", "icon": "assets/augment/1156.webp"},
        "1030": {"name": "巫师式思考", "icon": "assets/augment/1030.webp"},
        "1019": {"name": "泰坦的坚决", "icon": "assets/augment/1019.webp"},
        "1058": {"name": "虚幻武器", "icon": "assets/augment/1058.webp"},
    },
    "items": {
        "3008": {"name": "狂徒铠甲", "icon": "assets/item/3008.webp"},
        "6655": {"name": "卢登的伙伴", "icon": "assets/item/6655.webp"},
        "3089": {"name": "灭世者的死亡之帽", "icon": "assets/item/3089.webp"},
    },
    "spells": {
        "4": {"name": "闪现", "icon": "assets/summoner/4.webp"},
        "6": {"name": "疾跑", "icon": "assets/summoner/6.webp"},
    },
}

CHAMPION_DETAIL = {
    "champion": {
        "id": 103,
        "tier": "S",
        "stats": {
            "winRate": 0.5218,
            "pickRate": 0.0606,
            "kda": 4.175,
            "sampleCount": 3875276,
        },
    },
    "augments": {
        "all": [
            {
                "id": 1156,
                "rank": 1,
                "tier": "S",
                "winRate": 0.5654,
                "pickRate": 0.0567,
                "sampleCount": 164125,
            }
        ]
    },
    "augmentCombinations": [
        {"augmentIds": [1030, 1156], "winRate": 0.6152, "sampleCount": 14201}
    ],
    "skills": [{"order": "Q>W>E", "winRate": 0.5308, "pickRate": 0.674}],
    "items": {
        "filtered": {
            "all": [
                {
                    "id": 3008,
                    "rank": 1,
                    "winRate": 0.5436,
                    "pickRate": 0.1245,
                    "sampleCount": 461066,
                }
            ]
        }
    },
    "builds": {
        "filtered": {
            "archetypes": [
                {
                    "profiles": [
                        {
                            "itemSet": [{"id": 6655}, {"id": 3089}],
                            "winRate": 0.5282,
                            "pickRate": 0.2939,
                        }
                    ]
                }
            ]
        }
    },
    "summoners": [
        {
            "spells": [{"id": 4}, {"id": 6}],
            "winRate": 0.5276,
            "pickRate": 0.4418,
        }
    ],
}

AUGMENT_DETAIL = {
    "augment": {
        "id": 1019,
        "rank": 1,
        "tier": "S",
        "winRate": 0.55,
        "pickRate": 0.01,
        "sampleCount": 100000,
    },
    "champions": {
        "all": [
            {
                "championId": 103,
                "tier": "S",
                "winRate": 0.56,
                "pickRate": 0.06,
                "sampleCount": 10000,
            }
        ]
    },
    "combinations": [
        {"augmentIds": [1019, 1058], "winRate": 0.54, "pickRate": 0.03}
    ],
    "items": {
        "all": [
            {
                "id": 3008,
                "tier": "S",
                "winRate": 0.54,
                "pickRate": 0.12,
                "sampleCount": 10000,
            }
        ]
    },
}


def render(name: str, report: dict) -> str:
    env = Environment(
        loader=FileSystemLoader(str(PLUGIN_DIR)),
        autoescape=select_autoescape(["html", "xml"]),
    )
    return env.get_template(name).render(
        **report,
        icons={},
        placeholder=PLACEHOLDER,
    )


def test_player_template_renders_reference_values() -> None:
    html = render("template.html", load_player_report())
    assert "DemoPlayer#00001" in html
    assert "2116" in html
    assert "±176" in html
    assert "12胜8负" in html
    assert "上等马" in html
    assert "流光镜影" in html
    assert "ARAMKit" in html
    assert "该查询仅为海克斯乱斗模式隐藏分" in html


def test_champion_template_sections() -> None:
    report = build_champion_report(CHAMPION_DETAIL, DETAIL_RESOURCES)
    html = render("detail.html", report)
    assert "九尾妖狐" in html
    assert "推荐海克斯" in html
    assert "海克斯组合" in html
    assert "技能加点" in html
    assert "核心装备" in html
    assert "出装路线" in html
    assert "召唤师技能" in html


def test_augment_template_sections() -> None:
    report = build_augment_report(AUGMENT_DETAIL, DETAIL_RESOURCES)
    html = render("detail.html", report)
    assert "泰坦的坚决" in html
    assert "适配英雄" in html
    assert "九尾妖狐" in html
    assert "海克斯组合" in html


def test_rankings_template() -> None:
    payload = {
        "rows": [
            {
                "id": 157,
                "rank": 1,
                "tier": "S",
                "winRate": 0.589,
                "pickRate": 0.1177,
                "sampleCount": 7527282,
            }
        ]
    }
    report = build_rankings_report("champion", payload, DETAIL_RESOURCES)
    html = render("detail.html", report)
    assert "英雄排行" in html
    assert "疾风剑豪" in html
    assert "58.9%" in html
