"""Command-line entry point: uv run python -m pipeline.run <command> ..."""
import argparse
import importlib
import shutil
import sys

from dotenv import load_dotenv

import config
from pipeline.localize import localize_project
from pipeline.costs import PlannedCall, check_budget, spent_so_far_inr, total_cost_inr
from pipeline.models import Project, load_project, save_shot_list
from pipeline.paths import write_atomic

# stage name -> checkpoint that must exist before it may run
STAGE_GATES: dict[str, str | None] = {
    "characters": None,
    "keyframes": "characters",
    "animate": "keyframes",
    "narrate": None,
    "assemble": None,
    "qa": None,
}
STAGES_NEEDING_FFMPEG = {"narrate", "assemble", "qa"}
CHECKPOINT_NAMES = ["script", "characters", "keyframes"]


# ---------- helpers ----------

def ffmpeg_is_installed() -> bool:
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


def require_ffmpeg(stage_name: str) -> None:
    if stage_name in STAGES_NEEDING_FFMPEG and not ffmpeg_is_installed():
        raise SystemExit(
            f"Stage '{stage_name}' needs FFmpeg, but ffmpeg/ffprobe is not on PATH. "
            f"Install it (Windows: `winget install Gyan.FFmpeg`), open a new terminal, and rerun."
        )


def load_stage_module(stage_name: str):
    try:
        return importlib.import_module(f"pipeline.{stage_name}")
    except ModuleNotFoundError as error:
        if error.name == f"pipeline.{stage_name}":
            raise SystemExit(f"Stage '{stage_name}' is not built yet.")
        raise


def print_plan(planned_calls: list[PlannedCall]) -> None:
    if not planned_calls:
        print("  (nothing to do: all outputs already exist)")
    for call in planned_calls:
        print(f"  - {call.description}  [{call.model}]  ~Rs {call.cost_inr:.0f}")
    print(f"  Estimated cost: Rs {total_cost_inr(planned_calls):.0f}")


# ---------- stage execution ----------

def run_stage(project: Project, stage_name: str, only_shot: int | None,
              dry_run: bool, allow_over_budget: bool, assume_yes: bool) -> None:
    gate = STAGE_GATES[stage_name]
    if gate and not project.paths.checkpoint(gate).exists():
        raise SystemExit(
            f"Stage '{stage_name}' needs the '{gate}' checkpoint. Review the {gate} output, "
            f"then run: approve {project.paths.name} {gate}"
        )
    require_ffmpeg(stage_name)
    stage_module = load_stage_module(stage_name)
    planned_calls = stage_module.plan(project, only_shot)
    print(f"Stage {stage_name}:")
    print_plan(planned_calls)
    if dry_run:
        return
    estimate = total_cost_inr(planned_calls)
    check_budget(project.paths, estimate, allow_over_budget)
    if estimate > config.ASK_BEFORE_RUN_INR and not assume_yes:
        raise SystemExit(
            f"This run is estimated at Rs {estimate:.0f}, above the Rs {config.ASK_BEFORE_RUN_INR} "
            f"limit. Check the estimate above, then add --yes to go ahead."
        )
    stage_module.run(project, only_shot)


def next_step(project: Project, dry_run: bool, allow_over_budget: bool, assume_yes: bool) -> None:
    """Run every stage that can run, and stop at the next human checkpoint."""
    paths = project.paths
    options = (dry_run, allow_over_budget, assume_yes)
    for stage_name, checkpoint_name in [("characters", "characters"), ("keyframes", "keyframes")]:
        run_stage(project, stage_name, None, *options)
        if not paths.checkpoint(checkpoint_name).exists():
            print(f"\nCHECKPOINT: look at the {checkpoint_name} output, then run:\n"
                  f"  approve {paths.name} {checkpoint_name}")
            return
    run_stage(project, "animate", None, *options)
    missing_clips = [s.shot_number for s in project.shot_list.shots if not paths.clip(s.shot_number).exists()]
    if missing_clips:
        print(f"\nCHECKPOINT: watch the takes in {paths.takes_dir} and pick one per shot "
              f"(shots still unpicked: {missing_clips}):\n  pick {paths.name} <shot> <take>")
        return
    run_stage(project, "narrate", None, *options)
    run_stage(project, "assemble", None, *options)
    print(f"\nCHECKPOINT: watch {paths.final_video}")


# ---------- simple commands ----------

def show_status(project: Project) -> None:
    paths, shots = project.paths, project.shot_list.shots
    count = lambda existing: f"{sum(1 for item in existing if item.exists())}"
    print(f"Project: {project.settings.title}  ({len(shots)} shots)")
    print("Stages:")
    sheets = [paths.character_sheet(c.character_id) for c in project.settings.characters]
    print(f"  characters  {count(sheets)}/{len(sheets)} sheets")
    print(f"  keyframes   {count([paths.keyframe(s.shot_number) for s in shots])}/{len(shots)}")
    takes_total = len(shots) * project.settings.takes_per_shot
    all_takes = [paths.take(s.shot_number, k + 1) for s in shots for k in range(project.settings.takes_per_shot)]
    print(f"  takes       {count(all_takes)}/{takes_total}")
    print(f"  clips       {count([paths.clip(s.shot_number) for s in shots])}/{len(shots)} picked")
    print(f"  narration   {count([paths.narration(s.shot_number) for s in shots])}/{len(shots)}")
    print(f"  final video {'yes' if paths.final_video.exists() else 'no'}")
    print("Checkpoints: " + ", ".join(
        f"{name}={'OK' if paths.checkpoint(name).exists() else '-'}" for name in CHECKPOINT_NAMES))
    print(f"Spent so far: Rs {spent_so_far_inr(paths):.0f} of Rs {config.PROJECT_BUDGET_INR}")
    if not ffmpeg_is_installed():
        print("WARNING: ffmpeg/ffprobe not found on PATH (needed for narrate, assemble, qa).")


