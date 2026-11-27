"""Pure game logic for the "Compa" platformer mini-game.

This module is deliberately free of Textual imports: it holds the state, the
physics and a renderer that turns a :class:`GameModel` into a list of plain
text lines. The modal screen (``ui/game.py``) owns the timer and the keys and
simply calls :func:`render_scene`. Keeping it pure means the whole game can be
tested headless without mounting any UI.

Model: a single-screen platformer. Notes are platforms that scroll in from the
right on a fixed pulse (the app has no BPM/audio-analysis source: a fixed pulse
is honest and cheap); the notes slide out from under the hero, so standing still
drops him and he must hop from one to the next before the current one leaves his
column. A fall restarts the run in place. Physics advance in fixed ``PHYS_MS``
sub-steps so behaviour does not depend on the caller's tick rate.

The hero holds his column: he is *not* carried by the scroll (so a run never
drifts sideways into a wall), and a jump has no forward glide — its airtime is
exactly one gap of scrolling, so a hop lands him on the platform that slides in
from the right while he is up. Reachability is the whole game: the gap is bound
to the landing tolerance so some platform is always under him, and the field is
stocked ahead so the very first hop has somewhere to land.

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

#: Spacing between platforms, in columns. This one number carries the game: the
#: jump's airtime is exactly one gap of scrolling, and the gap must stay within
#: ``2 * LAND_TOL + 1`` so that *some* platform is always under the hero's column
#: — a wider gap opens a dead zone where a landing is impossible, i.e. a forced
#: fall. It is also at least ``NOTE_WIDTH + 1`` so platforms never touch.
GAP_CELLS = 5

#: Beyond ``NOTE_WIDTH``: how far above/below the previous platform the next one
#: may sit, in rows. Kept small (relative to the jump's apex) so every step is
#: climbable, and provides the run's visible variety without affecting spacing.
HEIGHT_JITTER = 1

#: Columns each side of a platform that still count as a landing. It must clear
#: half the gap (``(GAP_CELLS + 1) // 2``) so that whichever platform is nearest
#: is always catchable, and be wide enough to absorb the timing shift a stepped
#: platform introduces (a platform a row up is crossed a touch early, one a row
#: down a touch late). Too wide and the hero could land beside a platform; it is
#: safe here because he always lands on the *nearest* platform, which sits within
#: ``GAP_CELLS // 2`` and so overlaps him.
LAND_TOL = 3

#: How high a jump peaks, in rows. Must clear the biggest step between two
#: neighbouring platforms (``2 * HEIGHT_JITTER``) so every gap is reachable in
#: one hop. The jump's *duration* is not set here: it is derived from the gap and
#: the tempo so the world scrolls exactly one gap while the hero is airborne
#: (see ``_air_substeps``).
JUMP_APEX = 3.0

#: Opening grace before the world starts scrolling (ms), and the frozen pause on
#: a fall before the run restarts (ms). The grace gives the player a beat to
#: orient on the start platform before it begins to slide out from under him.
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
        self.hero_vy = self._jump_v

    def set_bpm(self, bpm: int) -> None:
        self.bpm = max(MIN_BPM, min(MAX_BPM, int(bpm)))
        # The jump is derived from the tempo rather than fixed: its duration is
        # exactly one gap of scrolling, with a constant apex, so a hop always
        # lands on the next platform and the hero does not drift across screen.
        n = self._air_substeps()
        self._grav = 8.0 * JUMP_APEX / (n * n)
        self._jump_v = -4.0 * JUMP_APEX / n

    def ms_per_col(self) -> float:
        """Milliseconds the world takes to scroll one column."""
        return BASE_MS_PER_COL * 120 / self.bpm

    def _air_substeps(self) -> int:
        """Physics sub-steps a jump lasts: exactly one gap's worth of scrolling."""
        return max(1, int(round(GAP_CELLS * self.ms_per_col() / PHYS_MS)))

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
        # Start near the left with a stocked runway to the right, so the hero's
        # very first jump has a reachable platform to land on.
        col = max(0, min(self.width // 4, self.width - NOTE_WIDTH))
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
        self._grace_ms = GRACE_MS
        self._restart_ms = 0
        self._stock_platforms()

    def _over(self, note: Note) -> bool:
        """True when the hero is close enough to ``note`` to stand on it.

        The window is symmetric in *both* directions: an asymmetric one would
        nudge the hero a little further one way on every hop and that bias would
        compound into a slow slide across the screen. The tolerance is wider than
        a note's own reach on purpose (to absorb the timing shift a stepped
        platform introduces); it is still safe because a landing only ever
        counts the *nearest* platform, and the nearest one always sits within
        ``GAP_CELLS // 2`` columns — well inside ``NOTE_WIDTH`` — so the two
        genuinely overlap.
        """
        return abs(note.col - self.hero_col) <= LAND_TOL

    def _physics_step(self) -> None:
        if not self.airborne:
            surface = self.support_row()
            if surface is None:
                self.airborne = True
                self.hero_vy = 0.0
            else:
                self.hero_row = float(surface - 1)
            return

        self.hero_vy += self._grav
        old = self.hero_row
        self.hero_row += self.hero_vy

        if self.hero_vy > 0:
            note = self._surface_crossed(old, self.hero_row)
            if note is not None:
                # The hero lands where he is: the window is narrow enough that
                # he always overlaps the note he caught, so there is no need to
                # shove him onto it — and *not* moving him is what keeps a run
                # from drifting a little further sideways on every hop.
                self.hero_row = float(note.row - 1)
                self.hero_vy = 0.0
                self.airborne = False
                self.notas += 1
                self.combo += 1
                self.mejor = max(self.mejor, self.notas)
                return

        if self.hero_row >= self.rows:
            self._begin_restart()

    def _surface_crossed(self, old: float, new: float) -> Note | None:
        """The nearest platform whose surface the hero crossed while descending.

        Only one-way (descending) crossings count. When more than one platform
        is within the landing window, the closest by column wins, so a wide
        tolerance never drops the hero onto a platform he is drifting away from.
        """
        best: Note | None = None
        best_dx = 0
        for note in self.notes:
            feet = note.row - 1
            if old < feet <= new and self._over(note):
                dx = abs(note.col - self.hero_col)
                if best is None or dx < best_dx:
                    best, best_dx = note, dx
        return best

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

        # The hero is *not* carried by the scroll: the notes slide out from under
        # him, and losing his footing (the platform leaving his column) is what
        # punishes standing still. Keeping him put is also what stops a hop from
        # drifting him across the screen, which would march him into a wall.
        if not self.airborne and self.support_row() is None:
            self.airborne = True
            self.hero_vy = 0.0

        self._stock_platforms()

    def _stock_platforms(self) -> None:
        """Keep a platform every ``GAP_CELLS`` columns to the right of the last.

        Spacing (not a fixed spawn column) means the field is already stocked on
        the first frame after a reset and the hero's very first hop has somewhere
        to land; the constant gap is what keeps every hop landable.
        """
        rightmost = max((n.col for n in self.notes), default=0)
        while rightmost < self.width:
            rightmost = rightmost + GAP_CELLS
            self.notes.append(
                Note(
                    col=rightmost,
                    row=self._spawn_row(),
                    glyph=self._rng.choice(NOTE_GLYPHS),
                )
            )

    def _spawn_row(self) -> int:
        # Height jitter is relative to the previous platform, not absolute, so
        # consecutive platforms never differ by more than the jump can climb
        # (``2 * HEIGHT_JITTER`` rows at most): every gap is reachable in one hop.
        row = self._last_spawn_row + self._rng.randint(-HEIGHT_JITTER, HEIGHT_JITTER)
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
