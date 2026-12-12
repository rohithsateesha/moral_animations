"""Every file path for a project, in one place, plus the safe-write helper."""
import os
from pathlib import Path

PROJECTS_ROOT = Path(__file__).resolve().parent.parent / "projects"


class ProjectPaths:
    def __init__(self, project_name: str, projects_root: Path | None = None) -> None:
        self.name = project_name
        self.root = (projects_root or PROJECTS_ROOT) / project_name

    # Config files
    @property
    def settings_file(self) -> Path: return self.root / "project.json"
    @property
    def brief_file(self) -> Path: return self.root / "brief.txt"
    @property
    def shot_list_file(self) -> Path: return self.root / "shot_list.json"
    @property
    def cost_log_file(self) -> Path: return self.root / "cost_log.csv"
    @property
    def qa_report_file(self) -> Path: return self.root / "qa_report.md"

    # Folders
    @property
    def characters_dir(self) -> Path: return self.root / "characters"
    @property
    def keyframes_dir(self) -> Path: return self.root / "keyframes"
    @property
    def takes_dir(self) -> Path: return self.root / "takes"
    @property
    def clips_dir(self) -> Path: return self.root / "clips"
    @property
    def audio_dir(self) -> Path: return self.root / "audio"
    @property
    def output_dir(self) -> Path: return self.root / "output"
    @property
    def frames_dir(self) -> Path: return self.root / "frames"
    @property
    def checkpoints_dir(self) -> Path: return self.root / "checkpoints"

    # Individual files
    def character_sheet(self, character_id: str) -> Path: return self.characters_dir / f"{character_id}_sheet.png"
    def keyframe(self, shot_number: int) -> Path: return self.keyframes_dir / f"shot{shot_number}.png"
    def take(self, shot_number: int, take_number: int) -> Path: return self.takes_dir / f"shot{shot_number}_take{take_number}.mp4"
    def clip(self, shot_number: int) -> Path: return self.clips_dir / f"shot{shot_number}.mp4"
    def narration(self, shot_number: int) -> Path: return self.audio_dir / f"narration{shot_number}.wav"
    @property
    def music_file(self) -> Path: return self.audio_dir / "music.mp3"
    @property
    def captions_file(self) -> Path: return self.output_dir / "captions.srt"
    @property
    def final_video(self) -> Path: return self.output_dir / "final.mp4"
    def checkpoint(self, name: str) -> Path: return self.checkpoints_dir / f"{name}_ok"

    @staticmethod
    def prompt_file(output_file: Path) -> Path:
        """shot1.png -> shot1.prompt.txt (the exact prompt used to make it)."""
        return output_file.with_suffix(".prompt.txt")


def write_atomic(destination: Path, data: bytes) -> None:
    """Write to a temporary name, then rename, so a crash never leaves a half-written file."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".tmp")
    temporary.write_bytes(data)
    os.replace(temporary, destination)
