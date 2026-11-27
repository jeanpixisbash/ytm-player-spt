"""Full-screen modal "Compa" mini-game.

The screen is a thin shell around :mod:`ytm_player.ui.game_model`: it owns the
timer, the key bindings and a single ``Static`` that shows the rendered scene.
Playback is never touched, so the music keeps playing while the game is open.
"""

from __future__ import annotations

from textual import events
from textual.app import ComposeResult
from textual.binding import Binding
from textual.geometry import Size
from textual.screen import ModalScreen
from textual.timer import Timer
from textual.widgets import Static

from ytm_player.ui.game_model import GameModel, render_scene

DEFAULT_BPM = 120
MIN_RENDER_WIDTH = 8
TICK_MS = 100


class GameScreen(ModalScreen[None]):
    """Dedicated screen where the hero jumps notes on a fixed pulse.

    It takes its own keys (a modal screen's bindings win over the app's global
    keymap), so the global ``Space`` = play/pause shortcut is left alone:
    here ``Space`` jumps, ``+`` / ``-`` set the tempo and ``q`` / ``Esc`` leave.
    """

    BINDINGS = [
        Binding("space", "jump", "Jump"),
        Binding("up", "jump", "Jump", show=False),
        Binding("k", "jump", "Jump", show=False),
        Binding("plus", "tempo_up", "Tempo +"),
        Binding("equals_sign", "tempo_up", "Tempo +", show=False),
        Binding("minus", "tempo_down", "Tempo -"),
        Binding("q", "dismiss_game", "Quit"),
        Binding("escape", "dismiss_game", "Close"),
    ]

    DEFAULT_CSS = """
    GameScreen {
        align: left top;
        background: $surface;
    }
    GameScreen #game-view {
        width: 1fr;
        height: 1fr;
        padding: 0;
        color: $primary;
        text-style: bold;
    }
    """

    def __init__(self) -> None:
        super().__init__()
        self.model: GameModel | None = None
        self._timer: Timer | None = None

    def compose(self) -> ComposeResult:
        yield Static(id="game-view")

    def on_mount(self) -> None:
        size = self._content_size()
        self.model = GameModel(width=max(MIN_RENDER_WIDTH, size.width), bpm=DEFAULT_BPM)
        self._timer = self.set_interval(TICK_MS / 1000, self._on_tick)
        self._redraw()

    def on_unmount(self) -> None:
        # CPU gating: no timer survives the screen being closed.
        if self._timer is not None:
            self._timer.stop()
            self._timer = None

    def on_resize(self, event: events.Resize) -> None:
        if self.model is None:
            return
        self.model.width = max(MIN_RENDER_WIDTH, event.size.width)
        self._redraw()

    def action_dismiss_game(self) -> None:
        self.dismiss(None)

    def action_jump(self) -> None:
        if self.model is None:
            return
        self.model.jump()
        self._redraw()

    def action_tempo_up(self) -> None:
        if self.model is None:
            return
        self.model.set_bpm(self.model.bpm + 10)
        self._redraw()

    def action_tempo_down(self) -> None:
        if self.model is None:
            return
        self.model.set_bpm(self.model.bpm - 10)
        self._redraw()

    # -- internals -----------------------------------------------------------

    def _on_tick(self) -> None:
        if self.model is None:
            return
        self.model.tick(TICK_MS)
        self._redraw()

    def _content_size(self) -> Size:
        size = self.size
        if size.width <= 0 or size.height <= 0:
            size = self.app.size
        return size

    def _redraw(self) -> None:
        if self.model is None:
            return
        size = self._content_size()
        lines = render_scene(self.model, width=size.width, height=size.height)
        self.query_one("#game-view", Static).update("\n".join(lines))
