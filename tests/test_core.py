"""Engine-honesty checks for core.py (M4): exit-code capture, reuse-first skip,
honest success/failure, and EOF-safe prompting."""
import pytest

import hackingtool.core as core


def _tool(cmds):
    t = core.HackingTool(installable=True, runnable=False)
    t.TITLE = "T"
    t.INSTALL_COMMANDS = cmds
    t.SYSTEM_PKGS = {}
    return t


def test_install_stops_on_failure_and_is_honest(monkeypatch):
    run = []
    codes = {"a": 0, "b": 1, "c": 0}
    monkeypatch.setattr(core, "_run_shell", lambda c: run.append(c) or codes[c])
    t = _tool(["a", "b", "c"])
    after = []
    monkeypatch.setattr(t, "after_install", lambda: after.append(1))
    t.install()
    assert run == ["a", "b"]      # stopped at the first failing command
    assert after == []            # did NOT claim success on failure


def test_install_success_calls_after(monkeypatch):
    run = []
    monkeypatch.setattr(core, "_run_shell", lambda c: run.append(c) or 0)
    t = _tool(["a", "b"])
    after = []
    monkeypatch.setattr(t, "after_install", lambda: after.append(1))
    t.install()
    assert run == ["a", "b"]
    assert after == [1]


def test_reuse_first_skips_install(monkeypatch):
    ran = []
    monkeypatch.setattr(core, "_run_shell", lambda c: ran.append(c) or 0)
    t = _tool(["git clone https://x/y.git"])
    monkeypatch.setattr(t, "_already_present", lambda: True)
    t.install()
    assert ran == []             # already present → nothing executed


def test_already_present_uses_which_not_interpreter(monkeypatch):
    # A python3-launched tool must NOT read as present just because python3 is on PATH.
    t = _tool(["git clone https://x/notcloned.git"])
    t.RUN_COMMANDS = ["python3 main.py"]
    monkeypatch.setattr(core.shutil, "which", lambda b: "/usr/bin/python3")
    assert t._already_present() is False
    # But an explicit system binary is trusted.
    t.SYSTEM_PKGS = {"which": "nmap"}
    assert t._already_present() is True


class _FakeResp:
    def __init__(self, data):
        self._d = data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self._d


def _url_tool(sha, cmds=None):
    t = core.HackingTool(installable=True, runnable=False)
    t.TITLE = "U"
    t.INSTALL_URL = "https://x/bin"
    t.INSTALL_SHA256 = sha
    t.INSTALL_COMMANDS = cmds if cmds is not None else []
    t.SYSTEM_PKGS = {}
    return t


def test_url_install_refuses_when_unpinned(monkeypatch):
    ran = []
    monkeypatch.setattr(core, "_run_shell", lambda c: ran.append(c) or 0)
    monkeypatch.setattr("urllib.request.urlopen", lambda u: _FakeResp(b"data"))
    _url_tool("").install()
    assert ran == []             # no sha256 → nothing runs


def test_url_install_refuses_on_mismatch(monkeypatch):
    ran = []
    monkeypatch.setattr(core, "_run_shell", lambda c: ran.append(c) or 0)
    monkeypatch.setattr("urllib.request.urlopen", lambda u: _FakeResp(b"data"))
    _url_tool("deadbeef" * 8).install()   # 64-hex but wrong
    assert ran == []             # checksum mismatch → nothing runs


def test_url_install_runs_on_match_with_substitution(monkeypatch):
    import hashlib
    data = b"payload"
    good = hashlib.sha256(data).hexdigest()
    ran = []
    monkeypatch.setattr(core, "_run_shell", lambda c: ran.append(c) or 0)
    monkeypatch.setattr("urllib.request.urlopen", lambda u: _FakeResp(data))
    _url_tool(good, ["chmod +x {file}", "mv {file} /dest"]).install()
    assert len(ran) == 2
    assert all("{file}" not in c for c in ran)          # placeholder substituted
    assert ran[0].startswith("chmod +x /") and ran[1].endswith("/dest")


def test_run_shell_logs_command_and_exit_code(monkeypatch):
    logged = []
    fake = type("L", (), {"info": lambda self, m, *a: logged.append(m % a)})()
    monkeypatch.setattr(core, "_cmd_logger", lambda: fake)
    assert core._run_shell("exit 3") == 3
    assert logged == ["exit=3 :: exit 3"]


def test_cmd_logger_handles_non_ascii_command(monkeypatch, tmp_path, capsys):
    # A non-ASCII home directory (common on non-English Windows installs, e.g.
    # Cyrillic/CJK usernames) ends up inside logged commands like
    # "git -C {dirname} pull". logging.FileHandler's default encoding follows
    # the OS locale (cp1252 on most Western Windows installs), which cannot
    # represent many non-ASCII characters and silently drops the log line
    # while dumping a UnicodeEncodeError traceback to stderr.
    import platformdirs

    monkeypatch.setattr(platformdirs, "user_log_dir", lambda name: str(tmp_path))
    core._cmd_logger.cache_clear()
    try:
        logger = core._cmd_logger()
        logger.info("exit=%s :: %s", 0, "git -C /home/\u4e2d\u6587/repo pull")
        assert "Logging error" not in capsys.readouterr().err
    finally:
        core._cmd_logger.cache_clear()


