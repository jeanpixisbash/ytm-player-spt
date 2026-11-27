from __future__ import annotations

from textual.widgets import Static

from ytm_player.app._app import YTMPlayerApp
from ytm_player.ui.game import GameScreen
from ytm_player.ui.game_model import MAX_BPM, MIN_BPM, GameModel


class _FrameApp(YTMPlayerApp):
    async def on_mount(self) -> None:  # no auth / IPC / services
        pass


async def test_screen_mounts_and_renders_a_scene() -> None:
    async with _FrameApp().run_test(size=(80, 24)) as pilot:
        pilot.app.push_screen(GameScreen())
        await pilot.pause()
        view = pilot.app.screen.query_one("#game-view", Static)
        text = str(view.content)
        assert "O" in text and "notas" in text


async def test_q_closes_the_game() -> None:
    async with _FrameApp().run_test(size=(80, 24)) as pilot:
        pilot.app.push_screen(GameScreen())
        await pilot.pause()
        await pilot.press("q")
        await pilot.pause()
        assert not isinstance(pilot.app.screen, GameScreen)


async def test_escape_closes_the_game() -> None:
    async with _FrameApp().run_test(size=(80, 24)) as pilot:
        pilot.app.push_screen(GameScreen())
        await pilot.pause()
        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(pilot.app.screen, GameScreen)


async def test_game_screen_uses_the_game_model() -> None:
    async with _FrameApp().run_test(size=(80, 24)) as pilot:
        pilot.app.push_screen(GameScreen())
        await pilot.pause()
        assert isinstance(pilot.app.screen.model, GameModel)  # type: ignore[attr-defined]


async def test_interval_runs_on_mount_and_stops_on_unmount() -> None:
    async with _FrameApp().run_test(size=(80, 24)) as pilot:
        pilot.app.push_screen(GameScreen())
        await pilot.pause()
        screen = pilot.app.screen
        assert screen._timer is not None  # type: ignore[attr-defined]
        await pilot.press("q")
        await pilot.pause()
        assert screen._timer is None  # type: ignore[attr-defined]


async def test_space_jumps() -> None:
    async with _FrameApp().run_test(size=(80, 24)) as pilot:
        pilot.app.push_screen(GameScreen())
        await pilot.pause()
        await pilot.press("space")
        await pilot.pause()
        assert pilot.app.screen.model.airborne is True  # type: ignore[attr-defined]


async def test_arrows_move_the_hero() -> None:
    async with _FrameApp().run_test(size=(80, 24)) as pilot:
        pilot.app.push_screen(GameScreen())
        await pilot.pause()
        model = pilot.app.screen.model  # type: ignore[attr-defined]
        start = model.hero_col
        await pilot.press("right")
        await pilot.pause()
        assert model.hero_col > start
        back = model.hero_col
        await pilot.press("left")
        await pilot.pause()
        assert model.hero_col < back


async def test_plus_and_minus_change_speed() -> None:
    async with _FrameApp().run_test(size=(80, 24)) as pilot:
        pilot.app.push_screen(GameScreen())
        await pilot.pause()
        model = pilot.app.screen.model  # type: ignore[attr-defined]
        start = model.bpm
        await pilot.press("+")
        await pilot.pause()
        assert model.bpm == start + 10
        await pilot.press("-")
        await pilot.pause()
        assert model.bpm == start


async def test_speed_clamps_when_spammed() -> None:
    async with _FrameApp().run_test(size=(80, 24)) as pilot:
        pilot.app.push_screen(GameScreen())
        await pilot.pause()
        for _ in range(40):
            await pilot.press("-")
        await pilot.pause()
        assert pilot.app.screen.model.bpm == MIN_BPM  # type: ignore[attr-defined]
        for _ in range(60):
            await pilot.press("+")
        await pilot.pause()
        assert pilot.app.screen.model.bpm == MAX_BPM  # type: ignore[attr-defined]


async def test_leave_mid_jump_is_clean() -> None:
    async with _FrameApp().run_test(size=(80, 24)) as pilot:
        pilot.app.push_screen(GameScreen())
        await pilot.pause()
        await pilot.press("space")  # airborne
        await pilot.press("escape")  # leave mid-jump
        await pilot.pause()
        assert not isinstance(pilot.app.screen, GameScreen)


async def test_header_button_opens_the_game() -> None:
    async with _FrameApp().run_test(size=(120, 40)) as pilot:
        await pilot.click("#toggle-game")
        await pilot.pause()
        assert isinstance(pilot.app.screen, GameScreen)
