from __future__ import annotations

import random

import pytest

from ytm_player.ui.game_model import (
    GAP_CELLS,
    MAX_BPM,
    MIN_BPM,
    NOTE_WIDTH,
    GameModel,
    render_scene,
)


def _model(**kw) -> GameModel:
    kw.setdefault("width", 40)
    kw.setdefault("rows", 12)
    kw.setdefault("rng", random.Random(0))
    return GameModel(**kw)


def _tick_until(model: GameModel, pred, *, dt: int = 10, limit: int = 5000) -> bool:
    for _ in range(limit):
        model.tick(dt)
        if pred():
            return True
    return False


def test_starts_grounded_on_a_platform() -> None:
    m = _model()
    assert m.grounded() is True
    assert m.support_row() is not None
    assert m.notas == 0 and m.combo == 0 and m.mejor == 0


def test_hero_survives_the_opening_grace() -> None:
    m = _model()
    for _ in range(5):
        m.tick(50)  # 250 ms, still inside the opening grace
    assert m.grounded() is True


def test_notes_spawn_from_the_right_edge() -> None:
    m = _model()
    assert _tick_until(m, lambda: len(m.notes) > 1)  # start note + a spawned one
    assert any(n.col >= m.width - 1 for n in m.notes)


def test_hero_holds_his_column_while_the_world_scrolls() -> None:
    # The hero is *not* carried by the scroll: he keeps his column and the notes
    # slide out from under him. That is what stops a long run from drifting.
    m = _model()
    start = m.hero_col
    start_cols = sorted(n.col for n in m.notes)
    assert _tick_until(m, lambda: m.steps >= 3)
    assert m.hero_col == start
    now = {n.col for n in m.notes}
    assert all(c - 3 in now for c in start_cols)  # every note slid left three


def test_standing_still_eventually_drops_the_hero() -> None:
    # Losing your footing is the whole pressure: if the hero never jumps, the
    # note scrolls out from under him and he falls.
    m = _model()
    assert _tick_until(m, lambda: m.restarting, limit=2000)


def test_notes_are_evenly_spaced_at_max_speed() -> None:
    m = _model(bpm=MAX_BPM, width=60)
    assert _tick_until(m, lambda: len(m.notes) >= 6)
    cols = sorted(n.col for n in m.notes)
    for a, b in zip(cols, cols[1:]):
        assert b - a == GAP_CELLS


def test_start_has_a_reachable_runway_of_platforms() -> None:
    # The old model spawned a single note with the next one half a screen away,
    # so the very first jump had nothing to land on. The start must be stocked.
    m = _model(width=120, rows=20)
    assert m.grounded() and m.support_row() is not None
    cols = sorted(n.col for n in m.notes)
    assert len(cols) >= 3
    for a, b in zip(cols, cols[1:]):
        assert b - a <= GAP_CELLS


def test_blind_jumping_never_falls() -> None:
    # Playability guard: a player who only ever jumps the instant he lands must
    # never be forced into the void, at any tempo. This is the whole game.
    for bpm in (MIN_BPM, 90, 120, 160, MAX_BPM):
        m = _model(width=120, rows=20, bpm=bpm)
        fell = False
        for _ in range(12000):  # two minutes of game time
            m.jump()  # a no-op while airborne
            m.tick(10)
            fell = fell or m.restarting
        assert fell is False, f"forced fall at {bpm} bpm"


def test_every_landing_leaves_the_hero_on_the_platform() -> None:
    # The landing window is deliberately generous, so a landing must still leave
    # the hero overlapping a real platform — never standing in the gap beside it.
    for bpm in (MIN_BPM, 120, MAX_BPM):
        m = _model(width=60, bpm=bpm)
        for _ in range(6000):
            if not m.airborne and not m.restarting:
                m.jump()
            airborne = m.airborne
            m.tick(10)
            if airborne and not m.airborne and not m.restarting:
                overlaps = any(
                    n.col <= m.hero_col + NOTE_WIDTH - 1 and m.hero_col <= n.col + NOTE_WIDTH - 1
                    for n in m.notes
                )
                assert overlaps, "landed in the void beside a note"


def test_gaps_never_outrun_a_single_jump() -> None:
    m = _model(width=120, rows=20, bpm=MAX_BPM)
    for _ in range(3000):
        m.tick(10)
        cols = sorted(n.col for n in m.notes)
        for a, b in zip(cols, cols[1:]):
            assert b - a <= GAP_CELLS


