import os

import pytest

from models.app_config import RootConfig
from services import json_config_persister
from services.json_config_persister import JsonConfigPersister


def test_saves_the_config(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("old", encoding="utf-8")

    JsonConfigPersister(str(path), RootConfig()).save()

    assert RootConfig.model_validate_json(path.read_text(encoding="utf-8")) == RootConfig()
    assert os.listdir(tmp_path) == ["settings.json"]


def test_an_interrupted_write_keeps_the_previous_settings(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    path.write_text("previous settings", encoding="utf-8")

    def power_cut(_):
        raise OSError("interrupted")

    monkeypatch.setattr(json_config_persister.os, "fsync", power_cut)
    with pytest.raises(OSError, match="interrupted"):
        JsonConfigPersister(str(path), RootConfig()).save()

    assert path.read_text(encoding="utf-8") == "previous settings"
    assert os.listdir(tmp_path) == ["settings.json"]


def test_retries_when_another_program_blocks_the_file_for_a_moment(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    path.write_text("old", encoding="utf-8")
    replace = os.replace
    attempts = []

    def blocked_once(source, target):
        attempts.append(target)
        if len(attempts) == 1:
            raise PermissionError("file in use")
        replace(source, target)

    monkeypatch.setattr(json_config_persister.os, "replace", blocked_once)
    JsonConfigPersister(str(path), RootConfig()).save()

    assert len(attempts) == 2
    assert path.read_text(encoding="utf-8") != "old"
