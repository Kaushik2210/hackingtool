import asyncio
import contextlib

from textual.app import App
from textual.widgets import OptionList

from hackingtool.tui.data import ToolRow
from hackingtool.tui.screens.tool import ToolScreen
from hackingtool.tui.widgets.permission import PermissionModal


class _Fake:
    ran = False
    _installed = False

    def run(self):
        self.ran = True

    def install(self):
        self._installed = True

    @property
    def is_installed(self):
        # Real HackingTool.is_installed (core.py) is a @property, not a
        # method — ToolScreen must read it without calling it.
        return self._installed


def _row():
    return ToolRow(index=0, title="Sublist3r", description="Enumerate subdomains",
                   url="", installed=True, obj=_Fake())


class _App(App):
    def __init__(self, row):
        self._row = row
        super().__init__()

    def on_mount(self) -> None:
        self.push_screen(ToolScreen(self._row))


async def _until_screen(pilot, kind):
    for _ in range(40):
        await pilot.pause()
        if isinstance(pilot.app.screen, kind):
            return
    raise AssertionError(f"{kind.__name__} never appeared")


def test_structure_option_ids():
    async def run():
        async with _App(_row()).run_test() as pilot:
            await _until_screen(pilot, ToolScreen)
            ol = pilot.app.screen.query_one("#tool-actions", OptionList)
            ids = [ol.get_option_at_index(i).id for i in range(ol.option_count)]
            assert set(ids) == {"run", "install", "open", "uninstall", "back"}

    asyncio.run(run())


def test_permission_gate_runs_fn():
    # HeadlessDriver.can_suspend is False, so real App.suspend() raises
    # SuspendNotSupported under run_test(); override it with a no-op so fn() still
    # fires. Production code keeps the real suspend() to give tools a TTY.
    # PermissionModal highlights "Yes" (index 0) on mount with nothing pre-pressed,
    # so a single "enter" presses it → "yes" and proceeds past the gate.
    row = _row()

    async def run():
        async with _App(row).run_test() as pilot:
            await _until_screen(pilot, ToolScreen)
            pilot.app.suspend = lambda: contextlib.nullcontext()
            ol = pilot.app.screen.query_one("#tool-actions", OptionList)
            ol.focus()
            ol.highlighted = ol.get_option_index("run")
            await pilot.press("enter")
            await _until_screen(pilot, PermissionModal)
            await pilot.press("enter")
            for _ in range(40):
                await pilot.pause()
                if row.obj.ran:
                    break
            assert row.obj.ran

    asyncio.run(run())


def test_install_action_reflects_real_installed_state(monkeypatch):
    # is_installed is a @property; reading it (not calling it) must correctly
    # flip the detail line's installed state to True after install() runs.
    # working.line()'s glyph crashes print() on a Windows cp1252 console — a
    # separate, already-known pre-existing issue (see test_permission_gate_runs_fn)
    # unrelated to this fix — so it's stubbed out here to isolate the behavior
    # under test.
    from hackingtool.tui.screens import tool as tool_mod
    monkeypatch.setattr(tool_mod.working, "line", lambda suffix="": suffix)
    row = ToolRow(index=0, title="Sublist3r", description="d", url="",
                  installed=False, obj=_Fake())

    async def run():
        async with _App(row).run_test() as pilot:
            await _until_screen(pilot, ToolScreen)
            pilot.app.suspend = lambda: contextlib.nullcontext()
            ol = pilot.app.screen.query_one("#tool-actions", OptionList)
            ol.focus()
            ol.highlighted = ol.get_option_index("install")
            await pilot.press("enter")
            await _until_screen(pilot, PermissionModal)
            await pilot.press("enter")
            for _ in range(40):
                await pilot.pause()
                if row.installed:
                    break
            assert row.installed is True

    asyncio.run(run())


def test_back_pops_screen():
    async def run():
        async with _App(_row()).run_test() as pilot:
            await _until_screen(pilot, ToolScreen)
            ol = pilot.app.screen.query_one("#tool-actions", OptionList)
            ol.focus()
            ol.highlighted = ol.get_option_index("back")
            await pilot.press("enter")
            for _ in range(40):
                await pilot.pause()
                if not isinstance(pilot.app.screen, ToolScreen):
                    break
            assert not isinstance(pilot.app.screen, ToolScreen)

    asyncio.run(run())


def test_detail_survives_markup_in_description():
    # A /find-discovered tool's description comes straight from GitHub's API
    # (repo.description) — attacker/third-party-influenced free text. A
    # one-liner like "Detects exposed [/.git] folders" is plain, ordinary
    # English, but "[/.git]" parses as a Rich markup closing tag with no
    # matching open tag, raising MarkupError when the Static widget renders
    # it (markup defaults to True) and breaking the tool detail screen.
    row = ToolRow(index=0, title="scanner (discovered)",
                  description="Detects exposed [/.git] folders on target hosts",
                  url="https://github.com/foo/bar", installed=False, obj=_Fake())

    async def run():
        async with _App(row).run_test() as pilot:
            await _until_screen(pilot, ToolScreen)   # must not raise MarkupError
            text = pilot.app.screen.query_one("#tool-detail").content
            assert "[/.git]" in str(text)

    asyncio.run(run())


def test_waits_before_redrawing_over_tool_output(monkeypatch):
    # The TUI redrew as soon as the tool returned, hiding everything it printed.
    row = _row()
    waited = []
    monkeypatch.setattr("builtins.input", lambda *a: waited.append(row.obj.ran))

    async def run():
        async with _App(row).run_test() as pilot:
            await _until_screen(pilot, ToolScreen)
            pilot.app.suspend = lambda: contextlib.nullcontext()
            ol = pilot.app.screen.query_one("#tool-actions", OptionList)
            ol.focus()
            ol.highlighted = ol.get_option_index("run")
            await pilot.press("enter")
            await _until_screen(pilot, PermissionModal)
            await pilot.press("enter")
            for _ in range(40):
                await pilot.pause()
                if waited:
                    break
            assert waited == [True]   # paused once, after the tool ran

    asyncio.run(run())