def test_platforms_stay_within_one_jump_reach() -> None:
    # The jump peaks about 3 rows, so a platform more than 2 rows above the one
    # the hero stands on is unreachable: spawn heights must respect that, or
    # some transitions are forced death regardless of skill.
    m = _model(width=60, rows=14)
    for _ in range(4000):
        m.tick(10)
        ordered = sorted(m.notes, key=lambda n: n.col)  # col order == spawn order
        for below, above in zip(ordered, ordered[1:]):
            assert abs(above.row - below.row) <= 2, (below.row, above.row)


def test_higher_bpm_scrolls_faster() -> None:
    slow, fast = _model(bpm=MIN_BPM), _model(bpm=MAX_BPM)
    for _ in range(200):
        slow.tick(10)
        fast.tick(10)
    assert fast.steps > slow.steps


def test_jump_lifts_the_hero_and_gravity_brings_him_back() -> None:
    m = _model()
    base = m.hero_row
    m.jump()
    assert m.airborne is True
    assert _tick_until(m, lambda: m.hero_row < base - 0.5)  # went up
    assert _tick_until(m, lambda: m.grounded())  # gravity brought him back down
    # A jump now carries the hero onto the *next* platform, so he lands within
    # one hop of where he started, on a real platform — not necessarily the same.
    assert abs(m.hero_row - base) <= 2
    assert m.support_row() is not None


def test_no_landing_while_rising() -> None:
    # One-way platforms: a rising hero is never glued back to what is below.
    m = _model()
    m.jump()
    for _ in range(60):
        m.tick(10)
        if m.hero_vy >= 0:
            break
        assert m.grounded() is False


def test_landing_scores() -> None:
    m = _model()
    m.jump()
    assert _tick_until(m, lambda: m.grounded())
    assert m.notas == 1 and m.combo == 1 and m.mejor == 1


def test_jump_while_airborne_is_a_noop() -> None:
    m = _model()
    m.jump()
    m.tick(20)
    vy = m.hero_vy
    m.jump()  # key spam: must not reset the arc
    assert m.airborne is True
    assert m.hero_vy == vy


def test_falling_off_restarts_cleanly() -> None:
    m = _model(rows=10)
    m.notas, m.combo, m.mejor = 3, 3, 5
    m.notes = []  # nothing under the hero -> he falls
    assert _tick_until(m, lambda: m.restarting)
    assert _tick_until(m, lambda: not m.restarting)
    assert m.grounded() is True  # a start platform is placed under him
    assert m.notas == 0 and m.combo == 0
    assert m.mejor == 5  # preserved across the run


def test_bpm_is_clamped() -> None:
    m = _model()
    m.set_bpm(1)
    assert m.bpm == MIN_BPM
    m.set_bpm(9999)
    assert m.bpm == MAX_BPM


def test_key_spam_does_not_crash_or_escape_bounds() -> None:
    m = _model()
    for _ in range(300):
        m.jump()
        m.move_left()
        m.move_right()
    m.tick(500)
    assert m.hero_col >= 0
    assert 0 <= m.hero_row <= m.rows + 6


def test_runs_without_a_player() -> None:
    m = _model(bpm=90)
    for _ in range(200):
        m.tick(10)
    assert m.notas >= 0 and m.mejor >= 0


def test_render_scene_shape_and_content() -> None:
    m = _model(width=40, rows=10)
    for _ in range(20):
        m.tick(50)
    lines = render_scene(m, width=40, height=12)
    assert len(lines) == 12
    assert all(len(line) == 40 for line in lines)
    joined = "\n".join(lines)
    assert "O" in joined
    assert any(g in joined for g in ("♪", "♫", "♩", "♬"))
    assert "notas" in joined


def test_render_scene_shows_controls_hint() -> None:
    m = _model(width=80, rows=16)
    joined = "\n".join(render_scene(m, width=80, height=18))
    assert "saltar" in joined and "salir" in joined


@pytest.mark.parametrize(("w", "h"), [(0, 0), (4, 2), (1, 1), (5, 0), (3, 20), (40, 2)])
def test_render_scene_survives_tiny_terminal(w: int, h: int) -> None:
    m = _model(width=40, rows=10)
    lines = render_scene(m, width=w, height=h)  # must not raise
    assert len(lines) == h
    assert all(len(line) == w for line in lines)
