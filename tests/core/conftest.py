"""Testler gerçek state/ dosyalarına asla yazmasın."""

import pytest

from core import log, usage


@pytest.fixture(autouse=True)
def isolated_log(tmp_path, monkeypatch):
    monkeypatch.setattr(log, "LOG_PATH", tmp_path / "log.jsonl")
    monkeypatch.setattr(usage, "USAGE_PATH", tmp_path / "usage.json")
