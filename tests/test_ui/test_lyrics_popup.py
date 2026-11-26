"""Tests for the centred LyricsPopup. Mounts the real YTMPlayerApp (no-op
on_mount) so the popup is exercised in the widget tree the user sees."""

from __future__ import annotations

import pytest

from ytm_player.app._app import YTMPlayerApp
from ytm_player.ui.lyrics_view import LyricsView
from ytm_player.ui.popups.base import BasePopup
from ytm_player.ui.popups.lyrics_popup import LyricsPopup


class _FrameApp(YTMPlayerApp):
    async def on_mount(self) -> None:  # no auth / IPC / services
        pass


@pytest.fixture
async def pilot():
    async with _FrameApp().run_test(size=(120, 40)) as p:
        yield p


async def test_popup_hosts_lyrics_view(pilot):
    pilot.app.push_screen(LyricsPopup())
    await pilot.pause()
    view = pilot.app.screen.query_one("#lyrics-view", LyricsView)
    assert view is not None


async def test_popup_is_a_base_popup_shell(pilot):
    # The centred, bordered shell is inherited from BasePopup.
    pilot.app.push_screen(LyricsPopup())
    await pilot.pause()
    assert isinstance(pilot.app.screen, BasePopup)


async def test_popup_has_hint_footer(pilot):
    pilot.app.push_screen(LyricsPopup())
    await pilot.pause()
    assert pilot.app.screen.query_one("#lp-hint") is not None


async def test_popup_esc_closes(pilot):
    pilot.app.push_screen(LyricsPopup())
    await pilot.pause()
    await pilot.press("escape")
    await pilot.pause()
    assert not isinstance(pilot.app.screen, LyricsPopup)


async def test_popup_q_closes(pilot):
    pilot.app.push_screen(LyricsPopup())
    await pilot.pause()
    await pilot.press("q")
    await pilot.pause()
    assert not isinstance(pilot.app.screen, LyricsPopup)


async def test_popup_transliterate_key_toggles_and_persists(pilot):
    pilot.app.push_screen(LyricsPopup())
    await pilot.pause()
    view = pilot.app.screen.query_one("#lyrics-view", LyricsView)
    before = pilot.app._transliteration_enabled
    await pilot.press("t")
    await pilot.pause()
    # still open, no crash
    assert isinstance(pilot.app.screen, LyricsPopup)
    # 't' flips the preference, which lives on the app (persisted in
    # session.json) and is mirrored on the view.
    assert pilot.app._transliteration_enabled is (not before)
    assert view._transliteration_enabled is (not before)


async def test_popup_scroll_keys_do_not_crash(pilot):
    pilot.app.push_screen(LyricsPopup())
    await pilot.pause()
    for key in ("up", "down", "pageup", "pagedown", "home", "end"):
        await pilot.press(key)
    await pilot.pause()
    assert isinstance(pilot.app.screen, LyricsPopup)


async def test_popup_narrow_terminal_mounts_cleanly():
    async with _FrameApp().run_test(size=(80, 24)) as pilot:
        pilot.app.push_screen(LyricsPopup())
        await pilot.pause()
        assert pilot.app.screen.query_one("#lyrics-view") is not None


async def test_header_lyrics_click_opens_popup(pilot):
    await pilot.click("#toggle-lyrics")
    await pilot.pause()
    assert isinstance(pilot.app.screen, LyricsPopup)
