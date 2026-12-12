"""Stage 4: turn each keyframe into animated takes (Gemini Omni or Kling, see config); skips existing takes."""
from concurrent.futures import ThreadPoolExecutor, as_completed

import fal_client

import config
from pipeline import omni
from pipeline.costs import PlannedCall, animation_cost_inr, log_call
from pipeline.models import Project, Shot
from pipeline.net import download_bytes, retry_network
from pipeline.paths import ProjectPaths, write_atomic


def build_motion_prompt(project: Project, shot: Shot) -> str:
    prompt = f"{shot.motion} {project.settings.motion_suffix}"
    if config.ANIMATION_PROVIDER == "omni":
        return config.OMNI_STYLE_PREFIX + prompt + config.OMNI_PROMPT_SUFFIX
    return prompt


def build_arguments(project: Project, shot: Shot, keyframe_url: str) -> dict:
    return {
        "start_image_url": keyframe_url,
        "prompt": build_motion_prompt(project, shot),
        "duration": str(shot.seconds),
        "generate_audio": False,
        "negative_prompt": project.settings.negative_prompt,
    }


def jobs_to_make(project: Project, only_shot: int | None) -> list[tuple[Shot, int]]:
    return [(shot, take_number)
            for shot in project.selected_shots(only_shot)
            for take_number in range(1, project.settings.takes_per_shot + 1)
            if not project.paths.take(shot.shot_number, take_number).exists()]


def planned_call(shot: Shot, take_number: int) -> PlannedCall:
    return PlannedCall("animate", shot.shot_number, take_number, config.ANIMATION_MODEL, shot.seconds,
                       animation_cost_inr(shot.seconds), f"Animate shot {shot.shot_number} take {take_number}")


def plan(project: Project, only_shot: int | None = None) -> list[PlannedCall]:
    return [planned_call(shot, take) for shot, take in jobs_to_make(project, only_shot)]


def next_take_number(project: Project, shot_number: int) -> int:
    take_number = 1
    while project.paths.take(shot_number, take_number).exists():
        take_number += 1
    return take_number


def plan_retake(project: Project, shot_number: int) -> list[PlannedCall]:
    return [planned_call(project.shot(shot_number), next_take_number(project, shot_number))]


@retry_network
def request_kling_video(arguments: dict) -> bytes:
    result = fal_client.subscribe(config.ANIMATION_MODEL, arguments=arguments)
    return download_bytes(result["video"]["url"])


def make_take(project: Project, shot: Shot, take_number: int) -> None:
    keyframe = project.paths.keyframe(shot.shot_number)
    if not keyframe.exists():
        raise FileNotFoundError(f"Shot {shot.shot_number}: keyframe missing. Run the keyframes stage first.")
    prompt = build_motion_prompt(project, shot)
    if config.ANIMATION_PROVIDER == "omni":
        video_bytes = omni.generate_clip(prompt, keyframe, shot.seconds)
    else:
        video_bytes = request_kling_video(build_arguments(project, shot, fal_client.upload_file(keyframe)))
    take_path = project.paths.take(shot.shot_number, take_number)
    write_atomic(take_path, video_bytes)
    ProjectPaths.prompt_file(take_path).write_text(prompt, encoding="utf-8")


def run_jobs(project: Project, jobs: list[tuple[Shot, int]]) -> None:
    """Run takes in parallel. Costs are logged here, in one thread, as each take finishes."""
    with ThreadPoolExecutor(max_workers=config.MAX_PARALLEL_ANIMATION_JOBS) as pool:
        futures = {pool.submit(make_take, project, shot, take): (shot, take) for shot, take in jobs}
        failures = []
        for future in as_completed(futures):
            shot, take = futures[future]
            try:
                future.result()
            except Exception as error:  # keep going so finished takes are saved and logged
                failures.append(f"shot {shot.shot_number} take {take}: {error}")
                continue
            log_call(project.paths, planned_call(shot, take))
            print(f"  made {project.paths.take(shot.shot_number, take).name}")
    if failures:
        raise RuntimeError("Some takes failed (rerun animate to retry only these):\n  " + "\n  ".join(failures))


def run(project: Project, only_shot: int | None = None) -> None:
    run_jobs(project, jobs_to_make(project, only_shot))


def run_retake(project: Project, shot_number: int) -> None:
    run_jobs(project, [(project.shot(shot_number), next_take_number(project, shot_number))])
