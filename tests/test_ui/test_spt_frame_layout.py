"""Frame layout (spotify-tui style). Mounts the real YTMPlayerApp with a
no-op on_mount so we assert the widget tree the user actually sees."""

from __future__ import annotations

import pytest

from ytm_player.app._app import YTMPlayerApp
from ytm_player.ui.playback_bar import (
    FooterBar,
    PlaybackBar,
    _FooterButton,
    _TrackInfo,
)
from ytm_player.ui.widgets.progress_bar import PlaybackProgress


class _FrameApp(YTMPlayerApp):
    async def on_mount(self) -> None:  # no auth / IPC / services
        pass


@pytest.fixture
async def frame():
    async with _FrameApp().run_test(size=(120, 40)) as pilot:
        yield pilot.app


async def test_playbar_has_three_zones(frame):
    bar = frame.query_one("#playback-bar", PlaybackBar)
    assert bar.query_one("#pb-now-playing") is not None
    assert bar.query_one("#pb-progress-zone") is not None
    assert bar.query_one("#pb-controls") is not None


async def test_transport_lives_in_playbar_controls(frame):
    ctrls = frame.query_one("#pb-controls")
    actions = {b._action for b in ctrls.query(_FooterButton)}
    assert {"prev", "play_pause", "next"} <= actions


async def test_footer_no_longer_holds_transport(frame):
    footer = frame.query_one("#app-footer", FooterBar)
    actions = {b._action for b in footer.query(_FooterButton)}
    assert not ({"prev", "play_pause", "next"} & actions)


async def test_progress_widget_still_resolves_by_id(frame):
    # Review Focus 4: update_position must keep finding #pb-progress.
    bar = frame.query_one("#playback-bar", PlaybackBar)
    bar.update_position(12.0, 300.0)
    assert bar.query_one("#pb-progress", PlaybackProgress) is not None


async def test_no_track_renders_without_error(frame):
    # Review Focus 3
    bar = frame.query_one("#playback-bar", PlaybackBar)
    bar.update_track(None)
    info = bar.query_one("#pb-track-info", _TrackInfo)
    assert "No track playing" in info.render().plain


async def test_footer_lives_inside_playlist_sidebar(frame):
    sidebar = frame.query_one("#playlist-sidebar")
    assert sidebar.query_one("#app-footer", FooterBar) is not None


async def test_footer_left_the_bottom_stack(frame):
    bottom = frame.query_one("#bottom-stack")
    assert not bottom.query("#app-footer")


async def test_active_page_highlight_survives_the_move(frame):
    # Review Focus 5
    footer = frame.query_one("#app-footer", FooterBar)
    footer.set_active_page("search")
    assert frame.query_one("#footer-search", _FooterButton).is_active


async def test_hiding_sidebar_keeps_app_alive(frame):
    # Review Focus 1
    frame._apply_playlist_sidebar(False)
    assert frame.query_one("#playlist-sidebar").has_class("hidden")
    assert frame.query_one("#app-footer", FooterBar) is not None  # aún resoluble
    frame._apply_playlist_sidebar(True)


async def test_narrow_terminal_mounts_cleanly():
    # Review Focus 2: at 80x24 nothing overflows the bar and the art is dropped.
    async with _FrameApp().run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        app = pilot.app
        bar = app.query_one("#playback-bar")
        controls = app.query_one("#pb-controls")
        assert app.query_one("#pb-progress-zone") is not None
        # The transport cluster must sit inside the bar, not be clipped off the edge.
        assert controls.region.right <= bar.region.right
        assert not app.query_one("#pb-art").display


async def test_header_has_title(frame):
    assert frame.query_one("#app-header").query_one("#header-title") is not None


async def test_album_art_fits_within_the_bar(frame):
    # Fix for review issue #1: AlbumArt's min-width/min-height used to win,
    # leaving a cropped 8x3 art in a 2-row content box.
    art = frame.query_one("#pb-art")
    assert art.region.width <= 6
    assert art.region.height <= 2


async def test_album_art_hidden_on_narrow_terminal():
    # Review Focus 2: on a narrow bar the art is dropped so the title fits.
    async with _FrameApp().run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        assert not pilot.app.query_one("#pb-art").display
