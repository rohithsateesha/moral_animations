# Moral Animations

A small Python command-line pipeline that turns a short story into a finished animated moral-story video for children aged 3 to 5. Built as a 30-second prototype ("Rani and the Red Apple", then "ಬಾಯಾರಿದ ಕಾಗೆ", a Kannada Thirsty Crow) and designed to grow to longer videos and other Indian languages without a rewrite.

Nothing is published automatically. A human approves the output at each checkpoint.

## How it works

```text
shot_list.json   (written by you or by Claude, validated by the code)
  -> characters   Gemini Nano Banana draws character sheets      -> you approve
  -> keyframes    Nano Banana draws one still per shot           -> you approve
  -> animate      Gemini Omni turns each still into a clip       -> you pick a take per shot
  -> narrate      Sarvam Bulbul voices each shot's line
  -> assemble     FFmpeg joins clips, voice, sound, title, crossfades
  -> qa           extracts sample frames for review
```

**The files are the state.** There is no database. If an output file exists, its stage skips it. Delete one keyframe, rerun the stage, and only that keyframe is remade.

## Setup

You need Python 3.12+, [uv](https://docs.astral.sh/uv/), and [FFmpeg](https://ffmpeg.org/) on your PATH (Windows: `winget install Gyan.FFmpeg`).

```bash
uv sync
cp .env.example .env     # then fill in the three keys
```

`.env` keys: `GEMINI_API_KEY` (images and animation, needs a billing-enabled project: the free tier has no image quota), `SARVAM_API_KEY` (narration), `FAL_KEY` (only if you switch animation to Kling). No Anthropic key is needed.

## Usage

```bash
uv run pytest                                              # offline tests, no API calls
uv run python -m pipeline.run status  thirsty-crow-kn      # what exists, checkpoints, spend
uv run python -m pipeline.run stage   thirsty-crow-kn characters --dry-run   # show calls and cost, make none
uv run python -m pipeline.run stage   thirsty-crow-kn characters
uv run python -m pipeline.run approve thirsty-crow-kn characters
uv run python -m pipeline.run stage   thirsty-crow-kn keyframes
uv run python -m pipeline.run approve thirsty-crow-kn keyframes
uv run python -m pipeline.run stage   thirsty-crow-kn animate [--shot 3]
uv run python -m pipeline.run pick    thirsty-crow-kn 3 1  # copy takes/shot3_take1.mp4 to clips/
uv run python -m pipeline.run retake  thirsty-crow-kn 3 --motion "new motion text"
uv run python -m pipeline.run stage   thirsty-crow-kn narrate
uv run python -m pipeline.run stage   thirsty-crow-kn assemble
uv run python -m pipeline.run localize thirsty-crow-kn --language hi-IN --new-project thirsty-crow-hi
```

`next <project>` runs every stage it can and stops at the next checkpoint. On Windows, if `uv` is not on PATH, use `python -m uv` instead.

## Cost and safety

- Every API call is logged to `projects/<name>/cost_log.csv`.
- `PROJECT_BUDGET_INR` (default 2000) caps total spend. Go over it only with `--allow-over-budget`.
- Any single run estimated above 300 rupees needs `--yes`. Use `--dry-run` first to see the estimate.
- Image and video calls are not retried automatically, because a retried slow call can be billed twice.
- Rough cost of a 30-second video (5 shots, 720p): about 230 rupees with no retakes. Roughly 90% of that is animation.

## Project layout

```text
config.py            model IDs, prices, budget, defaults (change a vendor in one line)
pipeline/            the code: one module per stage, plus models, paths, costs, run (CLI)
projects/<name>/     one folder per video: project.json, shot_list.json, brief.txt, and the generated files
scripts/             helpers, e.g. voice_samples.py to audition narrator voices
tests/               offline tests, all API calls mocked
docs/PROJECT_GUIDE.md   a detailed walkthrough of every file
```

Generated media (keyframes, takes, clips, narration, final video) is git-ignored.

## Making a new video

1. Create `projects/<name>/` with a `project.json` (style, characters, language, voice) and a `shot_list.json` (shots, motion, narration). Narration is limited to 2 words per second of shot.
2. Run the stages above in order, approving at each checkpoint.
3. Narration in an Indian language should be checked by a native speaker before it is voiced.

## Notes

- Animation uses Gemini Omni (`gemini-omni-1.2-flash`). It always generates audio and has no negative-prompt option, so the prompt asks for no speech or text, and the clips' own sound can be used as a quiet background bed (`use_clip_audio` in `project.json`).
- Captions are always written to `output/captions.srt`. Burning them into the video is optional (`burn_captions`).
- Shots are joined with a 0.5 second dissolve, so a 5-shot video of 6 second shots is 28 seconds long.
- Kling on fal.ai is still supported: set `ANIMATION_PROVIDER = "kling"` and the matching model in `config.py`.
- Out of scope for v1: music generation through an API, lip sync, on-screen dialogue, automatic upload or publishing.

See `CLAUDE.md` for the original build spec and `docs/PROJECT_GUIDE.md` for a file-by-file explanation.
