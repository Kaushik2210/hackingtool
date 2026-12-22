"""Update System must escalate every command in the chain, not only the first."""
import pytest

import hackingtool.os_detect as os_detect
import hackingtool.tools.tool_manager as tm


@pytest.mark.parametrize("mgr,uid,expected", [
    ("apt-get", 1000, "sudo apt-get update -qq && sudo apt-get upgrade -y"),
    ("apt-get", 0, "apt-get update -qq && apt-get upgrade -y"),
    ("brew", 1000, "brew update && brew upgrade"),
])
def test_update_system_privileges(monkeypatch, mgr, uid, expected):
    ran = []
    monkeypatch.setattr(os_detect.CURRENT_OS, "pkg_manager", mgr)
    monkeypatch.setattr(tm.os, "geteuid", lambda: uid, raising=False)
    monkeypatch.setattr(tm.subprocess, "run", lambda cmd, **kw: ran.append(cmd))
    tm.UpdateTool().update_sys()
    assert ran == [expected]