def test_ask_quits_on_eof(monkeypatch):
    # ask now delegates to prompt.simple, which reads via input(); EOF still
    # cleanly quits (SystemExit) instead of crashing the menu loop.
    def boom(*a, **k):
        raise EOFError()
    monkeypatch.setattr("builtins.input", boom)
    with pytest.raises(SystemExit):
        core.ask("prompt")


@pytest.mark.parametrize("url", [
    "javascript:alert(1)", "file:///etc/passwd", "data:text/html,<script>",
    "ftp://example.com", "  javascript:alert(1)",
])
def test_project_page_refuses_non_http_urls(monkeypatch, url):
    """PROJECT_URL used to come only from the vetted catalog; /find now also
    writes it into ~/.hackingtool/found.yaml from GitHub data, so a hand-edited
    file must not be able to hand webbrowser a javascript:/file:/data: URL."""
    opened = []
    monkeypatch.setattr(core.webbrowser, "open_new_tab", opened.append)
    t = core.HackingTool(installable=False, runnable=False)
    t.TITLE = "T"
    t.PROJECT_URL = url
    t.show_project_page()
    assert opened == [], f"{url!r} must never reach the browser"


def test_project_page_still_opens_normal_links(monkeypatch):
    opened = []
    monkeypatch.setattr(core.webbrowser, "open_new_tab", opened.append)
    t = core.HackingTool(installable=False, runnable=False)
    t.TITLE = "T"
    t.PROJECT_URL = "https://github.com/ffuf/ffuf"
    t.show_project_page()
    assert opened == ["https://github.com/ffuf/ffuf"]


def test_update_handles_pip3(monkeypatch):
    # "pip3 install X" tools used to report that no update method existed.
    run = []
    monkeypatch.setattr(core, "_run_shell", lambda c: run.append(c) or 0)
    monkeypatch.setattr(core.HackingTool, "is_installed", property(lambda self: True))
    _tool(["sudo pip3 install dnstwist"]).update()
    assert run == ["sudo pip3 install --upgrade dnstwist"]


def test_interpreter_on_path_does_not_mean_installed(monkeypatch):
    # "python3 tool.py" tools showed as installed just because python3 exists.
    monkeypatch.setattr(core.shutil, "which", lambda b: "/usr/bin/" + b)
    t = _tool(["git clone https://example.com/x/NotCloned.git"])
    t.RUN_COMMANDS = ["cd NotCloned && sudo python3 tool.py"]
    assert not t.is_installed
    t.RUN_COMMANDS = ["nmap -h"]
    assert t.is_installed


def test_sherlock_runs_the_installed_package(monkeypatch, tmp_path):
    # Upstream sherlock dropped the top-level sherlock.py script and
    # requirements.txt; it's installed as the sherlock_project package.
    from hackingtool import config
    from hackingtool.tools.others import socialmedia_finder
    from hackingtool.tools.others.socialmedia_finder import Sherlock

    calls = []
    monkeypatch.setattr(socialmedia_finder.subprocess, "run", lambda *a, **k: calls.append((a, k)))
    monkeypatch.setattr(config, "get_tools_dir", lambda: tmp_path)
    monkeypatch.setattr("rich.prompt.Prompt.ask", lambda *a, **k: "octocat")

    Sherlock().run()

    assert calls, "Sherlock.run() did not invoke subprocess.run"
    args, kwargs = calls[0]
    assert args[0] == ["python3", "-m", "sherlock_project", "octocat"]
    assert kwargs["cwd"] == str(tmp_path / "sherlock")


def test_sherlock_install_does_not_reference_missing_requirements_file():
    from hackingtool.tools.others.socialmedia_finder import Sherlock

    assert not any("requirements.txt" in c for c in Sherlock.INSTALL_COMMANDS)


def test_show_info_survives_markup_in_description():
    # A /find-discovered tool's description comes straight from GitHub's API
    # (repo.description) — attacker/third-party-influenced free text. A
    # one-liner like "Detects exposed [/.git] folders" is plain, ordinary
    # English, but "[/.git]" parses as a Rich markup closing tag with no
    # matching open tag, raising MarkupError when show_info() interpolates it
    # unescaped into a markup string.
    t = core.HackingTool(installable=False, runnable=False)
    t.TITLE = "scanner (discovered)"
    t.DESCRIPTION = "Detects exposed [/.git] folders on target hosts"

    t.show_info()  # must not raise MarkupError
