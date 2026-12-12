"""Cost estimates, the cost_log.csv file, and the budget check."""
import csv
from dataclasses import dataclass
from datetime import datetime

import config
from pipeline.paths import ProjectPaths

LOG_COLUMNS = ["timestamp", "stage", "shot", "take", "model", "units", "cost_inr"]


@dataclass
class PlannedCall:
    """One API call a stage would make. Used for --dry-run and the budget check."""
    stage: str
    shot: int | None
    take: int | None
    model: str
    units: float
    cost_inr: float
    description: str


def animation_cost_inr(seconds: int) -> float:
    return seconds * config.ANIMATION_USD_PER_SECOND * config.INR_PER_USD


def image_cost_inr() -> float:
    return config.IMAGE_USD_PER_IMAGE * config.INR_PER_USD


def speech_cost_inr(character_count: int) -> float:
    return character_count / 10_000 * config.SPEECH_INR_PER_10K_CHARS


def total_cost_inr(planned_calls: list[PlannedCall]) -> float:
    return sum(call.cost_inr for call in planned_calls)


def log_call(paths: ProjectPaths, call: PlannedCall) -> None:
    """Append one line to cost_log.csv, writing the header if the file is new."""
    is_new_file = not paths.cost_log_file.exists()
    with paths.cost_log_file.open("a", newline="", encoding="utf-8") as log_file:
        writer = csv.writer(log_file)
        if is_new_file:
            writer.writerow(LOG_COLUMNS)
        writer.writerow([
            datetime.now().isoformat(timespec="seconds"), call.stage, call.shot or "",
            call.take or "", call.model, call.units, f"{call.cost_inr:.2f}",
        ])


def spent_so_far_inr(paths: ProjectPaths) -> float:
    if not paths.cost_log_file.exists():
        return 0.0
    with paths.cost_log_file.open(newline="", encoding="utf-8") as log_file:
        return sum(float(row["cost_inr"]) for row in csv.DictReader(log_file))


def check_budget(paths: ProjectPaths, estimate_inr: float, allow_over_budget: bool) -> None:
    """Stop with a clear message if this run would push total spend over the cap."""
    spent = spent_so_far_inr(paths)
    if spent + estimate_inr > config.PROJECT_BUDGET_INR and not allow_over_budget:
        raise SystemExit(
            f"Budget stop: spent Rs {spent:.0f} + this run Rs {estimate_inr:.0f} is over the "
            f"Rs {config.PROJECT_BUDGET_INR} cap. Rerun with --allow-over-budget if you accept that."
        )
