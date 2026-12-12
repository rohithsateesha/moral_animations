"""Offline tests for validation, budget, cost log, atomic writes, status and dry-run."""
import json
import shutil
from pathlib import Path

import pytest
from pydantic import ValidationError

import config
from pipeline import run
from pipeline.costs import PlannedCall, check_budget, log_call, spent_so_far_inr
from pipeline.models import ProjectSettings, Shot, ShotList, check_characters_exist, load_project
from pipeline.paths import ProjectPaths, write_atomic

FIXTURE_PROJECT = Path(__file__).resolve().parent.parent / "projects" / "rani-red-apple"


def make_shot(number: int = 1, seconds: int = 6, narration: str = "Hello little rabbit.",
              character_ids: list[str] | None = None) -> dict:
    return {"shot_number": number, "seconds": seconds, "character_ids": character_ids or ["rani"],
            "visual": "v", "motion": "m", "narration": narration}


@pytest.fixture
def project_copy(tmp_path: Path):
    """A throwaway copy of the fixture project, so tests never touch real files."""
    shutil.copytree(FIXTURE_PROJECT, tmp_path / "demo")
    return load_project("demo", projects_root=tmp_path)


# ---------- validation rules ----------

def test_fixture_project_is_valid(project_copy):
    assert len(project_copy.shot_list.shots) == 5


def test_narration_too_long_is_rejected():
    twelve_words_max = "one two three four five six seven eight nine ten eleven twelve thirteen"
    with pytest.raises(ValidationError, match="allows at most 12"):
        Shot(**make_shot(narration=twelve_words_max))


def test_shot_numbers_must_have_no_gaps():
    with pytest.raises(ValidationError, match="must run"):
        ShotList(title="t", moral="m", shots=[make_shot(1), make_shot(3)])


def test_unknown_character_is_rejected(project_copy):
    shot_list = ShotList(title="t", moral="m", shots=[make_shot(1, character_ids=["ghost"])])
    with pytest.raises(ValueError, match="unknown character 'ghost'"):
        check_characters_exist(shot_list, project_copy.settings)


def test_seconds_limits():
    with pytest.raises(ValidationError):
        Shot(**make_shot(seconds=2))
    with pytest.raises(ValidationError):
        Shot(**make_shot(seconds=16))


# ---------- budget and cost log ----------

def make_call(cost: float) -> PlannedCall:
    return PlannedCall("animate", 1, 1, "model", 6, cost, "test call")


def test_cost_log_adds_up(tmp_path):
    paths = ProjectPaths("demo", tmp_path)
    paths.root.mkdir()
    log_call(paths, make_call(100.0))
    log_call(paths, make_call(50.5))
    assert spent_so_far_inr(paths) == pytest.approx(150.5)


def test_budget_check_stops_when_over(tmp_path):
    paths = ProjectPaths("demo", tmp_path)
    paths.root.mkdir()
    log_call(paths, make_call(config.PROJECT_BUDGET_INR - 10))
    with pytest.raises(SystemExit, match="Budget stop"):
        check_budget(paths, 50, allow_over_budget=False)
    check_budget(paths, 50, allow_over_budget=True)  # allowed with the flag
    check_budget(paths, 5, allow_over_budget=False)  # still within the cap


# ---------- files are the state ----------

def test_write_atomic_leaves_no_temp_file(tmp_path):
    destination = tmp_path / "sub" / "file.bin"
    write_atomic(destination, b"abc")
    assert destination.read_bytes() == b"abc"
    assert not list(tmp_path.rglob("*.tmp"))


def test_approve_and_pick(project_copy):
    run.approve_checkpoint(project_copy, "characters")
    assert project_copy.paths.checkpoint("characters").exists()
    project_copy.paths.takes_dir.mkdir(exist_ok=True)
    project_copy.paths.take(3, 2).write_bytes(b"video")
    run.pick_take(project_copy, 3, 2)
    assert project_copy.paths.clip(3).read_bytes() == b"video"


def test_pick_missing_take_gives_clear_error(project_copy):
    with pytest.raises(SystemExit, match="does not exist"):
        run.pick_take(project_copy, 3, 2)


def test_status_runs(project_copy, capsys):
    run.show_status(project_copy)
    output = capsys.readouterr().out
    assert "Rani and the Red Apple" in output and "Spent so far" in output


def test_stage_is_blocked_without_checkpoint(project_copy):
    with pytest.raises(SystemExit, match="needs the 'characters' checkpoint"):
        run.run_stage(project_copy, "keyframes", None, True, False, False)
