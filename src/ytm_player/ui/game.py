"""Full-screen modal "Compa" mini-game.

The screen is a thin shell around :mod:`ytm_player.ui.game_model`: it owns the
timer, the key bindings and a single ``Static`` that shows the rendered scene.
Playback is never touched, so the music keeps playing while the game is open.

The on-screen strings are Spanish on purpose (the owner pinned them for this
personal fork); every other string in ``src/`` is English.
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
TICK_MS = 60


class GameScreen(ModalScreen[None]):
    """Dedicated screen where the hero hops across note-platforms.

    It takes its own keys (a modal screen's bindings win over the app's global
    keymap), so the global ``Space`` = play/pause and ``+`` / ``-`` = volume
    shortcuts are left alone: here the arrows move the hero, ``Space`` jumps
    and ``+`` / ``-`` set the pulse. A fall restarts the run in place.
    """

    BINDINGS = [
        Binding("left", "move_left", "Left"),
        Binding("a", "move_left", "Left", show=False),
        Binding("right", "move_right", "Right"),
        Binding("d", "move_right", "Right", show=False),
        Binding("up", "jump", "Jump"),
        Binding("space", "jump", "Jump", show=False),
        Binding("k", "jump", "Jump", show=False),
        Binding("plus", "speed_up", "Tempo +"),
        Binding("equals_sign", "speed_up", "Tempo +", show=False),
        Binding("minus", "speed_down", "Tempo -"),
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
        self.model = GameModel(
            width=max(MIN_RENDER_WIDTH, size.width),
            rows=max(1, size.height - 2),
            bpm=DEFAULT_BPM,
        )
        # CPU gating: the interval exists only while this screen is mounted.
        self._timer = self.set_interval(TICK_MS / 1000, self._on_tick)
        self._redraw()

    def on_unmount(self) -> None:
        if self._timer is not None:
            self._timer.stop()
            self._timer = None

    def on_resize(self, event: events.Resize) -> None:
        if self.model is None:
            return
        self.model.width = max(MIN_RENDER_WIDTH, event.size.width)
        self.model.rows = max(1, event.size.height - 2)
        self._redraw()

    def action_dismiss_game(self) -> None:
        self.dismiss(None)

    def action_move_left(self) -> None:
        if self.model is None:
            return
        self.model.move_left()
        self._redraw()

    def action_move_right(self) -> None:
        if self.model is None:
            return
        self.model.move_right()
        self._redraw()

    def action_jump(self) -> None:
        if self.model is None:
            return
        self.model.jump()
        self._redraw()

    def action_speed_up(self) -> None:
        if self.model is None:
            return
        self.model.set_bpm(self.model.bpm + 10)
        self._redraw()

    def action_speed_down(self) -> None:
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
