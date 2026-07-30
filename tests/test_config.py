from pathlib import Path

import wechat_archiver.config as config_module
from wechat_archiver.config import default_output_root


def test_environment_can_override_default_output(monkeypatch, tmp_path: Path):
    target = tmp_path / "archives"
    monkeypatch.setenv("WXMD_OUTPUT_DIR", str(target))
    assert default_output_root() == target


def test_default_output_is_inside_downloads(monkeypatch, tmp_path: Path):
    monkeypatch.delenv("WXMD_OUTPUT_DIR", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(config_module.sys, "platform", "darwin")
    result = default_output_root()
    assert result.name == "wxmd"
    assert result.parent.name == "Downloads"
