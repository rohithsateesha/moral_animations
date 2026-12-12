"""Offline tests for stage planning, prompts, FFmpeg argument builders, SRT timing and --dry-run."""
import shutil
from pathlib import Path

import pytest

import config
from pipeline import animate, assemble, characters, keyframes, narrate, qa, run
from pipeline.localize import localize_project
from pipeline.models import load_project
from pipeline.paths import ProjectPaths

FIXTURE_PROJECT = Path(__file__).resolve().parent.parent / "projects" / "rani-red-apple"


@pytest.fixture
def project(tmp_path):
    shutil.copytree(FIXTURE_PROJECT, tmp_path / "demo")
    return load_project("demo", projects_root=tmp_path)


def test_plans_skip_existing_outputs(project):
    assert len(characters.plan(project)) == 2
    project.paths.character_sheet("rani").write_bytes(b"x")
    assert len(characters.plan(project)) == 1
    assert len(keyframes.plan(project)) == 5
    project.paths.keyframe(1).write_bytes(b"x")
    assert len(keyframes.plan(project)) == 4
    assert len(keyframes.plan(project, only_shot=3)) == 1
    assert len(animate.plan(project)) == 10
    project.paths.take(1, 1).write_bytes(b"x")
    assert len(animate.plan(project)) == 9
    assert len(narrate.plan(project)) == 5


def test_costs_match_spec(project):
    per_second = config.ANIMATION_USD_PER_SECOND * config.INR_PER_USD
    assert animate.plan(project, only_shot=1)[0].cost_inr == pytest.approx(6 * per_second)
    assert sum(c.cost_inr for c in animate.plan(project)) == pytest.approx(60 * per_second)


def test_keyframe_prompt_uses_scene_reference_after_shot_2(project):
    assert "Same meadow" not in keyframes.build_prompt(project, project.shot(2))
    assert "Same meadow" in keyframes.build_prompt(project, project.shot(3))
    assert project.settings.style_line in keyframes.build_prompt(project, project.shot(1))


def test_keyframe_missing_sheet_gives_clear_error(project):
    with pytest.raises(FileNotFoundError, match="characters stage"):
        keyframes.reference_images(project, project.shot(1))


def test_second_character_prompt_copies_first_style(project):
    thatha = project.settings.characters[1]
    assert "Same art style" in characters.build_prompt(thatha, "style", is_first_sheet=False)


def test_omni_prompt_keeps_illustration_style_and_silence(project, monkeypatch):
    monkeypatch.setattr(config, "ANIMATION_PROVIDER", "omni")
    prompt = animate.build_motion_prompt(project, project.shot(1))
    assert "watercolor" in prompt and "do not make it realistic" in prompt and "No speech" in prompt
    assert project.shot(1).motion in prompt


def test_omni_file_id_from_uri():
    from pipeline.omni import file_id_from_uri
    assert file_id_from_uri("https://x/v1beta/files/abc123:download?alt=media") == "abc123"


def test_animation_arguments(project):
    arguments = animate.build_arguments(project, project.shot(1), "https://x/img.png")
    assert arguments["duration"] == "6" and arguments["generate_audio"] is False
    assert project.shot(1).motion in arguments["prompt"]


def test_retake_numbers_next_free_take(project):
    project.paths.take(2, 1).write_bytes(b"x")
    project.paths.take(2, 2).write_bytes(b"x")
    assert animate.next_take_number(project, 2) == 3


def test_narration_too_long_warning(project):
    shot = project.shot(1)
    assert narrate.too_long_warning(shot, 4.9) is None
    assert "Shot 1 narration is 5.8 s" in narrate.too_long_warning(shot, 5.8)


def test_srt_timing(project):
    srt = assemble.build_srt(project.shot_list)
    assert "00:00:00,500 --> 00:00:06,000" in srt
    assert "00:00:06,000 --> 00:00:11,500" in srt   # shot 2 starts 0.5 s early because of the crossfade
    assert assemble.total_seconds(project.shot_list) == 28
    assert assemble.format_srt_time(3661.25) == "01:01:01,250"


def test_normalise_command():
    command = assemble.normalise_shot_command("clips/shot1.mp4", "audio/narration1.wav", 6, "out.mp4")
    joined = " ".join(command)
    assert "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,fps=30" in joined
    assert "adelay=500|500,apad" in joined and "-shortest" in command


def test_music_mix_command():
    joined = " ".join(assemble.mix_music_command("a.mp4", "m.mp3", 0.18, 30, "o.mp4"))
    assert "volume=0.18,afade=t=out:st=28:d=2" in joined
    assert "amix=inputs=2:duration=first:normalize=0" in joined


