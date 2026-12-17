from __future__ import annotations

import logging
from pathlib import Path

from helpers import PLUGIN_DIR
from render import CardRenderer


def make_renderer(tmp_path: Path, scale: str) -> CardRenderer:
    return CardRenderer(
        None,  # type: ignore[arg-type]
        PLUGIN_DIR,
        tmp_path / scale,
        logging.getLogger("test"),
        device_scale_factor_level=scale,
    )


def test_scale_factor_level_is_normalized(tmp_path: Path) -> None:
    assert make_renderer(tmp_path, "low").device_scale_factor_level == "normal"
    assert make_renderer(tmp_path, "medium").device_scale_factor_level == "normal"
    assert make_renderer(tmp_path, "normal").device_scale_factor_level == "normal"
    assert make_renderer(tmp_path, "high").device_scale_factor_level == "high"
    assert make_renderer(tmp_path, "ultra").device_scale_factor_level == "ultra"
    assert make_renderer(tmp_path, "weird").device_scale_factor_level == "normal"
