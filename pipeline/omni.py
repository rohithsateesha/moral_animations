"""Animation with Gemini Omni (image to video). Used by animate.py when ANIMATION_PROVIDER = "omni"."""
import os
import time
from pathlib import Path

from google import genai

import config
from pipeline.images import load_reference

POLL_SECONDS = 5


def file_id_from_uri(uri: str) -> str:
    """'.../v1beta/files/abc123:download?alt=media' -> 'abc123'."""
    return uri.split("/")[-1].split(":")[0].split("?")[0]


def generate_clip(prompt: str, keyframe: Path, seconds: int) -> bytes:
    """Return MP4 bytes. No automatic retries: a retried slow call would be billed twice."""
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options={
        "api_version": "v1beta",
        "timeout": config.VIDEO_TIMEOUT_SECONDS * 1000,
        "retry_options": {"attempts": 1},
    })
    interaction = client.interactions.create(
        model=config.ANIMATION_MODEL,
        input=[load_reference(keyframe), {"type": "text", "text": prompt}],
        response_format={"type": "video", "aspect_ratio": "16:9", "resolution": config.ANIMATION_RESOLUTION,
                         "duration": f"{seconds}s", "delivery": "uri"},
    )
    video = interaction.output_video
    file_id = file_id_from_uri(video.uri)
    while True:  # wait until Google has finished processing the file
        state = client.files.get(name=f"files/{file_id}").state.name
        if state == "ACTIVE":
            break
        if state == "FAILED":
            raise RuntimeError("Omni video generation failed on Google's side.")
        time.sleep(POLL_SECONDS)
    return client.files.download(file=video.uri)
