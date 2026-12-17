from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
import types
from pathlib import Path

PLUGIN_DIR = Path(__file__).resolve().parents[1]
if str(PLUGIN_DIR) not in sys.path:
    sys.path.insert(0, str(PLUGIN_DIR))

package = types.ModuleType("astrbot_plugin_haidou_kit")
package.__path__ = [str(PLUGIN_DIR)]
sys.modules["astrbot_plugin_haidou_kit"] = package
spec = importlib.util.spec_from_file_location(
    "astrbot_plugin_haidou_kit.main", PLUGIN_DIR / "main.py"
)
module = importlib.util.module_from_spec(spec)
sys.modules["astrbot_plugin_haidou_kit.main"] = module
assert spec.loader is not None
spec.loader.exec_module(module)

HaidouKitPlugin = module.HaidouKitPlugin


class FakeEvent:
    def __init__(
        self,
        text: str,
        *,
        wake: bool = False,
        at: bool = False,
        platform: str = "aiocqhttp",
        group: str = "123456",
        sender: str = "10001",
    ) -> None:
        self._text = text
        self.is_wake = wake
        self.is_at_or_wake_command = at
        self._platform = platform
        self._group = group
        self._sender = sender
        self.sent: list = []

    async def send(self, chain: object) -> None:
        self.sent.append(chain)

    def get_message_str(self) -> str:
        return self._text

    def get_platform_id(self) -> str:
        return self._platform

    def get_group_id(self) -> str:
        return self._group

    def get_sender_id(self) -> str:
        return self._sender


def parse(text: str, *, wake: bool = False, at: bool = False) -> dict | None:
    return HaidouKitPlugin._parse_command(FakeEvent(text, wake=wake, at=at))


def test_parse_help_aliases() -> None:
    assert parse("/hexhelp", wake=True)["action"] == "help"
    assert parse("hexhelp")["action"] == "help"
    assert parse("/hex help", wake=True)["action"] == "help"
    assert parse("海克斯帮助")["action"] == "help"
    assert parse("/海斗帮助", wake=True)["action"] == "help"


def test_parse_bind_aliases() -> None:
    assert parse("/海克斯绑定 DemoPlayer#00001", wake=True) == {
        "family": "haix",
        "action": "bind",
        "args": "DemoPlayer#00001",
        "explicit": True,
    }
    assert parse("海克斯绑定 DemoPlayer#00001")["action"] == "bind"
    assert parse("/hex bind DemoPlayer#00001", wake=True)["action"] == "bind"
    assert parse("hexbind DemoPlayer#00001")["action"] == "bind"
    assert parse("海斗绑定 DemoPlayer#00001")["action"] == "bind"


def test_parse_unbind_aliases() -> None:
    assert parse("/海克斯解绑", wake=True)["action"] == "unbind"
    assert parse("hexunbind")["action"] == "unbind"
    assert parse("海斗解绑")["action"] == "unbind"


def test_parse_champion_aliases() -> None:
    assert parse("/海斗英雄 阿狸", wake=True)["action"] == "champion"
    assert parse("海克斯英雄 阿狸")["action"] == "champion"
    assert parse("hexhero 阿狸")["action"] == "champion"
    assert parse("hex champion 阿狸")["action"] == "champion"


def test_parse_augment_aliases() -> None:
    assert parse("/海斗海克斯 泰坦的坚决", wake=True)["action"] == "augment"
    assert parse("海克斯详情 泰坦的坚决")["action"] == "augment"
    assert parse("hexaugment 泰坦的坚决")["action"] == "augment"
    assert parse("hex augment 泰坦的坚决")["action"] == "augment"


def test_parse_rank_and_version() -> None:
    rank = parse("/海斗排行 海克斯 S 2", wake=True)
    assert rank["action"] == "rank"
    assert rank["args"] == "海克斯 S 2"
    english = parse("hex rank augment S 2")
    assert english["action"] == "rank"
    assert english["args"] == "augment S 2"
    assert parse("/海斗版本", wake=True)["action"] == "version"
    assert parse("hexversion")["action"] == "version"


