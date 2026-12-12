# Moral Video Pipeline: Build Spec

You are building a small Python command-line pipeline that turns a short story brief into a finished animated moral-story video for children aged 3 to 5. The first target is a **30-second prototype, "Rani and the Red Apple"** (5 shots of 6 seconds). The same code must later make 3-minute videos (about 30 shots) and versions in Indian languages without being rewritten.

Read this whole file before writing code. Build in the milestone order at the end. Stop and show me the result after each milestone.

---

## 1. Context

- I'm testing a business that sells short animated moral stories and rhymes to edtech apps, preschools and publishers in India, mostly in regional languages.
- The prototype exists to show buyers the quality and to measure the real cost and number of retries per shot.
- The audience is small children. **Nothing reaches the final video without a human checkpoint.** Never upload or publish anything automatically.
- I'm a software engineer. I want simple, readable code with descriptive variable names, type hints and small functions. No clever abstractions, no frameworks the job doesn't need.

## 2. How to work

1. **Check the current docs before writing each API client.** SDKs change often. The code notes in section 7 are a starting point, not the truth. Use the doc links in section 13, and if a parameter name differs, follow the docs and tell me.
2. **Test every stage on one shot before running it on all five.** Real API calls cost money.
3. **Never hardcode API keys.** Read them from `.env` with python-dotenv. Commit a `.env.example`, never `.env`.
4. **Ask before any run that would cost more than ₹300**, and show the estimate first (see `--dry-run`).
5. Keep the whole pipeline under about 600 lines, excluding tests. If it's growing past that, stop and tell me why.
6. After each milestone, tell me: what works, what you couldn't verify, and the real cost of any API calls you made.

## 3. What the pipeline does

```text
brief.txt
  └─ 1. script      Claude writes shot_list.json             → CHECKPOINT: approve script
  └─ 2. characters  Nano Banana makes character sheets       → CHECKPOINT: approve characters
  └─ 3. keyframes   Nano Banana makes 1 still per shot       → CHECKPOINT: approve keyframes
  └─ 4. animate     Kling (via fal.ai) turns stills into clips, N takes per shot
                                                             → CHECKPOINT: pick one take per shot
  └─ 5. narrate     Sarvam Bulbul v3 voices each shot's line
  └─ 6. assemble    FFmpeg joins clips + narration + music + captions + title
  └─ 7. qa          Claude checks sampled frames, writes qa_report.md
                                                             → CHECKPOINT: I watch the final video
```

Each stage reads files from the project folder and writes files back. **The files are the state.** If an output file exists, the stage skips it. Deleting one keyframe and rerunning remakes only that keyframe.

## 4. Tech stack

| Purpose | Tool | Notes |
| --- | --- | --- |
| Language and packages | Python 3.12+, `uv` | `uv init`, `uv add ...` |
| Script, shot list, frame checks | Anthropic API, model `claude-sonnet-5-5` | `anthropic` package |
| Character sheets and keyframes | Google Gemini API, Nano Banana image model | `google-genai` package. A paid key gives images with no visible watermark |
| Animation | Kling 3.0 Pro image-to-video on fal.ai | `fal-client` package |
| Narration | Sarvam AI, model `bulbul:v3` | `sarvamai` package |
| Music | A supplied `music.mp3` file for v1 | I make it in the ElevenLabs web app. Don't call a music API in v1 |
| Assembly | FFmpeg, called with `subprocess` | Must be on PATH |
| Validation | `pydantic` | Shot list schema |
| Retries | `tenacity` | Network errors only |
| Config | `python-dotenv` | `.env` |
| Tests | `pytest` | Mock all API calls |

Keep every model ID and price in `config.py`, so a vendor can be swapped by changing one line.

## 5. Project layout

