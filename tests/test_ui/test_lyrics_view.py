"""Tests for the self-contained LyricsView widget.

Mounts the widget inside a minimal host app (fake player/ytmusic/settings) so
the engine can be exercised without network or real services.
"""

from __future__ import annotations

from typing import Any

from textual.app import App, ComposeResult

from ytm_player.ui.lyrics_view import LyricsView, _parse_synced_lyrics


class _FakePlayer:
    def __init__(self) -> None:
        self.current_track: dict | None = None
        self.position: float | None = None
        self._listeners: dict[Any, list] = {}

    def on(self, event: Any, callback: Any) -> None:
        self._listeners.setdefault(event, []).append(callback)

    def off(self, event: Any, callback: Any) -> None:
        try:
            self._listeners.get(event, []).remove(callback)
        except ValueError:
            pass


class _FakeYtMusic:
    async def get_lyrics(self, video_id: str) -> None:
        return None


class _LyricsSettings:
    transliteration = False


class _Settings:
    lyrics = _LyricsSettings()


class _HostApp(App):
    def __init__(self) -> None:
        super().__init__()
        self.player = _FakePlayer()
        self.ytmusic = _FakeYtMusic()
        self.settings = _Settings()

    def get_css_variables(self) -> dict[str, str]:
        # The real app registers these in its own get_css_variables; the bare
        # host needs them too or LyricsView's CSS won't parse.
        variables = super().get_css_variables()
        variables["lyrics-played"] = "#999999"
        variables["lyrics-current"] = "#ff4e55"
        variables["lyrics-upcoming"] = "#cccccc"
        return variables

    def compose(self) -> ComposeResult:
        yield LyricsView(id="lyrics-view")


def test_parse_lrc_lines():
    raw = "[00:12.50]hola\n[00:20.00]mundo"
    assert _parse_synced_lyrics(raw) == [(12.5, "hola"), (20.0, "mundo")]


def test_parse_ignores_non_timestamp_lines():
    assert _parse_synced_lyrics("no soy lrc\n[00:01.00]si") == [(1.0, "si")]


async def test_synced_view_highlights_current_line():
    app = _HostApp()
    async with app.run_test() as pilot:
        view = app.query_one(LyricsView)
        view._process_lyrics({"lyrics": "[00:01.00]uno\n[00:02.00]dos\n[00:03.00]tres"})
        await pilot.pause()
        view._on_position_change(2.5)  # between the 2nd and 3rd line
        await pilot.pause()
        assert view.current_line_index == 1
        line = view.query_one("#lv-scroll").children[1]
        assert line.has_class("lyrics-current")


async def test_unsynced_lyrics_render_plain():
    app = _HostApp()
    async with app.run_test() as pilot:
        view = app.query_one(LyricsView)
        view._process_lyrics({"lyrics": "solo texto\nsin tiempos"})
        await pilot.pause()
        assert view._is_synced is False
        assert len(view.query_one("#lv-scroll").children) == 2


async def test_no_lyrics_shows_status():
    app = _HostApp()
    async with app.run_test():
        view = app.query_one(LyricsView)
        view._process_lyrics({"lyrics": None})
        status = view.query_one("#lv-status")
        assert status.display is True
        assert "No lyrics available" in str(status.render())


async def test_no_track_shows_status():
    app = _HostApp()
    async with app.run_test():
        view = app.query_one(LyricsView)
        view.activate()  # player.current_track is None
        status = view.query_one("#lv-status")
        assert "No track playing" in str(status.render())


async def test_deactivate_unregisters_player_events():
    app = _HostApp()
    async with app.run_test():
        view = app.query_one(LyricsView)
        assert view._events_registered is True  # registered in on_mount
        view.deactivate()
        assert view._events_registered is False
