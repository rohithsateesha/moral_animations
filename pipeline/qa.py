"""Stage 7 (no API): extract a frame every 2 s and write frames/index.md mapping frame -> shot and time.

Claude Code (or you) then looks at the frames and writes qa_report.md. This only prepares the review.
"""
import subprocess

from pipeline.costs import PlannedCall
from pipeline.models import Project

FRAME_EVERY_SECONDS = 2
FRAME_WIDTH = 960


def plan(project: Project, only_shot: int | None = None) -> list[PlannedCall]:
    return []


def frame_extract_command(video: str, output_pattern: str) -> list[str]:
    return ["ffmpeg", "-y", "-i", video, "-vf", f"fps=1/{FRAME_EVERY_SECONDS},scale={FRAME_WIDTH}:-1", output_pattern]


def frame_location(project: Project, frame_number: int) -> tuple[int, float]:
    """Frame numbers start at 1 and sit at 0 s, 2 s, 4 s ... Returns (shot number, seconds into the shot)."""
    time_in_video = (frame_number - 1) * FRAME_EVERY_SECONDS
    shot_start = 0
    for shot in project.shot_list.shots:
        if time_in_video < shot_start + shot.seconds:
            return shot.shot_number, time_in_video - shot_start
        shot_start += shot.seconds
    last = project.shot_list.shots[-1]
    return last.shot_number, last.seconds


def build_index(project: Project, frame_count: int) -> str:
    lines = ["# Frame index", "", "| Frame file | Video time | Shot | Seconds into shot |", "|---|---|---|---|"]
    for frame_number in range(1, frame_count + 1):
        shot_number, offset = frame_location(project, frame_number)
        lines.append(f"| frame{frame_number:03}.png | {(frame_number - 1) * FRAME_EVERY_SECONDS} s | "
                     f"{shot_number} | {offset} s |")
    return "\n".join(lines) + "\n"


def run(project: Project, only_shot: int | None = None) -> None:
    paths = project.paths
    if not paths.final_video.exists():
        raise FileNotFoundError("No final.mp4 yet. Run assemble first.")
    paths.frames_dir.mkdir(exist_ok=True)
    for old_frame in paths.frames_dir.glob("frame*.png"):
        old_frame.unlink()
    command = frame_extract_command("output/final.mp4", "frames/frame%03d.png")
    result = subprocess.run(command, cwd=paths.root, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg failed:\n{result.stderr[-1500:]}")
    frame_count = len(list(paths.frames_dir.glob("frame*.png")))
    (paths.frames_dir / "index.md").write_text(build_index(project, frame_count), encoding="utf-8")
    print(f"  extracted {frame_count} frames. Review them, then write {paths.qa_report_file.name}.")
