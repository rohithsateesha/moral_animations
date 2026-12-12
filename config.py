"""Every model ID, price and default in one place. Swap a vendor by changing a line here."""

# --- Model IDs ---
IMAGE_MODEL = "gemini-nano-banana-3"  # checked 2026-12-12 (Google docs: latest; same ~$0.05 per 2K image as 2.1)
ANIMATION_PROVIDER = "omni"                      # "omni" (Gemini Omni) or "kling" (fal.ai)
ANIMATION_MODEL = "gemini-omni-1.2-flash"        # for "kling" use "fal-ai/kling-video/v3/pro/image-to-video"
ANIMATION_RESOLUTION = "720p"                    # omni only: 720p about $0.07/s, 1080p $0.104/s
VIDEO_TIMEOUT_SECONDS = 600
SPEECH_MODEL = "bulbul:v4-flash"  # CLAUDE.md says v3; v4-flash has the Kannada narration voices

# --- Prices (taken from CLAUDE.md on 2026-12-12; re-verify on the vendor pricing pages in M1) ---
INR_PER_USD = 95
ANIMATION_USD_PER_SECOND = 0.07    # Gemini Omni 1.2 Flash 720p (docs via subagent, 2026-12-12; kling was 0.112)
IMAGE_USD_PER_IMAGE = 0.05         # Nano Banana, 2K
SPEECH_INR_PER_10K_CHARS = 20      # Sarvam Bulbul v4-flash pay-as-you-go (v3 was 30), sarvam.ai/api-pricing 2026-12-12

# --- Budget ---
PROJECT_BUDGET_INR = 2000
ASK_BEFORE_RUN_INR = 300           # any single run above this needs a human OK

# --- Defaults ---
MAX_WORDS_PER_SECOND = 2
MAX_PARALLEL_ANIMATION_JOBS = 2  # new fal accounts allow 2 concurrent requests
IMAGE_ASPECT_RATIO = "16:9"
IMAGE_SIZE = "2K"
IMAGE_TIMEOUT_SECONDS = 300
NARRATION_SAMPLE_RATE = 48000
NARRATION_START_DELAY_SECONDS = 0.5
CROSSFADE_SECONDS = 0.5  # dissolve between shots; total length = sum of shots - (shots - 1) * this
OUTPUT_WIDTH, OUTPUT_HEIGHT, OUTPUT_FPS = 1920, 1080, 30
NETWORK_RETRY_ATTEMPTS = 3

# Omni has no negative-prompt or audio-off setting, so the prompt carries these instructions.
OMNI_STYLE_PREFIX = ("Animate this illustration. Keep the exact flat 2D watercolor storybook style and colours; "
                     "do not make it realistic, 3D or photographic. Keep the same background, every object in the same position, "
                     "and the same clothes on the character. ")
OMNI_PROMPT_SUFFIX = " No speech, no dialogue, no music, no text on screen. Nothing scary."