def test_crossfade_command_offsets():
    command = assemble.crossfade_command(["a.mp4", "b.mp4", "c.mp4"], [6, 6, 6], 0.5, "o.mp4")
    graph = command[command.index("-filter_complex") + 1]
    assert "[0:v][1:v]xfade=transition=fade:duration=0.5:offset=5.5[v1]" in graph
    assert "[v1][2:v]xfade=transition=fade:duration=0.5:offset=11.0[v2]" in graph
    assert "[0:a][1:a]acrossfade=d=0.5[a1]" in graph and "[a1][2:a]acrossfade=d=0.5[a2]" in graph
    assert "libx264" in command and "copy" not in command


def test_finish_command_uses_relative_captions_and_title_window():
    command = assemble.finish_command("in.mp4", "output/captions.srt", "output/work/title.txt",
                                      "Noto Sans", "output/work/fonts/a.ttf", "output/work/fonts", "o.mp4")
    video_filter = command[command.index("-vf") + 1]
    assert "subtitles=output/captions.srt" in video_filter
    assert "between(t,0,3)" in video_filter
    assert "fontfile=output/work/fonts/a.ttf" in video_filter and "fontsdir=output/work/fonts" in video_filter
    assert "C:" not in video_filter  # no drive letters anywhere


def test_assemble_stops_without_music(project):
    with pytest.raises(FileNotFoundError, match="missing"):
        assemble.check_inputs(project)
    for shot in project.shot_list.shots:
        project.paths.clip(shot.shot_number).write_bytes(b"x")
        project.paths.narration(shot.shot_number).write_bytes(b"x")
    with pytest.raises(FileNotFoundError, match="music"):
        assemble.check_inputs(project)


def test_qa_frame_to_shot_mapping(project):
    assert qa.frame_location(project, 1) == (1, 0)
    assert qa.frame_location(project, 4) == (2, 0)   # 6 s is the start of shot 2
    assert qa.frame_location(project, 5) == (2, 2)


def test_dry_run_makes_no_calls_and_prints_estimate(project, capsys, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("dry-run must not call any API")
    monkeypatch.setattr(characters, "generate_image", forbidden)
    run.run_stage(project, "characters", None, True, False, False)
    output = capsys.readouterr().out
    assert "character sheet for 'rani'" in output and "Estimated cost" in output


def test_run_asks_before_expensive_run(project):
    run.approve_checkpoint(project, "characters")
    run.approve_checkpoint(project, "keyframes")
    with pytest.raises(SystemExit, match="--yes"):
        run.run_stage(project, "animate", None, False, False, False)


def test_characters_stage_with_mocked_api(project, monkeypatch):
    calls = []
    monkeypatch.setattr(characters, "generate_image", lambda prompt, refs: calls.append((prompt, refs)) or b"png")
    characters.run(project)
    assert len(calls) == 2 and calls[0][1] == [] and len(calls[1][1]) == 1
    assert project.paths.character_sheet("thatha").exists()
    assert project.paths.cost_log_file.exists()
    characters.run(project)  # a second run does nothing
    assert len(calls) == 2


def test_localize_copies_visuals_but_not_audio(project, tmp_path, monkeypatch):
    monkeypatch.setattr("pipeline.localize.ProjectPaths", lambda name: ProjectPaths(name, tmp_path))
    project.paths.clip(1).write_bytes(b"clip")
    project.paths.narration(1).write_bytes(b"audio")
    target = localize_project("demo", "demo-kn", "kn-IN")
    assert (target.clips_dir / "shot1.mp4").exists()
    assert not (target.audio_dir / "narration1.wav").exists()
    assert '"kn-IN"' in target.settings_file.read_text(encoding="utf-8")


def test_normalise_with_clip_audio_mixes_bed_and_voice():
    command = assemble.normalise_shot_command("c.mp4", "n.wav", 6, "o.mp4", clip_audio_volume=1.0)
    graph = command[command.index("-filter_complex") + 1]
    assert "[0:a]loudnorm" in graph and "adelay=500|500" in graph and "amix=inputs=2" in graph
    assert "-shortest" not in command and command[command.index("-t") + 1] == "6"


def test_captions_can_be_left_out_of_the_video():
    with_captions = assemble.finish_command("i.mp4", "c.srt", "t.txt", "F", "f.ttf", "d", "o.mp4")
    without = assemble.finish_command("i.mp4", "c.srt", "t.txt", "F", "f.ttf", "d", "o.mp4", burn_captions=False)
    assert "subtitles=" in " ".join(with_captions) and "subtitles=" not in " ".join(without)
    assert "drawtext" in " ".join(without)  # the title stays


def test_music_not_required_when_using_clip_audio(project):
    for shot in project.shot_list.shots:
        project.paths.clip(shot.shot_number).write_bytes(b"x")
        project.paths.narration(shot.shot_number).write_bytes(b"x")
    project.settings.use_clip_audio = True
    assemble.check_inputs(project)  # does not raise without music.mp3
