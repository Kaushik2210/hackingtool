"""Installs must land in the tools directory, wherever hackingtool was launched from."""
import sys

import hackingtool.config as config
import hackingtool.core as core


def test_clone_runs_and_is_found_in_tools_dir(monkeypatch, tmp_path):
    tools, launch = tmp_path / "tools", tmp_path / "launch"
    tools.mkdir()
    launch.mkdir()
    monkeypatch.setattr(config, "get_tools_dir", lambda: tools)
    monkeypatch.chdir(launch)

    assert core._run_shell(f'"{sys.executable}" -c "import os; os.mkdir(\'Demo\')"') == 0
    assert (tools / "Demo").is_dir()
    assert not (launch / "Demo").exists()

    t = core.HackingTool()
    t.SYSTEM_PKGS = {}
    t.INSTALL_COMMANDS = ["git clone https://example.com/x/Demo.git"]
    t.RUN_COMMANDS = ["cd Demo && ./demo"]
    assert t.is_installed
    assert t._already_present()
    assert t._get_tool_dir() == str(tools / "Demo")
