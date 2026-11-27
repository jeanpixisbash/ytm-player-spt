from __future__ import annotations

from textual.widgets import Static

from ytm_player.app._app import YTMPlayerApp
from ytm_player.ui.game import GameScreen
from ytm_player.ui.game_model import GameModel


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
