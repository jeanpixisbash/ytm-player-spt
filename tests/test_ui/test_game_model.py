from __future__ import annotations

import random

from ytm_player.ui.game_model import (
    HERO_COL,
    MAX_BPM,
    MIN_BPM,
    MOVE_MS,
    GameModel,
    render_scene,
)


def _model(**kw) -> GameModel:
    kw.setdefault("width", 40)
    kw.setdefault("rng", random.Random(0))
    return GameModel(**kw)


def test_spawns_one_note_per_pulse() -> None:
    m = _model(bpm=120)  # pulse = 500 ms
    m.tick(500)
    assert len(m.notes) == 1
    m.tick(500)
    assert len(m.notes) == 2


def test_notes_move_left_over_time() -> None:
    m = _model(bpm=120)
    m.tick(500)
    start = m.notes[0].col
    m.tick(MOVE_MS)
    assert m.notes[0].col == start - 1


def test_jump_clears_note_and_counts() -> None:
    m = _model(bpm=120)
    m.tick(500)
    m.notes[0].col = HERO_COL + 1
    m.jump()
    assert m.airborne is True
    m.tick(MOVE_MS)  # note reaches the hero while airborne
    assert m.jumped == 1 and m.combo == 1 and m.notes == []


def test_hit_stumbles_and_resets_combo() -> None:
    m = _model(bpm=120)
    m.tick(500)
    m.combo = 5
    m.notes[0].col = HERO_COL + 1
    m.tick(MOVE_MS)  # not airborne -> hit
    assert m.stumbling is True
    assert m.combo == 0


def test_jump_while_airborne_is_a_noop() -> None:
    m = _model(bpm=120)
    m.jump()
    assert m.airborne is True
    m.jump()  # key spam: must not stack
    m.tick(10)
    assert m.airborne is True  # still on the same arc


def test_bpm_is_clamped() -> None:
    m = _model()
    m.set_bpm(1)
    assert m.bpm == MIN_BPM
    m.set_bpm(9999)
    assert m.bpm == MAX_BPM


def test_render_scene_shape_and_content() -> None:
    m = _model(bpm=120, width=40)
    m.tick(500)
    lines = render_scene(m, width=40, height=10)
    assert len(lines) == 10
    assert all(len(line) == 40 for line in lines)
    joined = "\n".join(lines)
    assert "O" in joined  # hero head
    assert any(g in joined for g in ("♪", "♫", "♩"))  # a note
    assert "tempo 120" in joined  # HUD


def test_render_scene_survives_tiny_terminal() -> None:
    m = _model(bpm=120, width=4)
    lines = render_scene(m, width=4, height=2)  # must not raise
    assert len(lines) == 2
    assert all(len(line) == 4 for line in lines)


def test_render_scene_shows_a_controls_hint() -> None:
    # Discoverability: the game's keys are re-purposed (globally space is
    # play/pause and +/- are volume), so the scene must say what they do.
    m = _model(bpm=120)
    joined = "\n".join(render_scene(m, width=78, height=12))
    assert "space salta" in joined
    assert "q salir" in joined


def test_game_runs_without_a_player() -> None:
    # The model never reads the player/track; it only needs numbers.
    m = _model(bpm=90)
    for _ in range(20):
        m.tick(100)
    assert m.jumped >= 0 and m.combo >= 0