```text
moral-videos-pipeline/
├── CLAUDE.md                     # this file
├── .env.example                  # ANTHROPIC_API_KEY, GEMINI_API_KEY, FAL_KEY, SARVAM_API_KEY
├── .gitignore                    # .env, projects/*/keyframes, clips, audio, output, frames
├── pyproject.toml
├── config.py                     # model IDs, prices, defaults, budget cap
├── pipeline/
│   ├── models.py                 # Pydantic models
│   ├── paths.py                  # every file path for a project, in one place
│   ├── costs.py                  # cost estimates, cost_log.csv, budget check
│   ├── script.py                 # stage 1
│   ├── characters.py             # stage 2
│   ├── keyframes.py              # stage 3
│   ├── animate.py                # stage 4
│   ├── narrate.py                # stage 5
│   ├── assemble.py               # stage 6
│   ├── qa.py                     # stage 7
│   └── run.py                    # CLI
├── projects/
│   └── rani-red-apple/
│       ├── project.json          # style line, characters, language, voice (section 6)
│       ├── brief.txt
│       ├── shot_list.json        # stage 1 output, or the fixture in section 11
│       ├── characters/           # rani_sheet.png, thatha_sheet.png (+ .prompt.txt)
│       ├── keyframes/            # shot1.png ... (+ .prompt.txt)
│       ├── takes/                # shot1_take1.mp4, shot1_take2.mp4 ...
│       ├── clips/                # shot1.mp4 ... (the picked takes)
│       ├── audio/                # narration1.wav ..., music.mp3 (supplied)
│       ├── output/               # final.mp4, captions.srt
│       ├── frames/               # QA samples
│       ├── qa_report.md
│       ├── cost_log.csv
│       └── checkpoints/          # empty marker files: script_ok, characters_ok, keyframes_ok
└── tests/
```

## 6. Data models

```python
from pydantic import BaseModel, Field

class Character(BaseModel):
    character_id: str                      # "rani" -> characters/rani_sheet.png
    description: str                       # fixed text, pasted into every prompt

class ProjectSettings(BaseModel):
    title: str
    language_code: str = "en-IN"           # "kn-IN", "hi-IN", "ta-IN" ...
    narrator_voice: str                    # a Bulbul v3 speaker; one per series, never changed
    narration_pace: float = 0.9
    style_line: str                        # pasted into every image prompt
    motion_suffix: str                     # appended to every motion prompt
    negative_prompt: str
    characters: list[Character]
    scene_reference_shot: int | None = 2   # keyframe reused as background reference for later shots
    takes_per_shot: int = 2
    music_volume: float = 0.18

class Shot(BaseModel):
    shot_number: int
    seconds: int = Field(ge=3, le=15)      # Kling accepts 3 to 15 seconds
    character_ids: list[str]
    visual: str                            # the still: who, where, pose, light
    motion: str                            # what moves, one simple action
    narration: str                         # what the narrator says during this shot

class ShotList(BaseModel):
    title: str
    moral: str
    shots: list[Shot]
```

**Validation rules** (add checks with clear error messages):
- Narration has at most 2 words per second of its shot.
- Every `character_ids` entry exists in `ProjectSettings.characters`.
- Shot numbers run 1, 2, 3... with no gaps.

## 7. Stages in detail

### Stage 1: script (`script.py`)
- Input: `brief.txt`, `project.json`. Output: `shot_list.json`.
- Call Claude with a system prompt containing the house rules: ages 3 to 5, one simple action per shot, the narrator speaks and characters don't, nothing scary, at most 2 words per second, narration written in the target language's own script (never romanised).
- Parse the result into `ShotList`. If parsing fails, send the error back once and ask for a fix. Use structured outputs if the current SDK supports it.
- If `shot_list.json` already exists (as with the fixture in section 11), skip this stage.

### Stage 2: characters (`characters.py`)
- For each character without a sheet: generate a reference sheet (front, side and back views, plus three expressions, on a plain white background) from `description` + `style_line`.
- For the second and later characters, attach the first character's sheet and say "same art style as the attached image".
- Save `characters/<id>_sheet.png` and the exact prompt as `<id>_sheet.prompt.txt`.
- If I put my own sheet file in the folder, use it as it is.

### Stage 3: keyframes (`keyframes.py`)
- Runs only if `checkpoints/characters_ok` exists.
- For each shot: attach the sheets of `character_ids`. For shots after `scene_reference_shot`, also attach that shot's keyframe and add "same meadow and background as the attached scene".
- Prompt template:
  ```text
  Using the attached character references exactly (same colours, clothes, ears and proportions), draw this scene:
  {shot.visual}
  Wide 16:9 frame, characters fully visible in the middle third, simple uncluttered background, calm starting pose.
  {style_line}
  ```
