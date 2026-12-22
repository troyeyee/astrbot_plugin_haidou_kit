from __future__ import annotations

from aramkit import AramKitClient, parse_riot_id, solve_web_rating_challenge
from helpers import LABELS, THRESHOLDS, load_player_report
from report import grade_for


def test_parse_riot_id() -> None:
    assert parse_riot_id("DemoPlayer#00001") == (
        "DemoPlayer",
        "00001",
    )
    assert parse_riot_id("DemoPlayer＃00001") == (
        "DemoPlayer",
        "00001",
    )
    assert parse_riot_id(" DemoPlayer # 00001 ") == (
        "DemoPlayer",
        "00001",
    )
    assert parse_riot_id("The Rock#18033") == ("The Rock", "18033")
    assert parse_riot_id("DemoPlayer") is None
    assert parse_riot_id("DemoPlayer#") is None
    assert parse_riot_id("DemoPlayer#中文") is None


def test_grade_mapping() -> None:
    assert grade_for(47, THRESHOLDS, LABELS)["letter"] == "D"
    assert grade_for(50, THRESHOLDS, LABELS)["letter"] == "C"
    assert grade_for(60, THRESHOLDS, LABELS)["letter"] == "B"
    assert grade_for(80, THRESHOLDS, LABELS)["letter"] == "A"
    assert grade_for(90, THRESHOLDS, LABELS)["letter"] == "S"
    assert grade_for(None, THRESHOLDS, LABELS)["letter"] == "—"


def test_player_summary_matches_reference_values() -> None:
    report = load_player_report()
    stats = {item["label"]: item["value"] for item in report["summary"]["stats"]}
    assert report["summary"]["sample"] == 20
    assert report["summary"]["record"] == "12胜8负"
    assert report["summary"]["win_rate"] == "60.0%"
    assert report["summary"]["avg_performance"] == "62.6"
    assert stats["场均 KDA"] == "4.04"
    assert stats["参团率"] == "68.8%"
    assert stats["伤害比"] == "21.7%"
    assert stats["承伤比"] == "19.1%"
    assert stats["经济比"] == "20.5%"
    assert stats["补刀比"] == "26.3%"
    assert stats["伤害转化"] == "214.1%"
    assert stats["场均时长"] == "15:30"


def test_display_limit_keeps_full_summary() -> None:
    report = load_player_report(display_limit=5)
    assert report["summary"]["sample"] == 20
    assert report["summary"]["record"] == "12胜8负"
    assert len(report["matches"]) == 5
    assert report["matches"][0]["champion"]["name"] == "流光镜影"


def test_side_records() -> None:
    report = load_player_report()
    rows = {row["name"]: row for row in report["summary"]["side_rows"]}
    assert rows["蓝方"]["games"] == 11
    assert rows["蓝方"]["record"] == "7胜4负"
    assert rows["蓝方"]["share"] == "55.0%"
    assert rows["蓝方"]["win_rate"] == "63.6%"
    assert rows["红方"]["games"] == 9
    assert rows["红方"]["record"] == "5胜4负"
    assert rows["红方"]["share"] == "45.0%"
    assert rows["红方"]["win_rate"] == "55.6%"


def test_latest_match_decoding() -> None:
    report = load_player_report()
    match = report["matches"][0]
    assert match["win"] is True
    assert match["side"] == "红方"
    assert match["champion"]["name"] == "流光镜影"
    assert match["kills"] == 15
    assert match["deaths"] == 5
    assert match["assists"] == 8
    assert match["avg_rating"] == 2490
    assert match["ally_avg"] == 2274
    assert match["enemy_avg"] == 2707
    assert match["performance_score"] == 61
    assert match["grade"]["letter"] == "B"
    assert len(match["teammates"]) == 4


def test_player_header() -> None:
    report = load_player_report()
    player = report["player"]
    assert player["display_id"] == "DemoPlayer#00001"
    assert player["platform"] == "艾欧尼亚"
    assert player["rating_text"] == "2116"
    assert player["margin_text"] == "±176"
    assert player["sample"] == 20
    assert player["performance_text"] == "61/100"
    assert player["grade"]["letter"] == "B"
    assert player["tags"] == ["表现平稳"]


def test_web_rating_pow_vector() -> None:
    assert solve_web_rating_challenge("DemoPlayer", "00001", 29963960) == 758


def test_decode_body_encodings() -> None:
    import gzip

    import zstandard

    payload = '{"1":{"name":"test"}}'.encode()
    assert AramKitClient._decode_body(payload, None) == payload
    assert AramKitClient._decode_body(gzip.compress(payload), "gzip") == payload
    compressed = zstandard.ZstdCompressor().compress(payload)
    assert AramKitClient._decode_body(compressed, "zstd") == payload
