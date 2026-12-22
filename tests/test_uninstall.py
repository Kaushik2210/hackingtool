"""Uninstall must not report success when the data directory could not be removed."""
import shutil

import hackingtool.tools.tool_manager as tm


def test_failed_removal_is_reported(monkeypatch, tmp_path):
    printed = []

    def denied(path, ignore_errors=False, **kw):
        if not ignore_errors:
            raise PermissionError("denied")

    monkeypatch.setattr(tm, "USER_CONFIG_DIR", tmp_path)
    monkeypatch.setattr(tm.Confirm, "ask", lambda *a, **k: True)
    monkeypatch.setattr(shutil, "rmtree", denied)
    monkeypatch.setattr(tm.console, "print", lambda *a, **k: printed.append(str(a[0])))
    tm.UninstallTool().uninstall()
    assert not any("✔ Removed" in line for line in printed)
    assert any("Could not remove" in line for line in printed)
