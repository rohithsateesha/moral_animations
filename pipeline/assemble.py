"""Stage 6: join clips, narration, music, captions and title into output/final.mp4 with FFmpeg.

Every FFmpeg command is built by a small function that returns the argument list, so tests can
check it without running FFmpeg. All paths are relative to the project folder, because FFmpeg is
run from there (the subtitles filter breaks on Windows drive letters).
"""
import shutil
import subprocess
from pathlib import Path

import config
from pipeline.costs import PlannedCall
from pipeline.models import Project, ShotList
from pipeline.paths import write_atomic

WORK_DIR = "output/work"
MUSIC_FADE_SECONDS = 2
CLIP_AUDIO_LUFS = -30  # loudness of the clips' own sound when used as a background bed

# language -> candidate (font file, family name inside that file), best first.
# Noto fonts are preferred (put the .ttf in the repo's fonts/ folder); Windows' Nirmala UI covers
# English, Kannada, Hindi, Tamil and Telugu.
FONTS = {
    "en-IN": [("NotoSans-Regular.ttf", "Noto Sans"), ("arial.ttf", "Arial")],
    "kn-IN": [("NotoSansKannada-Regular.ttf", "Noto Sans Kannada"), ("Nirmala.ttc", "Nirmala UI")],
    "hi-IN": [("NotoSansDevanagari-Regular.ttf", "Noto Sans Devanagari"), ("Nirmala.ttc", "Nirmala UI")],
}
FONT_SEARCH_DIRS = [Path("fonts"), Path("C:/Windows/Fonts")]
WORK_FONT_DIR = f"{WORK_DIR}/fonts"


def plan(project: Project, only_shot: int | None = None) -> list[PlannedCall]:
    return []  # assembling is local and free


# ---------- captions ----------

