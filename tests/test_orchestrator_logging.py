from __future__ import annotations

import logging

from agents.orchestrator.__main__ import LevelColorFormatter


def make_record(level: int) -> logging.LogRecord:
    return logging.LogRecord(
        name="agents.orchestrator.test",
        level=level,
        pathname=__file__,
        lineno=1,
        msg="test message",
        args=(),
        exc_info=None,
    )


def test_level_color_formatter_colors_enabled_level_name() -> None:
    formatter = LevelColorFormatter("%(levelname)s %(message)s", use_color=True)

    formatted = formatter.format(make_record(logging.WARNING))

    assert "\033[33mWARNING\033[0m test message" == formatted


def test_level_color_formatter_colors_disabled_plain_output() -> None:
    formatter = LevelColorFormatter("%(levelname)s %(message)s", use_color=False)

    formatted = formatter.format(make_record(logging.ERROR))

    assert formatted == "ERROR test message"