def test_parse_player_query() -> None:
    chinese = parse("/海斗 DemoPlayer#00001 10", wake=True)
    assert chinese == {
        "family": "haidou",
        "action": "",
        "args": "DemoPlayer#00001 10",
        "explicit": True,
    }
    haix = parse("海克斯 DemoPlayer#00001")
    assert haix["family"] == "haix"
    assert haix["args"] == "DemoPlayer#00001"
    english = parse("hex DemoPlayer#00001")
    assert english["family"] == "hex"
    assert english["args"] == "DemoPlayer#00001"
    assert parse("hd")["family"] == "haidou"


def test_parse_bare_prefix_arguments() -> None:
    haix = parse("海克斯 泰坦的坚决")
    assert haix["family"] == "haix"
    assert haix["args"] == "泰坦的坚决"
    haidou = parse("海斗 阿狸")
    assert haidou["family"] == "haidou"
    assert haidou["args"] == "阿狸"


def test_non_commands_are_ignored() -> None:
    assert parse("hexagon") is None
    assert parse("海克斯科技枪刃") is None
    assert parse("隐藏分 DemoPlayer#00001") is None


def test_binding_key_is_group_scoped() -> None:
    grouped = FakeEvent("x", group="8888", sender="10001")
    private = FakeEvent("x", group="", sender="10001")
    assert HaidouKitPlugin._binding_key(grouped) == "bind:aiocqhttp:8888:10001"
    assert HaidouKitPlugin._binding_key(private) == "bind:aiocqhttp:private:10001"


def test_match_count_normalization() -> None:
    plugin = object.__new__(HaidouKitPlugin)
    plugin.max_matches = 20
    assert plugin._match_count(0) == 5
    assert plugin._match_count(5) == 5
    assert plugin._match_count(7) == 5
    assert plugin._match_count(8) == 10
    assert plugin._match_count(14) == 10
    assert plugin._match_count(16) == 20
    assert plugin._match_count(20) == 20
    assert plugin._match_count(99) == 20


def test_is_player_query() -> None:
    assert HaidouKitPlugin._is_player_query("DemoPlayer#00001")
    assert HaidouKitPlugin._is_player_query("DemoPlayer#00001 10")
    assert not HaidouKitPlugin._is_player_query("阿狸")
    assert not HaidouKitPlugin._is_player_query("泰坦的坚决 5")


def test_bind_and_unbind_are_group_scoped() -> None:
    async def run() -> None:
        plugin = object.__new__(HaidouKitPlugin)
        plugin.bind_enabled = True
        store: dict[str, dict] = {}

        async def put(key: str, value: dict) -> None:
            store[key] = value

        async def delete(key: str) -> None:
            store.pop(key, None)

        plugin.put_kv_data = put
        plugin.delete_kv_data = delete
        event = FakeEvent("x", group="8888", sender="10001")

        assert await plugin._bind(event, "DemoPlayer#00001")
        key = "bind:aiocqhttp:8888:10001"
        assert store[key] == {
            "gameName": "DemoPlayer",
            "tagLine": "00001",
        }
        assert event.sent[0].chain[0].text == "绑定成功：DemoPlayer#00001"

        assert await plugin._unbind(event)
        assert key not in store

    asyncio.run(run())


def test_bound_latest_match_uses_fixture() -> None:
    fixture = json.loads(
        (
            PLUGIN_DIR / "tests" / "fixtures" / "rating_demo.json"
        ).read_text(encoding="utf-8")
    )["data"]

    class FakeClient:
        async def get_rating(self, game_name: str, tag_line: str) -> dict:
            return fixture

    async def run() -> None:
        plugin = object.__new__(HaidouKitPlugin)
        plugin.client = FakeClient()

        async def get_kv(key: str, default: object) -> dict:
            return {"gameName": "DemoPlayer", "tagLine": "00001"}

        plugin.get_kv_data = get_kv
        latest = await plugin._bound_latest_match(FakeEvent("x"))
        assert not isinstance(latest, str)
        _, self_p = latest
        assert self_p["championId"] == 800
        assert self_p["kills"] == 15

    asyncio.run(run())