- 16:9 aspect ratio, 2K size. Save `keyframes/shot{n}.png` and `shot{n}.prompt.txt`.
- Reference sketch (verify against the current Gemini docs):
  ```python
  interaction = gemini_client.interactions.create(
      model=config.IMAGE_MODEL,                        # Nano Banana, e.g. "gemini-nano-banana-2.1"
      input=[{"type": "text", "text": prompt}, *reference_images],
      response_format={"type": "image", "aspect_ratio": "16:9", "image_size": "2K"},
  )
  ```

### Stage 4: animate (`animate.py`)
- Runs only if `checkpoints/keyframes_ok` exists.
- For each shot, make `takes_per_shot` takes, saved as `takes/shot{n}_take{k}.mp4`. Run up to 4 jobs in parallel with `ThreadPoolExecutor`.
- Arguments: start image = the keyframe (upload with `fal_client.upload_file`), prompt = `shot.motion + " " + motion_suffix`, duration = `str(shot.seconds)`, audio **off**, negative prompt from settings.
- Reference sketch (verify against the fal.ai model page):
  ```python
  result = fal_client.subscribe(config.ANIMATION_MODEL, arguments={
      "start_image_url": keyframe_url,
      "prompt": motion_prompt,
      "duration": str(shot.seconds),
      "generate_audio": False,
      "negative_prompt": settings.negative_prompt,
  })
  video_url = result["video"]["url"]
  ```
- CLI `pick` command: `run.py pick rani-red-apple 3 2` copies `takes/shot3_take2.mp4` to `clips/shot3.mp4`.
- CLI `retake` command: `run.py retake rani-red-apple 3 --motion "new motion text"` makes one more take for that shot, optionally with a changed motion prompt (saved back into `shot_list.json`).

### Stage 5: narrate (`narrate.py`)
- One Sarvam call per shot: text = `shot.narration`, language = `language_code`, model `bulbul:v3`, speaker = `narrator_voice`, pace = `narration_pace`, 48 kHz. Save `audio/narration{n}.wav`.
- Measure each file's duration with `ffprobe`. **Warn** if it's longer than `shot.seconds - 1.0`, and suggest cutting words.
- Reference sketch (verify the parameter names in the Sarvam docs):
  ```python
  audio = sarvam_client.text_to_speech.convert(
      text=shot.narration, language_code=settings.language_code, model="bulbul:v3",
      speaker=settings.narrator_voice, pace=settings.narration_pace, speech_sample_rate=48000,
  )
  ```

