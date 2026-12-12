"""Copy a project into a new language. Reuses characters, keyframes, takes and clips (no new paid
image or animation calls). The narration is translated by Claude Code, which edits the new shot_list.json."""
import json
import shutil

from pipeline.paths import ProjectPaths

# Things that must be regenerated for the new language.
NOT_COPIED = ["audio", "output", "frames", "checkpoints", "cost_log.csv", "qa_report.md"]


def localize_project(source_name: str, new_name: str, language_code: str) -> ProjectPaths:
    source, target = ProjectPaths(source_name), ProjectPaths(new_name)
    if not source.root.exists():
        raise FileNotFoundError(f"Source project not found: {source.root}")
    if target.root.exists():
        raise FileExistsError(f"{target.root} already exists. Pick a new name or delete it.")
    shutil.copytree(source.root, target.root, ignore=shutil.ignore_patterns(*NOT_COPIED))
    for folder in ("audio", "output", "frames", "checkpoints"):
        (target.root / folder).mkdir()
    if source.music_file.exists():
        shutil.copy2(source.music_file, target.music_file)
    settings = json.loads(target.settings_file.read_text(encoding="utf-8"))
    settings["language_code"] = language_code
    target.settings_file.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")
    return target
