"""Stage 2: one character reference sheet per character (skips sheets that already exist)."""
import config
from pipeline.costs import PlannedCall, image_cost_inr, log_call
from pipeline.images import generate_image
from pipeline.models import Character, Project
from pipeline.paths import ProjectPaths, write_atomic

SHEET_TEMPLATE = (
    "Character reference sheet on a plain white background: front view, side view and back view "
    "of the character, plus three face expressions (happy, surprised, sad). "
    "The character: {description}\n{style_line}"
)
SAME_STYLE_NOTE = "\nSame art style as the attached image."


def missing_characters(project: Project) -> list[Character]:
    return [c for c in project.settings.characters
            if not project.paths.character_sheet(c.character_id).exists()]


def plan(project: Project, only_shot: int | None = None) -> list[PlannedCall]:
    return [PlannedCall("characters", None, None, config.IMAGE_MODEL, 1, image_cost_inr(),
                        f"Draw character sheet for '{c.character_id}'")
            for c in missing_characters(project)]


def build_prompt(character: Character, style_line: str, is_first_sheet: bool) -> str:
    prompt = SHEET_TEMPLATE.format(description=character.description, style_line=style_line)
    return prompt if is_first_sheet else prompt + SAME_STYLE_NOTE


def run(project: Project, only_shot: int | None = None) -> None:
    paths, settings = project.paths, project.settings
    first_sheet = paths.character_sheet(settings.characters[0].character_id)
    for character, call in zip(missing_characters(project), plan(project)):
        # The first character sets the art style; later ones copy it from the first sheet.
        is_first = character is settings.characters[0]
        references = [] if is_first or not first_sheet.exists() else [first_sheet]
        prompt = build_prompt(character, settings.style_line, is_first or not references)
        sheet_path = paths.character_sheet(character.character_id)
        write_atomic(sheet_path, generate_image(prompt, references))
        ProjectPaths.prompt_file(sheet_path).write_text(prompt, encoding="utf-8")
        log_call(paths, call)
        print(f"  made {sheet_path.name}")
