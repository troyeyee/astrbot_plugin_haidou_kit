from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

PLUGIN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_DIR))

from report import build_player_report  # noqa: E402

THRESHOLDS = {"S": 90, "A": 80, "B": 60, "C": 50, "D": 0}
LABELS = {
    "S": "赤兔马",
    "A": "汗血宝马",
    "B": "上等马",
    "C": "中等马",
    "D": "下等马",
}
RESOURCES = {
    "champions": {
        "800": {
            "name": "流光镜影",
            "title": "梅尔",
            "icon": "assets/champion/800.webp",
        }
    },
    "augments": {
        "2005": {
            "name": "史上最大雪球",
            "icon": "assets/augment/2005.webp",
        }
    },
    "items": {
        "126697": {
            "name": "巨型九头蛇",
            "icon": "assets/item/126697.webp",
        }
    },
    "spells": {
        "4": {"name": "闪现", "icon": "assets/summoner/4.webp"},
        "32": {"name": "标记", "icon": "assets/summoner/32.webp"},
    },
}


def load_player_report(display_limit: int | None = None) -> dict:
    fixture = (
        Path(__file__).parent / "fixtures" / "rating_demo.json"
    )
    data = json.loads(fixture.read_text(encoding="utf-8"))["data"]
    return build_player_report(
        data,
        RESOURCES,
        limit=20,
        display_limit=display_limit,
        thresholds=THRESHOLDS,
        labels=LABELS,
        now=datetime.fromisoformat("2026-12-08T14:00:00+08:00"),
    )
