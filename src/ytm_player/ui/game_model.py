"""Pure game logic for the "Compa" platformer mini-game.

This module is deliberately free of Textual imports: it holds the state, the
physics and a renderer that turns a :class:`GameModel` into a list of plain
text lines. The modal screen (``ui/game.py``) owns the timer and the keys and
simply calls :func:`render_scene`. Keeping it pure means the whole game can be
tested headless without mounting any UI.

Model: a single-screen platformer. Notes are platforms that scroll in from the
right on a fixed pulse (the app has no BPM/audio-analysis source: a fixed pulse
is honest and cheap); the hero is carried left by the platform it stands on and
must jump to the next one before the void eats it. A fall restarts the run in
place. Physics advance in fixed ``PHYS_MS`` sub-steps so behaviour does not
depend on the caller's tick rate.

NOTE: the on-screen strings are Spanish on purpose — the owner pinned them for
this personal fork (``★ Juega``, the HUD hint); every other string in ``src/``
is English.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

# --- tuning constants -------------------------------------------------------

MIN_BPM = 60
MAX_BPM = 200

#: Width, in columns, of a note platform.
NOTE_WIDTH = 3

#: Glyphs a note platform can be drawn with (chosen via the injected RNG).
NOTE_GLYPHS: tuple[str, ...] = ("♪", "♫", "♩", "♬")

#: Hero poses, each a small block of text (3 rows tall, 3 cols wide).
HERO_FRAMES: dict[str, list[str]] = {
    "stand": [" O ", "/|\\", "/ \\"],
    "jump": ["\\O/", " | ", "/ \\"],
    "fall": [" O ", "/|\\", "\\ /"],
}

#: Physics run in fixed sub-steps of this many ms, so behaviour is independent
#: of how often ``tick`` is called.
PHYS_MS = 10

#: How long the world takes to scroll one column at 120 BPM (scales with bpm).
BASE_MS_PER_COL = 150

#: Target gap between spawned notes, in columns, plus its random spread.
GAP_CELLS = 6
GAP_JITTER = 3
MIN_GAP_CELLS = 4

#: Gravity (rows per sub-step squared) and jump impulse (rows per sub-step).
#: Tuned so a full jump lasts ~400 ms and peaks ~2.5 rows up.
GRAVITY = 0.0125
JUMP_V = -0.25

#: Opening grace before the first note spawns (ms), and the frozen pause on a
#: fall before the run restarts (ms).
GRACE_MS = 600
RESTART_MS = 800


def _start_row(rows: int) -> int:
    return max(2, min(rows - 1, rows // 2))


@dataclass
class Note:
    """A note platform; ``row`` is the row of its top surface."""

    col: int
    row: int
    glyph: str


class GameModel:
    """State + physics for the mini-game. Pure; no Textual, no I/O."""

    def __init__(
        self,
        *,
        width: int,
        rows: int,
        bpm: int = 120,
        rng: random.Random | None = None,
    ) -> None:
        self.width = max(NOTE_WIDTH, int(width))
        self.rows = max(1, int(rows))
        self.bpm = MIN_BPM
        self.set_bpm(bpm)

        self._rng = rng if rng is not None else random.Random()

        self.notes: list[Note] = []
        self.hero_col = 0
        self.hero_row = 0.0
        self.hero_vy = 0.0
        self.airborne = False
        self.notas = 0
        self.combo = 0
        self.mejor = 0
        self.restarting = False
        self.steps = 0

        self._last_spawn_row = _start_row(self.rows)
        self._phys_acc = 0
        self._scroll_acc = 0.0
        self._cols_since_spawn = 0
        self._next_gap = GAP_CELLS
        self._grace_ms = GRACE_MS
        self._restart_ms = 0

        self._reset()

    # -- input ---------------------------------------------------------------

    def move_left(self) -> None:
        self.hero_col = max(0, self.hero_col - 1)

    def move_right(self) -> None:
        self.hero_col = min(self.width - NOTE_WIDTH, self.hero_col + 1)

    def jump(self) -> None:
        """Start a jump, but only from the ground (key spam is a no-op)."""
        if self.airborne:
            return
        self.airborne = True
        self.hero_vy = JUMP_V

    def set_bpm(self, bpm: int) -> None:
        self.bpm = max(MIN_BPM, min(MAX_BPM, int(bpm)))

    def ms_per_col(self) -> float:
        """Milliseconds the world takes to scroll one column."""
        return BASE_MS_PER_COL * 120 / self.bpm

    # -- queries -------------------------------------------------------------

    def grounded(self) -> bool:
        """True while the hero rests on a platform (not jumping or falling)."""
        return not self.airborne

    def support_row(self) -> int | None:
        """The surface row of the platform under the hero, else ``None``."""
        want = round(self.hero_row) + 1
        for note in self.notes:
            if note.row == want and self._over(note):
                return note.row
        return None

    # -- simulation ----------------------------------------------------------

    def tick(self, dt_ms: int) -> None:
        """Advance the world by ``dt_ms`` milliseconds."""
        dt_ms = max(0, int(dt_ms))

        if self.restarting:
            self._restart_ms -= dt_ms
            if self._restart_ms <= 0:
                self._reset()
            return

        self._phys_acc += dt_ms
        while self._phys_acc >= PHYS_MS:
            self._phys_acc -= PHYS_MS
            self._physics_step()
            if self.restarting:
                return
            if self._grace_ms > 0:
                self._grace_ms = max(0, self._grace_ms - PHYS_MS)
                continue
            self._scroll_acc += PHYS_MS
            if self._scroll_acc >= self.ms_per_col():
                self._scroll_acc -= self.ms_per_col()
                self._scroll_step()

    # -- internals -----------------------------------------------------------

    def _reset(self) -> None:
        row = _start_row(self.rows)
        col = max(0, self.width // 2 - NOTE_WIDTH // 2)
        self._last_spawn_row = row
        self.notes = [Note(col=col, row=row, glyph="♪")]
        self.hero_col = col
        self.hero_row = float(row - 1)
        self.hero_vy = 0.0
        self.airborne = False
        self.notas = 0
        self.combo = 0
        self.restarting = False
        self.steps = 0
        self._phys_acc = 0
        self._scroll_acc = 0.0
        self._cols_since_spawn = 0
        self._next_gap = self._roll_gap()
        self._grace_ms = GRACE_MS
        self._restart_ms = 0

    def _roll_gap(self) -> int:
        spread = self._rng.randint(-GAP_JITTER, GAP_JITTER)
        return max(MIN_GAP_CELLS, GAP_CELLS + spread)

    def _over(self, note: Note) -> bool:
        """True when the hero (3 wide) is centred over ``note``."""
        return note.col <= self.hero_col + 1 <= note.col + NOTE_WIDTH - 1

    def _physics_step(self) -> None:
        if not self.airborne:
            surface = self.support_row()
            if surface is None:
                self.airborne = True
                self.hero_vy = 0.0
            else:
                self.hero_row = float(surface - 1)
            return

        self.hero_vy += GRAVITY
        old = self.hero_row
        self.hero_row += self.hero_vy

        if self.hero_vy > 0:
            surface = self._surface_crossed(old, self.hero_row)
            if surface is not None:
                self.hero_row = float(surface - 1)
                self.hero_vy = 0.0
                self.airborne = False
                self.notas += 1
                self.combo += 1
                self.mejor = max(self.mejor, self.notas)
                return

        if self.hero_row >= self.rows:
            self._begin_restart()

    def _surface_crossed(self, old: float, new: float) -> int | None:
        """A platform whose surface the hero crossed while descending (one-way)."""
        for note in self.notes:
            feet = note.row - 1
            if old < feet <= new and self._over(note):
                return note.row
        return None

    def _begin_restart(self) -> None:
        self.restarting = True
        self._restart_ms = RESTART_MS
        self.hero_row = min(self.hero_row, float(self.rows))
        self.combo = 0

    def _scroll_step(self) -> None:
        self.steps += 1
        for note in self.notes:
            note.col -= 1
        self.notes = [n for n in self.notes if n.col + NOTE_WIDTH > 0]

        if not self.airborne:
            self.hero_col = max(0, self.hero_col - 1)
            if self.support_row() is None:
                self.airborne = True
                self.hero_vy = 0.0

        self._cols_since_spawn += 1
        if self._cols_since_spawn >= self._next_gap:
            self._cols_since_spawn = 0
            self._next_gap = self._roll_gap()
            self.notes.append(
                Note(
                    col=self.width,
                    row=self._spawn_row(),
                    glyph=self._rng.choice(NOTE_GLYPHS),
                )
            )

    def _spawn_row(self) -> int:
        # Height jitter is relative to the previous platform, not absolute, so
        # consecutive platforms never differ by more than the jump can climb
        # (the hero peaks ~2.5 rows): every gap stays reachable in one hop.
        row = self._last_spawn_row + self._rng.randint(-2, 2)
        row = max(3, min(self.rows - 1, row))
        self._last_spawn_row = row
        return row


def render_scene(model: GameModel, *, width: int, height: int) -> list[str]:
    """Render ``model`` into exactly ``height`` lines of ``width`` columns.

    Layout: an optional equalizer band on the top row, the playfield below it
    (model row ``r`` -> screen row ``1 + r``) with the notes drawn as platforms
    and the hero as its pose, and a HUD line on the last row. Every write is
    bounds-checked, so an undersized terminal clips instead of raising.
    """
    width = max(0, int(width))
    height = max(0, int(height))
    grid = [[" "] * width for _ in range(height)]

    def put(row: int, col: int, ch: str) -> None:
        if 0 <= row < height and 0 <= col < width:
            grid[row][col] = ch

    def put_text(row: int, col: int, text: str) -> None:
        for i, ch in enumerate(text):
            if col + i >= width:
                break
            put(row, col + i, ch)

    # Decorative equalizer band, only when there is room for it.
    if height >= 5:
        bars = "▁▂▃▅▆▇▆▅▃▂"
        phase = model.steps % len(bars)
        for col in range(width):
            put(0, col, bars[(col + phase) % len(bars)])

    # Notes are the platforms.
    for note in model.notes:
        put_text(1 + note.row, note.col, note.glyph * NOTE_WIDTH)

    # Hero on top of the platform it stands on.
    if model.airborne:
        stance = "jump" if model.hero_vy < 0 else "fall"
    else:
        stance = "stand"
    feet = 1 + round(model.hero_row)
    for i, line in enumerate(HERO_FRAMES[stance]):
        put_text(feet - 2 + i, model.hero_col, line)

    # HUD.
    hud = (
        f"notas {model.notas} · combo ×{model.combo} · mejor {model.mejor}"
        " · ←→ mover · ↑/space saltar · q salir"
    )
    put_text(height - 1, 0, hud)

    return ["".join(row) for row in grid]
