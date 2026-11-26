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
    assert bar.query_one("#pb-track-info", _TrackInfo) is not None
