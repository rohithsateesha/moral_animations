"""Stage 5: one Sarvam voice-over per shot (skips existing files), then check it fits the shot."""
import base64
import os
import subprocess

from sarvamai import SarvamAI

import config
from pipeline.costs import PlannedCall, log_call, speech_cost_inr
from pipeline.models import Project, Shot
from pipeline.net import retry_network
from pipeline.paths import write_atomic

FIT_MARGIN_SECONDS = 1.0


def shots_to_make(project: Project, only_shot: int | None) -> list[Shot]:
    return [s for s in project.selected_shots(only_shot) if not project.paths.narration(s.shot_number).exists()]


def plan(project: Project, only_shot: int | None = None) -> list[PlannedCall]:
    return [PlannedCall("narrate", s.shot_number, None, config.SPEECH_MODEL, len(s.narration),
                        speech_cost_inr(len(s.narration)), f"Voice shot {s.shot_number} ({len(s.narration)} characters)")
            for s in shots_to_make(project, only_shot)]


@retry_network
def synthesize(project: Project, text: str) -> bytes:
    client = SarvamAI(api_subscription_key=os.environ["SARVAM_API_KEY"])
    response = client.text_to_speech.convert(
        text=text, language_code=project.settings.language_code, model=config.SPEECH_MODEL,
        speaker=project.settings.narrator_voice, pace=project.settings.narration_pace,
        speech_sample_rate=config.NARRATION_SAMPLE_RATE,
    )
    return base64.b64decode(response.audios[0])


def audio_duration_seconds(audio_path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(audio_path)],
        capture_output=True, text=True, check=True)
    return float(result.stdout.strip())


def too_long_warning(shot: Shot, duration: float) -> str | None:
    limit = shot.seconds - FIT_MARGIN_SECONDS
    if duration <= limit:
        return None
    return (f"WARNING: Shot {shot.shot_number} narration is {duration:.1f} s, longer than {limit:.1f} s. "
            f"Cut words in shot_list.json, delete audio/narration{shot.shot_number}.wav and rerun narrate.")


def run(project: Project, only_shot: int | None = None) -> None:
    for shot, call in zip(shots_to_make(project, only_shot), plan(project, only_shot)):
        audio_path = project.paths.narration(shot.shot_number)
        write_atomic(audio_path, synthesize(project, shot.narration))
        log_call(project.paths, call)
        print(f"  made {audio_path.name}")
    for shot in project.selected_shots(only_shot):  # check every file, new or old
        audio_path = project.paths.narration(shot.shot_number)
        if audio_path.exists():
            warning = too_long_warning(shot, audio_duration_seconds(audio_path))
            if warning:
                print(warning)
