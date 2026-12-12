"""Make short Kannada voice samples so you can listen and pick a narrator. Costs well under Rs 1 per voice.

Run:  PYTHONPATH=. uv run python scripts/voice_samples.py thirsty-crow-kn
Samples are saved to projects/<name>/audio/samples/<model>_<voice>.wav. Then set narrator_voice in project.json.
Note: the Kannada-specific personas (…_kn_narration) may only work on bulbul:v4-flash, so they are tried there.
"""
import base64
import sys
from pathlib import Path

from dotenv import load_dotenv
from sarvamai import SarvamAI

import os
from pipeline.models import load_project

# (model, speaker). Plain names are v3 voices; *_kn_* personas are tried on v4-flash.
CANDIDATES = [
    ("bulbul:v3", "ritu"), ("bulbul:v3", "kavya"), ("bulbul:v3", "kavitha"),
    ("bulbul:v4-flash", "suchitra_kn_narration"), ("bulbul:v4-flash", "chaitra_kn_narration"),
]


def main(project_name: str) -> None:
    load_dotenv(Path(".env").resolve())
    project = load_project(project_name)
    text = project.shot(1).narration
    client = SarvamAI(api_subscription_key=os.environ["SARVAM_API_KEY"])
    sample_dir = project.paths.audio_dir / "samples"
    sample_dir.mkdir(exist_ok=True)
    for model, speaker in CANDIDATES:
        try:
            response = client.text_to_speech.convert(
                text=text, language_code=project.settings.language_code, model=model, speaker=speaker,
                pace=project.settings.narration_pace, speech_sample_rate=48000)
        except Exception as error:  # a wrong model/voice pair is rejected without charge; just report it
            print(f"{model} / {speaker}: failed ({str(error)[:120]})")
            continue
        out = sample_dir / f"{model.replace(':', '-')}_{speaker}.wav"
        out.write_bytes(base64.b64decode(response.audios[0]))
        print(f"{model} / {speaker}: saved {out}")


if __name__ == "__main__":
    main(sys.argv[1])