### Stage 6: assemble (`assemble.py`)
- Needs all `clips/shot{n}.mp4`, all narration files, and `audio/music.mp3`. If music is missing, stop with a clear message.
- Steps:
  1. Normalise each clip to 1920×1080, 30 fps, H.264: `scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,fps=30`.
  2. Put the narration under each clip, starting 0.5 s in, padded so the clip keeps its length: `adelay=500|500,apad` with `-shortest`.
  3. Concatenate the shots (re-encode, don't use stream copy).
  4. Mix in music at `music_volume`, with a 2-second fade-out at the end: `volume=...,afade=t=out:st={total-2}:d=2`, and `amix=inputs=2:duration=first:normalize=0`.
  5. Write `output/captions.srt` from the shot list (each line starts 0.5 s into its shot) and burn it in with the `subtitles` filter. Pick the font from the language: Noto Sans for English, Noto Sans Kannada for `kn-IN`, Noto Sans Devanagari for `hi-IN`. If the font isn't installed, say which one.
  6. Draw the title over the first 3 seconds with `drawtext` (`enable='between(t,0,3)'`).
- Output: `output/final.mp4` (H.264, AAC, 1080p).
- Hard cuts between shots are fine for v1. Cross-fades are a later nice-to-have.
- Keep each FFmpeg command in its own small function that **returns the argument list**, so tests can check it without running FFmpeg.
- On Windows, pass the captions path relative to the working directory, because the subtitles filter breaks on drive letters.

### Stage 7: qa (`qa.py`)
- Extract one frame every 2 seconds at 960 px wide into `frames/`.
- Send them to Claude, about 20 per call, with the character descriptions. Ask for the frame numbers showing: extra limbs, melted or changing faces, a character that doesn't match its description, garbled text, a visible watermark, or anything a small child could find scary.
- Write `qa_report.md` that maps each flagged frame back to its shot number and time.
- This narrows down my review. It never replaces it.

## 8. CLI (`run.py`)

```bash
uv run python -m pipeline.run status  rani-red-apple                # stages done, checkpoints, spend so far
uv run python -m pipeline.run next    rani-red-apple [--dry-run]    # run every stage it can, stop at the next checkpoint
uv run python -m pipeline.run stage   rani-red-apple keyframes [--shot 3] [--dry-run]
uv run python -m pipeline.run approve rani-red-apple characters     # creates checkpoints/characters_ok
uv run python -m pipeline.run pick    rani-red-apple 3 2
uv run python -m pipeline.run retake  rani-red-apple 3 [--motion "..."]
uv run python -m pipeline.run localize rani-red-apple --language kn-IN --new-project rani-red-apple-kn
```

- `--dry-run` lists every API call it would make, with its estimated cost, and makes none of them.
- `localize` copies the project, reusing characters, keyframes and clips. It translates the narration with Claude (into the target script, keeping the 2-words-per-second rule), clears the audio and output, and stops for me to approve the translation.
- Use `argparse`. No CLI framework needed.

## 9. Costs, logging and budget

- `cost_log.csv` gets one line per API call: timestamp, stage, shot, take, model, units (tokens, images, seconds or characters), estimated cost in ₹.
- `config.py` holds the prices. Verify them on the pricing pages and put the date you checked in a comment:

| Item | Price used for estimates | Converted at |
| --- | --- | --- |
| Kling 3.0 Pro on fal.ai, audio off | $0.112 per second | ₹95 per $ |
| Nano Banana image, 2K | about $0.05 per image | ₹95 per $ |
| Sarvam Bulbul v3 | ₹30 per 10,000 characters | — |
| Claude Sonnet 5.5 | from Anthropic's pricing page, per million tokens | ₹95 per $ |

- `PROJECT_BUDGET_INR = 2000` in config. Before any stage, estimate its cost. If spend so far plus the estimate goes over the budget, stop and ask for `--allow-over-budget`.
- Expected cost of the full prototype: about ₹1,000 to ₹1,200, mostly animation (5 shots × 6 s × 2 takes = 60 seconds of Kling).

## 10. Reliability rules

- Every stage is idempotent and skips outputs that already exist.
- Retry network errors and HTTP 429/5xx up to 3 times with exponential backoff (tenacity). Don't retry a successful call because the output looks bad. Judging quality is my job at the checkpoints.
- Save the exact prompt next to every generated image and clip.
- Write a file under a temporary name and rename it when done, so a crash never leaves a half-written file that later runs would skip.
- Errors name the shot, the stage and the next step ("Shot 3 narration is 5.8 s, longer than 5.0 s. Cut words in shot_list.json and rerun narrate.").

## 11. Prototype content (fixtures)

Create these files for the `rani-red-apple` project, so the first run can skip stage 1.

**`project.json`**

```json
{
  "title": "Rani and the Red Apple",
  "language_code": "en-IN",
  "narrator_voice": "<pick a warm female Bulbul v3 voice from the Sarvam docs>",
  "narration_pace": 0.9,
  "style_line": "Soft 2D storybook illustration, gentle watercolor textures, warm pastel colors, simple rounded shapes, soft lighting, friendly for young children. No text, no letters, no logos.",
  "motion_suffix": "Gentle, slow storybook animation. Characters keep exactly the same look throughout. Mouths closed.",
  "negative_prompt": "blur, distortion, extra limbs, morphing, flickering, text, watermark, talking mouth, scary",
  "characters": [
    {"character_id": "rani", "description": "Rani: a small white rabbit girl with one floppy left ear and one upright right ear, big round brown eyes, a pink nose, and a blue knitted scarf."},
    {"character_id": "thatha", "description": "Tortoise Thatha: a kind old tortoise with a green patterned shell, round wire glasses, a short white beard, and a small wooden walking stick."}
  ],
  "scene_reference_shot": 2,
  "takes_per_shot": 2,
  "music_volume": 0.18
}
```

**`shot_list.json`**

```json
{
  "title": "Rani and the Red Apple",
  "moral": "Honesty: return what isn't yours.",
  "shots": [
    {"shot_number": 1, "seconds": 6, "character_ids": ["rani"],
     "visual": "Rani hopping out of a small burrow onto a green meadow at sunrise, a big oak tree in the distance, little flowers in the grass",
     "motion": "Rani hops slowly forward out of the burrow onto the grass, ears bouncing gently. The camera slowly follows her. Flowers sway in a light breeze.",
     "narration": "This is Rani the rabbit. She loves sunny mornings."},
    {"shot_number": 2, "seconds": 6, "character_ids": ["rani"],
     "visual": "Rani standing under the big oak tree, looking with wide surprised eyes at a shiny red apple on the grass in front of her",
     "motion": "Rani leans toward the apple, her eyes widen and her ears perk up. Slow camera push-in toward her face.",
     "narration": "Under the big tree, Rani found a shiny red apple."},
    {"shot_number": 3, "seconds": 6, "character_ids": ["thatha"],
     "visual": "Tortoise Thatha walking slowly across the meadow with his stick, looking sad and searching the grass",
     "motion": "Tortoise Thatha walks slowly with his stick, turning his head left and right sadly. The camera stays still.",
     "narration": "But Tortoise Thatha was sad. He had lost his apple."},
    {"shot_number": 4, "seconds": 6, "character_ids": ["rani", "thatha"],
     "visual": "Rani holding a red apple out with both paws toward Tortoise Thatha under the oak tree. Thatha looks up at her, surprised",
     "motion": "Rani steps forward and holds the apple out toward Tortoise Thatha. He slowly looks up at her. The camera stays still.",
     "narration": "Rani hopped over and asked, 'Is this yours?'"},
    {"shot_number": 5, "seconds": 6, "character_ids": ["rani", "thatha"],
     "visual": "Rani and Tortoise Thatha sitting side by side under the oak tree in golden evening light, both smiling, the red apple between them",
     "motion": "Tortoise Thatha smiles and nods slowly. Rani smiles and wiggles her nose. Slow camera pull-back, warm light.",
     "narration": "'Thank you, Rani!' Being honest makes everyone happy."}
  ]
}
```

**`brief.txt`** (used only if `shot_list.json` is deleted):

```text
30-second animated moral story for children aged 3 to 5. Moral: honesty.
Characters: Rani the rabbit and Tortoise Thatha. Setting: a simple Indian countryside meadow.
5 shots of 6 seconds. Narrator only, no character dialogue on screen.
```

## 12. Milestones and acceptance

| # | Milestone | Done when |
| --- | --- | --- |
| M0 | Setup | `uv run pytest` passes. `run.py status` works on the fixture project. `.env.example` and `.gitignore` exist. `ffmpeg -version` is checked at startup with a clear error if it's missing |
| M1 | One shot, end to end | Shot 1 goes through characters → keyframe → 1 take → narration. Each step's real cost is logged. I approve each checkpoint by hand |
| M2 | All 5 shots | `next` runs to each checkpoint. `pick` and `retake` work. The parallel animation finishes all takes |
| M3 | Assembly | `output/final.mp4` is 30 s ± 1 s at 1920×1080, with narration starting 0.5 s into each shot, music under it, burned-in captions and the title |
| M4 | QA | `qa_report.md` lists flagged frames by shot and time |
| M5 | Second language | `localize --language kn-IN` gives a Kannada video that reuses every clip, with no new image or animation calls in the cost log |

**Tests** (no network): validation rules in section 6, SRT timing, each FFmpeg argument builder, the skip-if-exists logic, the budget check, and `--dry-run` output. Mock every API client.

## 13. Reference docs (check before coding each client)

- Anthropic Messages API and structured outputs: https://docs.claude.com
- Gemini image generation (Nano Banana): https://ai.google.dev/gemini-api/docs/image-generation
- Kling 3.0 Pro image-to-video on fal.ai: https://fal.ai/models/fal-ai/kling-video/v3/pro/image-to-video/llms.txt
- Sarvam Bulbul text-to-speech: https://docs.sarvam.ai/api/getting-started/models/bulbul.md
- Sarvam pricing: https://sarvam.ai/api-pricing
- FFmpeg filters (subtitles, drawtext, amix, afade, adelay): https://ffmpeg.org/ffmpeg-filters.html

## 14. Out of scope for v1

- Music generation through an API (I supply `music.mp3`)
- Cross-fade transitions, lip sync, characters talking on screen
- A web review page (later: a small Streamlit app for approvals)
- YouTube upload, job queues, cloud servers, open-weight models on rented GPUs
