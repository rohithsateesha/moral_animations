"""One function that asks Nano Banana for an image. Used by characters.py and keyframes.py."""
import base64
import os
from pathlib import Path

from google import genai

import config


def load_reference(image_path: Path) -> dict:
    return {"type": "image", "mime_type": "image/png",
            "data": base64.b64encode(image_path.read_bytes()).decode("utf-8")}


def generate_image(prompt: str, reference_images: list[Path]) -> bytes:
    """Return PNG bytes for `prompt`, using the reference images as visual guides.

    No automatic retries: a slow image that is retried is billed twice. If it fails, rerun the stage.
    """
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options={
        "api_version": "v1beta",
        "timeout": config.IMAGE_TIMEOUT_SECONDS * 1000,
        "retry_options": {"attempts": 1},
    })
    interaction = client.interactions.create(
        model=config.IMAGE_MODEL,
        input=[{"type": "text", "text": prompt}, *[load_reference(path) for path in reference_images]],
        response_format={"type": "image", "aspect_ratio": config.IMAGE_ASPECT_RATIO,
                         "image_size": config.IMAGE_SIZE},
    )
    return base64.b64decode(interaction.output_image.data)
