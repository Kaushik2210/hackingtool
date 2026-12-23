"""A tool run from its git clone has to cd into the clone first."""
import re

from hackingtool import cli

_LOCAL_SCRIPT = re.compile(r"^(?:sudo )?(?:\./|(?:python3?|bash|sh|ruby|perl|php) [\w-]+\.(?:py|sh|rb|pl|php)\b)")


def test_run_commands_enter_the_clone():
    bad = [
        (t.TITLE, c)
        for t, _ in cli._collect_all_tools()
        if not t.ARCHIVED and any("git clone" in i for i in t.INSTALL_COMMANDS or [])
        for c in t.RUN_COMMANDS or []
        if _LOCAL_SCRIPT.match(c)
    ]
    assert not bad, bad