def approve_checkpoint(project: Project, checkpoint_name: str) -> None:
    marker = project.paths.checkpoint(checkpoint_name)
    write_atomic(marker, b"")
    print(f"Approved: {marker.name}")


def pick_take(project: Project, shot_number: int, take_number: int) -> None:
    source = project.paths.take(shot_number, take_number)
    if not source.exists():
        raise SystemExit(f"Shot {shot_number}: {source.name} does not exist. Run the animate stage first.")
    write_atomic(project.paths.clip(shot_number), source.read_bytes())
    print(f"Shot {shot_number}: picked take {take_number} -> clips/shot{shot_number}.mp4")


def retake_shot(project: Project, shot_number: int, new_motion: str | None,
                allow_over_budget: bool, assume_yes: bool) -> None:
    require_ffmpeg("animate")
    shot = project.shot(shot_number)
    if new_motion:
        shot.motion = new_motion
        save_shot_list(project.paths, project.shot_list)
        print(f"Shot {shot_number}: motion updated in shot_list.json")
    animate = load_stage_module("animate")
    planned_calls = animate.plan_retake(project, shot_number)
    print_plan(planned_calls)
    estimate = total_cost_inr(planned_calls)
    check_budget(project.paths, estimate, allow_over_budget)
    if estimate > config.ASK_BEFORE_RUN_INR and not assume_yes:
        raise SystemExit("Over the per-run limit. Add --yes to go ahead.")
    animate.run_retake(project, shot_number)


# ---------- CLI ----------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pipeline.run", description="Moral video pipeline")
    commands = parser.add_subparsers(dest="command", required=True)

    def add_project(command: argparse.ArgumentParser) -> None:
        command.add_argument("project")

    def add_spend_flags(command: argparse.ArgumentParser) -> None:
        command.add_argument("--dry-run", action="store_true", help="list calls and costs, make none")
        command.add_argument("--allow-over-budget", action="store_true")
        command.add_argument("--yes", action="store_true", help="confirm a run estimated above the per-run limit")

    add_project(commands.add_parser("status"))
    next_command = commands.add_parser("next")
    add_project(next_command)
    add_spend_flags(next_command)
    stage_command = commands.add_parser("stage")
    add_project(stage_command)
    stage_command.add_argument("stage_name", choices=list(STAGE_GATES))
    stage_command.add_argument("--shot", type=int)
    add_spend_flags(stage_command)
    approve_command = commands.add_parser("approve")
    add_project(approve_command)
    approve_command.add_argument("checkpoint", choices=CHECKPOINT_NAMES)
    pick_command = commands.add_parser("pick")
    add_project(pick_command)
    pick_command.add_argument("shot", type=int)
    pick_command.add_argument("take", type=int)
    retake_command = commands.add_parser("retake")
    add_project(retake_command)
    retake_command.add_argument("shot", type=int)
    retake_command.add_argument("--motion")
    retake_command.add_argument("--allow-over-budget", action="store_true")
    retake_command.add_argument("--yes", action="store_true")
    localize_command = commands.add_parser("localize")
    add_project(localize_command)
    localize_command.add_argument("--language", required=True, help="for example kn-IN")
    localize_command.add_argument("--new-project", required=True)
    return parser


def main(argv: list[str] | None = None) -> None:
    load_dotenv()
    args = build_parser().parse_args(argv)
    if args.command == "localize":
        new_paths = localize_project(args.project, args.new_project, args.language)
        print(f"Created {new_paths.root}\nNext: translate every 'narration' in its shot_list.json into "
              f"{args.language} (own script, max 2 words per second), check narrator_voice in project.json, "
              f"then run: stage {args.new_project} narrate")
        return
    project = load_project(args.project)
    if args.command == "status":
        show_status(project)
    elif args.command == "next":
        next_step(project, args.dry_run, args.allow_over_budget, args.yes)
    elif args.command == "stage":
        run_stage(project, args.stage_name, args.shot, args.dry_run, args.allow_over_budget, args.yes)
    elif args.command == "approve":
        approve_checkpoint(project, args.checkpoint)
    elif args.command == "pick":
        pick_take(project, args.shot, args.take)
    elif args.command == "retake":
        retake_shot(project, args.shot, args.motion, args.allow_over_budget, args.yes)


if __name__ == "__main__":
    try:
        main()
    except (FileNotFoundError, ValueError) as error:
        sys.exit(f"Error: {error}")
