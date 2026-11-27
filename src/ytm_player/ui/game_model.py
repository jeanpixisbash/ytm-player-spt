"""Pure game logic for the "Compa" mini-game.

This module is deliberately free of Textual imports: it holds the state, the
physics and a renderer that turns a :class:`GameModel` into a list of plain
text lines. The modal screen (``ui/game.py``) owns the timer and the keys and
simply calls :func:`render_scene`. Keeping it pure means the whole game can be
tested headless without mounting any UI.

Fixed-pulse model: notes spawn at a constant tempo (BPM), not from audio
analysis (the app has no BPM source). See the design doc under
``docs/superpowers/specs/``.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

# --- tuning constants -------------------------------------------------------

MIN_BPM = 40
MAX_BPM = 240

#: Column the hero stands on (its left edge).
HERO_COL = 4

#: How long a note takes to travel one column.
MOVE_MS = 90

#: Total airtime of a jump, and its apex height in rows.
JUMP_MS = 380
JUMP_HEIGHT = 3

#: How long the hero stays in the "stumbling" pose after a hit.
STUMBLE_MS = 200

#: Glyphs a note can be drawn with (chosen via the injected RNG).
NOTE_GLYPHS: tuple[str, ...] = ("♪", "♫", "♩")

#: Hero poses, each a small block of text (3 rows tall, 3 cols wide).
HERO_FRAMES: dict[str, list[str]] = {
    "stand": [" O ", "/|\\", "/ \\"],
    "jump": ["\\O/", " | ", "/ \\"],
    "stumble": [" O ", "/|\\", "> <"],
}


@dataclass
class Note:
    """A single note flowing right-to-left along the lane."""

    col: int
    glyph: str


class GameModel:
    """State + physics for the mini-game. Pure; no Textual, no I/O."""

    def __init__(
        self,
        *,
        width: int,
        bpm: int = 120,
        rng: random.Random | None = None,
    ) -> None:
        self.width = max(1, int(width))
        self.bpm = MIN_BPM
        self.set_bpm(bpm)
        self.notes: list[Note] = []
        self.jumped = 0
        self.combo = 0
        self.stumbling = False
        self.airborne = False
        self.hero_row = 0
        self.steps = 0

        self._rng = rng if rng is not None else random.Random()
        self._pulse_acc = 0.0
        self._move_acc = 0
        self._jump_ms = 0
        self._stumble_ms = 0

    # -- input ---------------------------------------------------------------

    def jump(self) -> None:
        """Start a jump, but only from the ground (key spam is a no-op)."""
        if self.airborne:
            return
        self.airborne = True
        self._jump_ms = 0

    def set_bpm(self, bpm: int) -> None:
        """Set the tempo, clamped to a sane range."""
        self.bpm = max(MIN_BPM, min(MAX_BPM, int(bpm)))

    # -- simulation ----------------------------------------------------------

    def tick(self, dt_ms: int) -> None:
        """Advance the world by ``dt_ms`` milliseconds."""
        dt_ms = max(0, int(dt_ms))

        self._advance_jump(dt_ms)
        self._spawn(dt_ms)
        self._move(dt_ms)
        self._resolve_collisions()
        self._decay_stumble(dt_ms)

    def _advance_jump(self, dt_ms: int) -> None:
        if not self.airborne:
            self.hero_row = 0
            return
        self._jump_ms += dt_ms
        if self._jump_ms >= JUMP_MS:
            self.airborne = False
            self._jump_ms = 0
            self.hero_row = 0
            return
        frac = self._jump_ms / JUMP_MS
        self.hero_row = round(JUMP_HEIGHT * 4 * frac * (1 - frac))

    def _spawn(self, dt_ms: int) -> None:
        pulse = 60000.0 / self.bpm
        self._pulse_acc += dt_ms
        while self._pulse_acc >= pulse:
            self._pulse_acc -= pulse
            self.notes.append(Note(col=self.width - 1, glyph=self._rng.choice(NOTE_GLYPHS)))

    def _move(self, dt_ms: int) -> None:
        self._move_acc += dt_ms
        while self._move_acc >= MOVE_MS:
            self._move_acc -= MOVE_MS
            self.steps += 1
            for note in self.notes:
                note.col -= 1
            self._resolve_collisions()

    def _resolve_collisions(self) -> None:
        survivors: list[Note] = []
        for note in self.notes:
            if note.col > HERO_COL:
                survivors.append(note)
                continue
            if self.airborne:
                self.jumped += 1
                self.combo += 1
            else:
                self.stumbling = True
                self._stumble_ms = 0
                self.combo = 0
        self.notes = survivors

    def _decay_stumble(self, dt_ms: int) -> None:
        if not self.stumbling:
            return
        self._stumble_ms += dt_ms
        if self._stumble_ms >= STUMBLE_MS:
            self.stumbling = False
            self._stumble_ms = 0


def _hero_frame(model: GameModel) -> list[str]:
    if model.stumbling:
        return HERO_FRAMES["stumble"]
    if model.airborne:
        return HERO_FRAMES["jump"]
    return HERO_FRAMES["stand"]


def render_scene(model: GameModel, *, width: int, height: int) -> list[str]:
    """Render ``model`` into exactly ``height`` lines of ``width`` columns.

    Every write is bounds-checked, so an undersized terminal simply clips
    instead of raising (the game must survive very small windows).
    """
    width = max(0, int(width))
    height = max(0, int(height))
    rows: list[list[str]] = [[" "] * width for _ in range(height)]

    def put(row: int, col: int, ch: str) -> None:
        if ch and 0 <= row < height and 0 <= col < width:
            rows[row][col] = ch

    ground_row = height - 2
    hud_row = height - 1

    # Decorative equalizer band (style C). Cosmetic only; it does not react to
    # the real audio. Drawn near the top, and only when there is room.
    if height >= 6 and width > 0:
        bars = "▁▂▃▄▅▆▇"
        phase = model.steps
        for col in range(0, width, 4):
            put(1, col, bars[(col // 4 + phase) % len(bars)])

    # Hero, lifted by the jump arc.
    frame = _hero_frame(model)
    feet_row = ground_row - 1 - model.hero_row
    top = feet_row - len(frame) + 1
    for i, line in enumerate(frame):
        for j, ch in enumerate(line):
            put(top + i, HERO_COL + j, ch)

    # Notes on the lane just above the ground.
    for note in model.notes:
        put(ground_row - 1, note.col, note.glyph)

    # Ground.
    if 0 <= ground_row < height:
        for col in range(width):
            rows[ground_row][col] = "═"

    # HUD: state plus a controls hint (the keys are re-purposed here, so the
    # scene itself has to say what they do).
    hud = (
        f"tempo {model.bpm} · saltadas {model.jumped} · combo ×{model.combo}"
        "  ·  space salta · +/- tempo · q salir"
    )
    for col, ch in enumerate(hud):
        put(hud_row, col, ch)

    return ["".join(row) for row in rows]
