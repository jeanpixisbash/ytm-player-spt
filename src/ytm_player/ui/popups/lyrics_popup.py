"""Centered modal popup that shows the synced lyrics (ncspot-style).

Wraps a :class:`LyricsView` in the shared :class:`BasePopup` shell (centred,
round border, Escape/backdrop to close) and owns the in-modal keys: scroll,
transliteration, and close.
"""

from __future__ import annotations

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.widgets import Static

from ytm_player.config.keymap import Action
from ytm_player.ui.lyrics_view import LyricsView
from ytm_player.ui.popups.base import BasePopup


class LyricsPopup(BasePopup[None]):
    """Centred lyrics box on a dimmed screen."""

    BINDINGS = [
        Binding("escape", "cancel", "Close", show=False),
        Binding("q", "cancel", "Close", show=False),
        Binding("t", "transliterate", "Transliterate", show=False),
        Binding("up", "scroll_up", "Up", show=False),
        Binding("down", "scroll_down", "Down", show=False),
        Binding("pageup", "page_up", "Page up", show=False),
        Binding("pagedown", "page_down", "Page down", show=False),
        Binding("home", "scroll_top", "Top", show=False),
        Binding("end", "scroll_bottom", "Bottom", show=False),
    ]

    DEFAULT_CSS = """
    LyricsPopup > Vertical {
        width: 70%;
        max-width: 100;
        height: 80%;
        min-height: 12;
    }
    LyricsPopup #lp-hint {
        height: 1;
        color: $text-muted;
        text-align: right;
    }
    """

    def compose(self) -> ComposeResult:
        with Vertical():
            yield LyricsView(id="lyrics-view")
            yield Static("esc close \u00b7 t transliterate", id="lp-hint")

    def on_mount(self) -> None:
        self._view().activate()

    def _view(self) -> LyricsView:
        return self.query_one(LyricsView)

    # ── In-modal keys ─────────────────────────────────────────────────

    def action_transliterate(self) -> None:
        self._view().toggle_transliteration()

    def action_scroll_up(self) -> None:
        self._view().handle_action(Action.MOVE_UP)

    def action_scroll_down(self) -> None:
        self._view().handle_action(Action.MOVE_DOWN)

    def action_page_up(self) -> None:
        self._view().handle_action(Action.PAGE_UP)

    def action_page_down(self) -> None:
        self._view().handle_action(Action.PAGE_DOWN)

    def action_scroll_top(self) -> None:
        self._view().handle_action(Action.GO_TOP)

    def action_scroll_bottom(self) -> None:
        self._view().handle_action(Action.GO_BOTTOM)