def format_srt_time(seconds: float) -> str:
    total_ms = round(seconds * 1000)
    hours, remainder = divmod(total_ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{secs:02},{millis:03}"


def shot_start_times(shot_list: ShotList) -> list[float]:
    """Each shot starts one crossfade earlier than the previous shot ends, because they overlap."""
    starts, current = [], 0.0
    for shot in shot_list.shots:
        starts.append(current)
        current += shot.seconds - config.CROSSFADE_SECONDS
    return starts


def total_seconds(shot_list: ShotList) -> float:
    last_start = shot_start_times(shot_list)[-1]
    return last_start + shot_list.shots[-1].seconds


def build_srt(shot_list: ShotList) -> str:
    """One caption per shot, starting 0.5 s into the shot and ending when the shot ends."""
    blocks = []
    for shot, shot_start in zip(shot_list.shots, shot_start_times(shot_list)):
        caption_start = shot_start + config.NARRATION_START_DELAY_SECONDS
        blocks.append(f"{shot.shot_number}\n{format_srt_time(caption_start)} --> "
                      f"{format_srt_time(shot_start + shot.seconds)}\n{shot.narration}\n")
    return "\n".join(blocks)


# ---------- FFmpeg command builders (return argument lists) ----------

def normalise_shot_command(clip: str, narration: str, seconds: int, output: str,
                           clip_audio_volume: float = 0.0) -> list[str]:
    """One shot: 1080p/30 fps video, narration starting 0.5 s in, optionally over the clip's own sound."""
    video_filter = (f"scale={config.OUTPUT_WIDTH}:{config.OUTPUT_HEIGHT}:force_original_aspect_ratio=decrease,"
                    f"pad={config.OUTPUT_WIDTH}:{config.OUTPUT_HEIGHT}:(ow-iw)/2:(oh-ih)/2,fps={config.OUTPUT_FPS}")
    delay_ms = int(config.NARRATION_START_DELAY_SECONDS * 1000)
    narration_filter = f"adelay={delay_ms}|{delay_ms},apad"
    encode = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-ac", "2", output]
    if clip_audio_volume > 0:
        # level the clip's sound to a quiet even bed, then mix the narration over it
        audio_graph = (f"[0:a]loudnorm=I={CLIP_AUDIO_LUFS}:TP=-3,volume={clip_audio_volume},apad[bed];"
                       f"[1:a]{narration_filter}[voice];[bed][voice]amix=inputs=2:duration=longest:normalize=0[a]")
        return ["ffmpeg", "-y", "-i", clip, "-i", narration, "-vf", video_filter, "-filter_complex", audio_graph,
                "-map", "0:v", "-map", "[a]", "-t", str(seconds), *encode]
    return ["ffmpeg", "-y", "-i", clip, "-i", narration, "-vf", video_filter, "-af", narration_filter,
            "-map", "0:v", "-map", "1:a", "-t", str(seconds), "-shortest", *encode]


def crossfade_command(clips: list[str], durations: list[int], fade: float, output: str) -> list[str]:
    """Join clips with a dissolve (video) and an audio crossfade between each pair."""
    filters, video_label, audio_label, elapsed = [], "0:v", "0:a", durations[0]
    for index in range(1, len(clips)):
        offset = elapsed - fade
        filters.append(f"[{video_label}][{index}:v]xfade=transition=fade:duration={fade}:offset={offset}[v{index}]")
        filters.append(f"[{audio_label}][{index}:a]acrossfade=d={fade}[a{index}]")
        video_label, audio_label, elapsed = f"v{index}", f"a{index}", offset + durations[index]
    inputs = [part for clip in clips for part in ("-i", clip)]
    return ["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(filters),
            "-map", f"[{video_label}]", "-map", f"[{audio_label}]",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-ac", "2", output]


def mix_music_command(video: str, music: str, volume: float, total_seconds: float, output: str) -> list[str]:
    fade_start = total_seconds - MUSIC_FADE_SECONDS
    music_filter = (f"[1:a]volume={volume},afade=t=out:st={fade_start}:d={MUSIC_FADE_SECONDS}[music];"
                    f"[0:a][music]amix=inputs=2:duration=first:normalize=0[mixed]")
    return ["ffmpeg", "-y", "-i", video, "-stream_loop", "-1", "-i", music, "-filter_complex", music_filter,
            "-map", "0:v", "-map", "[mixed]", "-t", str(total_seconds), "-c:v", "copy", "-c:a", "aac", output]


def escape_filter_path(path: str) -> str:
    """Escape a path for use inside an FFmpeg filter argument (the ':' of a drive letter)."""
    return path.replace("\\", "/").replace(":", "\\:")


def finish_command(video: str, captions: str, title_file: str, font_family: str, font_file: str,
                   font_dir: str, output: str, burn_captions: bool = True) -> list[str]:
    subtitles = (f"subtitles={captions}:fontsdir={escape_filter_path(font_dir)}"
                 f":force_style='FontName={font_family},FontSize=22,Outline=2'")
    title = (f"drawtext=textfile={title_file}:fontfile={escape_filter_path(font_file)}:fontsize=72:"
             f"fontcolor=white:borderw=4:bordercolor=black:x=(w-text_w)/2:y=h*0.12:enable='between(t,0,3)'")
    video_filter = f"{subtitles},{title}" if burn_captions else title
    return ["ffmpeg", "-y", "-i", video, "-vf", video_filter,
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "copy", output]


# ---------- running it ----------

def find_font(language_code: str) -> tuple[str, Path]:
    candidates = FONTS.get(language_code, FONTS["en-IN"])
    for directory in FONT_SEARCH_DIRS:
        for file_name, family in candidates:
            if (directory / file_name).exists():
                return family, directory / file_name
    wanted = candidates[0]
    raise FileNotFoundError(
        f"No font found for {language_code}. Download '{wanted[1]}' from Google Fonts and put "
        f"{wanted[0]} in the repo's fonts/ folder.")


def check_inputs(project: Project) -> None:
    paths = project.paths
    missing = [p.relative_to(paths.root).as_posix() for s in project.shot_list.shots
               for p in (paths.clip(s.shot_number), paths.narration(s.shot_number)) if not p.exists()]
    if missing:
        raise FileNotFoundError(f"Cannot assemble, missing: {missing}. Run pick/narrate first.")
    if not paths.music_file.exists() and not project.settings.use_clip_audio:
        raise FileNotFoundError(f"Cannot assemble: put your music at {paths.music_file} and rerun "
                                f"(or set use_clip_audio to true in project.json).")


def run_ffmpeg(arguments: list[str], working_dir: Path) -> None:
    result = subprocess.run(arguments, cwd=working_dir, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg failed ({' '.join(arguments[:6])} ...):\n{result.stderr[-1500:]}")


def run(project: Project, only_shot: int | None = None) -> None:
    paths, shots = project.paths, project.shot_list.shots
    if paths.final_video.exists():
        print("  final.mp4 already exists; delete it to rebuild")
        return
    check_inputs(project)
    font_family, font_file = find_font(project.settings.language_code)
    (paths.root / WORK_FONT_DIR).mkdir(parents=True, exist_ok=True)
    shutil.copy2(font_file, paths.root / WORK_FONT_DIR / font_file.name)  # relative paths avoid drive letters
    video_seconds = total_seconds(project.shot_list)
    clip_audio_volume = project.settings.clip_audio_volume if project.settings.use_clip_audio else 0.0
    for shot in shots:
        run_ffmpeg(normalise_shot_command(f"clips/shot{shot.shot_number}.mp4",
                                          f"audio/narration{shot.shot_number}.wav", shot.seconds,
                                          f"{WORK_DIR}/shot{shot.shot_number}.mp4",
                                          clip_audio_volume), paths.root)
    run_ffmpeg(crossfade_command([f"{WORK_DIR}/shot{shot.shot_number}.mp4" for shot in shots],
                                 [shot.seconds for shot in shots], config.CROSSFADE_SECONDS,
                                 f"{WORK_DIR}/joined.mp4"), paths.root)
    mixed = f"{WORK_DIR}/joined.mp4"
    if paths.music_file.exists():  # music is optional when the clips' own sound is used
        mixed = f"{WORK_DIR}/mixed.mp4"
        run_ffmpeg(mix_music_command(f"{WORK_DIR}/joined.mp4", "audio/music.mp3", project.settings.music_volume,
                                     video_seconds, mixed), paths.root)
    write_atomic(paths.captions_file, build_srt(project.shot_list).encode("utf-8"))
    (paths.root / WORK_DIR / "title.txt").write_text(project.settings.title, encoding="utf-8")
    run_ffmpeg(finish_command(mixed, "output/captions.srt", f"{WORK_DIR}/title.txt",
                              font_family, f"{WORK_FONT_DIR}/{font_file.name}", WORK_FONT_DIR,
                              "output/final.tmp.mp4", project.settings.burn_captions), paths.root)
    (paths.output_dir / "final.tmp.mp4").replace(paths.final_video)
    print(f"  made {paths.final_video}")
