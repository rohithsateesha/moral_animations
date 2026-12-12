"""Pydantic models for project.json and shot_list.json, plus the validation rules."""
import json
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, Field, model_validator

import config
from pipeline.paths import ProjectPaths


class Character(BaseModel):
    character_id: str          # "rani" -> characters/rani_sheet.png
    description: str           # fixed text, pasted into every prompt


class ProjectSettings(BaseModel):
    title: str
    language_code: str = "en-IN"
    narrator_voice: str
    narration_pace: float = 0.9
    style_line: str
    motion_suffix: str
    negative_prompt: str
    characters: list[Character]
    scene_reference_shot: int | None = 2
    takes_per_shot: int = 2
    music_volume: float = 0.18
    burn_captions: bool = True            # captions.srt is always written; False = not burned into the video
    use_clip_audio: bool = False          # keep the sound already in the animated clips as the background bed
    clip_audio_volume: float = 1.0        # after levelling the clip sound to a quiet, even bed


class Shot(BaseModel):
    shot_number: int
    seconds: int = Field(ge=3, le=15)
    character_ids: list[str]
    visual: str
    motion: str
    narration: str

    @model_validator(mode="after")
    def narration_fits_in_shot(self) -> "Shot":
        word_count = len(self.narration.split())
        max_words = self.seconds * config.MAX_WORDS_PER_SECOND
        if word_count > max_words:
            raise ValueError(
                f"Shot {self.shot_number} narration has {word_count} words, but a "
                f"{self.seconds} s shot allows at most {max_words}. Cut words in shot_list.json."
            )
        return self


class ShotList(BaseModel):
    title: str
    moral: str
    shots: list[Shot]

    @model_validator(mode="after")
    def shot_numbers_have_no_gaps(self) -> "ShotList":
        numbers = [shot.shot_number for shot in self.shots]
        expected = list(range(1, len(numbers) + 1))
        if numbers != expected:
            raise ValueError(f"Shot numbers must run {expected}, but found {numbers}.")
        return self


def check_characters_exist(shot_list: ShotList, settings: ProjectSettings) -> None:
    """Every character_id used in a shot must be defined in project.json."""
    known_ids = {character.character_id for character in settings.characters}
    for shot in shot_list.shots:
        for character_id in shot.character_ids:
            if character_id not in known_ids:
                raise ValueError(
                    f"Shot {shot.shot_number} uses unknown character '{character_id}'. "
                    f"Add it to project.json (known: {sorted(known_ids)})."
                )


@dataclass
class Project:
    """Everything a stage needs: where files live, the settings, and the shot list."""
    paths: ProjectPaths
    settings: ProjectSettings
    shot_list: ShotList

    def shot(self, shot_number: int) -> Shot:
        for shot in self.shot_list.shots:
            if shot.shot_number == shot_number:
                return shot
        raise ValueError(f"No shot {shot_number} in shot_list.json.")

    def selected_shots(self, only_shot: int | None) -> list[Shot]:
        return [self.shot(only_shot)] if only_shot else self.shot_list.shots


def save_shot_list(paths: ProjectPaths, shot_list: ShotList) -> None:
    paths.shot_list_file.write_text(shot_list.model_dump_json(indent=2), encoding="utf-8")


def load_project(project_name: str, projects_root: Path | None = None) -> Project:
    paths = ProjectPaths(project_name, projects_root)
    if not paths.root.exists():
        raise FileNotFoundError(f"Project folder not found: {paths.root}")
    settings = ProjectSettings.model_validate(json.loads(paths.settings_file.read_text(encoding="utf-8")))
    if not paths.shot_list_file.exists():
        raise FileNotFoundError(
            f"{paths.shot_list_file} is missing. Ask Claude (Pro chat or Claude Code) to write a "
            f"shot list from brief.txt and save it there."
        )
    shot_list = ShotList.model_validate(json.loads(paths.shot_list_file.read_text(encoding="utf-8")))
    check_characters_exist(shot_list, settings)
    return Project(paths, settings, shot_list)
