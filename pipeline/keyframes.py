"""Stage 3: one still image per shot, drawn from the character sheets (skips existing files)."""
import config
from pipeline.costs import PlannedCall, image_cost_inr, log_call
from pipeline.images import generate_image
from pipeline.models import Project, Shot
from pipeline.paths import ProjectPaths, write_atomic

KEYFRAME_TEMPLATE = (
    "Using the attached character references exactly (same colours, clothes, ears and proportions), "
    "draw this scene:\n{visual}\n"
    "Wide 16:9 frame, characters fully visible in the middle third, simple uncluttered background, "
    "calm starting pose.\n{style_line}"
)
SAME_SCENE_NOTE = "\nSame meadow and background as the attached scene."


def shots_to_make(project: Project, only_shot: int | None) -> list[Shot]:
    return [s for s in project.selected_shots(only_shot) if not project.paths.keyframe(s.shot_number).exists()]


def uses_scene_reference(project: Project, shot: Shot) -> bool:
    reference_shot = project.settings.scene_reference_shot
    return reference_shot is not None and shot.shot_number > reference_shot


def build_prompt(project: Project, shot: Shot) -> str:
    prompt = KEYFRAME_TEMPLATE.format(visual=shot.visual, style_line=project.settings.style_line)
    return prompt + SAME_SCENE_NOTE if uses_scene_reference(project, shot) else prompt


def reference_images(project: Project, shot: Shot) -> list:
    paths = project.paths
    sheets = [paths.character_sheet(character_id) for character_id in shot.character_ids]
    missing = [sheet.name for sheet in sheets if not sheet.exists()]
    if missing:
        raise FileNotFoundError(f"Shot {shot.shot_number}: missing {missing}. Run the characters stage first.")
    if uses_scene_reference(project, shot):
        scene = paths.keyframe(project.settings.scene_reference_shot)
        if not scene.exists():
            raise FileNotFoundError(
                f"Shot {shot.shot_number} needs the shot {project.settings.scene_reference_shot} "
                f"keyframe as a scene reference. Make that keyframe first.")
        sheets.append(scene)
    return sheets


def plan(project: Project, only_shot: int | None = None) -> list[PlannedCall]:
    return [PlannedCall("keyframes", s.shot_number, None, config.IMAGE_MODEL, 1, image_cost_inr(),
                        f"Draw keyframe for shot {s.shot_number}")
            for s in shots_to_make(project, only_shot)]


def run(project: Project, only_shot: int | None = None) -> None:
    for shot, call in zip(shots_to_make(project, only_shot), plan(project, only_shot)):
        prompt = build_prompt(project, shot)
        image_path = project.paths.keyframe(shot.shot_number)
        write_atomic(image_path, generate_image(prompt, reference_images(project, shot)))
        ProjectPaths.prompt_file(image_path).write_text(prompt, encoding="utf-8")
        log_call(project.paths, call)
        print(f"  made {image_path.name}")
