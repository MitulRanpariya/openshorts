"""Content categories, job caption choices, voice focus and the finishing grade."""
import asyncio
import re

import numpy as np
import pytest

import clip_categories as cc
import subtitles
import voice_focus


# --- categories --------------------------------------------------------------

def test_every_category_is_complete():
    hook_styles = __import__("hooks").HOOK_STYLES
    for key, p in cc.CATEGORIES.items():
        assert p["label"] and p["icon"] and p["blurb"], key
        if key == "auto":
            continue
        lo, hi = p["seconds"]
        assert 5 <= lo < hi <= 180, key
        assert p["caption_preset"] in subtitles.CAPTION_PRESETS, key
        assert p["hook_style"] in hook_styles, key
        assert p["audio"] in ("voice", "ambient", "music"), key
        assert p["endings"] in ("sentence", "action"), key
        for field in ("hunt", "hook", "ending", "avoid"):
            assert p[field], (key, field)
        assert set(p["weights"]) == set(__import__("clip_selection").SCORE_DIMENSIONS), key
        assert abs(sum(p["weights"].values()) - 1.0) < 0.01, key


def test_auto_changes_nothing():
    assert cc.job_env("auto") == {}
    assert cc.job_env(None) == {}
    assert cc.job_env("no-such-genre") == {}
    assert cc.brief("auto") == ""
    assert cc.score_weights("auto") is None


def test_gaming_tunes_the_whole_job():
    env = cc.job_env("gaming")
    assert env["CLIP_CATEGORY"] == "gaming"
    assert env["AUDIO_PROFILE"] == "ambient"
    assert env["VOICE_FOCUS"] == "off"          # game sound is not a music bed
    assert env["CLIP_REFINE"] == "0"            # an action payoff, not a sentence end
    assert (env["CLIP_MIN_SECONDS"], env["CLIP_MAX_SECONDS"]) == ("15", "40")
    assert env["AUTO_CAPTION_PRESET"] == "neon"
    assert env["AUTO_CAPTION_SCALE"] == "85"
    assert "PUNCH_IN" not in env


def test_user_choices_beat_the_category():
    env = cc.job_env("podcast", explicit={"clip_seconds", "hook_style", "caption_preset", "layout"})
    for key in ("CLIP_MIN_SECONDS", "CLIP_MAX_SECONDS", "AUTO_HOOK_STYLE",
                "AUTO_CAPTION_PRESET", "PUNCH_IN"):
        assert key not in env, key
    assert env["AUDIO_PROFILE"] == "voice"


def test_brief_names_the_genre_and_reads_the_env(monkeypatch):
    text = cc.brief("comedy")
    assert "Comedy" in text and "laugh" in text and "20-50 seconds" in text
    monkeypatch.setenv("CLIP_CATEGORY", "sports")
    assert "Sports" in cc.brief()
    assert cc.score_weights()["payoff"] == cc.CATEGORIES["sports"]["weights"]["payoff"]


def test_category_weights_change_the_ranking(monkeypatch):
    from clip_selection import apply_score_breakdown
    dims = {"hook": 10, "stands_alone": 4, "payoff": 10, "value": 1, "emotion": 9, "ending": 3}
    monkeypatch.setenv("CLIP_CATEGORY", "gaming")
    gaming = apply_score_breakdown({"predicted_score": 70, **dims})["editorial_score"]
    monkeypatch.setenv("CLIP_CATEGORY", "education")
    education = apply_score_breakdown({"predicted_score": 70, **dims})["editorial_score"]
    assert gaming > education


def test_dashboard_mirrors_the_categories_and_presets():
    src = open("dashboard/src/lib/clipOptions.js").read()
    block = src.split("export const JOB_CAPTION_PRESETS")[0]
    ids = re.findall(r"\{ id: '([a-z_]+)'", block)
    assert ids == list(cc.CATEGORIES)
    for key, p in cc.CATEGORIES.items():
        if key == "auto":
            continue
        line = next(ln for ln in block.splitlines() if f"id: '{key}'" in ln)
        assert f"captionPreset: '{p['caption_preset']}'" in line, key
        assert f"seconds: [{p['seconds'][0]}, {p['seconds'][1]}]" in line, key
    presets = src.split("export const JOB_CAPTION_PRESETS")[1].split("];")[0]
    assert set(re.findall(r"\{ id: '([a-z]+)'", presets)) == set(subtitles.CAPTION_PRESETS)
    first = re.findall(r"\{ id: '([a-z]+)'", presets)[:10]
    assert first == list(subtitles.POPULAR_PRESETS)


# --- caption choices ----------------------------------------------------------

def test_resolve_caption_style_scales_and_positions():
    st = subtitles.resolve_caption_style("mrbeast", 120, "lower")
    assert st["font_name"] == "Bangers" and st["font_size"] == round(54 * 1.2)
    assert st["max_chars"] < subtitles.CAPTION_PRESETS["mrbeast"]["max_chars"]
    assert st["alignment"] == "lower"
    # bad input never fails a job
    st = subtitles.resolve_caption_style("nope", "big", "sideways")
    assert st["font_name"] == subtitles.AUTO_CAPTION_STYLE["font_name"]
    assert st["alignment"] == "bottom"
    # clamped to the range
    assert subtitles.resolve_caption_style(None, 900)["font_size"] == round(40 * 1.6)
    # one word stays one word
    assert subtitles.resolve_caption_style("oneword", 80)["max_chars"] == 1


def _words(text, step=0.3):
    return {"segments": [{"words": [
        {"word": " " + w, "start": i * step, "end": i * step + step - 0.02}
        for i, w in enumerate(text.split())]}]}


def _ass(tmp_path, text, **kw):
    out = tmp_path / "c.ass"
    kw.setdefault("fontsize", 20)
    assert subtitles.generate_ass(_words(text), 0, 60, str(out), max_chars=40,
                                  max_duration=5.0, font_name="Anton", **kw)
    return out.read_text(encoding="utf-8-sig")


def test_emphasis_words_get_their_colour(tmp_path):
    ass = _ass(tmp_path, "we made $10,000 in one week", effect="pop",
               emphasis=["$10,000", "week"], emphasis_color="#22E55C")
    green = subtitles._hex_to_ass_inline_color("#22E55C")
    first = next(ln for ln in ass.splitlines() if ln.startswith("Dialogue:"))
    assert f"{{\\c{green}}}$10,000" in first
    assert f"{{\\c{green}}}week" in first
    assert f"{{\\c{green}}}made" not in first
    # no colour, no accent
    assert green not in _ass(tmp_path, "we made $10,000", emphasis=["$10,000"])


def test_lowercase_light_weight_and_lower_position(tmp_path):
    ass = _ass(tmp_path, "Stay Humble Always", lowercase=True, bold=False, alignment="lower")
    assert "stay humble always" in re.sub(r"\{[^}]*\}", "", ass)
    style = next(ln for ln in ass.splitlines() if ln.startswith("Style: Default"))
    fields = style.split(",")
    assert fields[7] == "0"                                  # Bold
    assert fields[18] == "2"                                 # bottom alignment
    assert int(fields[21]) == subtitles.LOWER_MARGIN_V       # raised MarginV
    assert "STAY" in _ass(tmp_path, "stay", uppercase=True, lowercase=True)


def test_emphasis_words_for_prefers_the_model_then_numbers():
    assert subtitles.emphasis_words_for({"emphasis_words": ["Elon Musk", "a", "97%"]}) == [
        "Elon", "Musk", "97%"]
    tr = {"segments": [{"words": [{"word": " grew", "start": 1, "end": 1.2},
                                  {"word": " 300%", "start": 1.3, "end": 1.6},
                                  {"word": " 42", "start": 99, "end": 99.2}]}]}
    assert subtitles.emphasis_words_for({}, tr, 0, 10) == ["300%"]


def test_new_fonts_are_shipped_and_measured():
    import os
    for name in ("Bangers", "Bebas Neue", "Poppins SemiBold", "Poppins Medium"):
        assert os.path.exists(os.path.join(subtitles._FONT_DIR, subtitles._FONT_FILES[name]))
        assert subtitles.line_width(name, 34, "HELLO") > 0
        assert os.path.exists(os.path.join("dashboard/public/fonts", subtitles._FONT_FILES[name]))


def test_caption_style_record_round_trips_through_the_request_fields():
    from app import CAPTION_STYLE_FIELDS
    rec = subtitles.caption_style_record(subtitles.resolve_caption_style("gadzhi", 110, "lower"))
    assert rec["position"] == "lower" and rec["lowercase"] is True and rec["bold"] is False
    assert set(rec) <= set(CAPTION_STYLE_FIELDS)


# --- /api/process ------------------------------------------------------------

def test_job_env_validates_and_merges():
    import app
    from fastapi import HTTPException
    env = app._clipforge_job_env("gaming", None, None, None)
    assert env["AUTO_CAPTION_PRESET"] == "neon"
    env = app._clipforge_job_env("gaming", "hormozi", "130", "top", explicit_hook=True)
    assert env["AUTO_CAPTION_PRESET"] == "hormozi"
    assert env["AUTO_CAPTION_SCALE"] == "130"
    assert env["AUTO_CAPTION_POSITION"] == "top"
    assert "AUTO_HOOK_STYLE" not in env
    # Auto: no genre tuning, only the talking-content frame rate.
    assert app._clipforge_job_env("auto", "category", "", "auto") == {"CATEGORY_MAX_FPS": "30"}
    for bad in (dict(category="cooking-asmr"), dict(caption_preset="comic-sans"),
                dict(caption_size="huge"), dict(caption_size="400"),
                dict(caption_position="left")):
        args = {"category": None, "caption_preset": None, "caption_size": None,
                "caption_position": None, **bad}
        with pytest.raises(HTTPException) as exc:
            app._clipforge_job_env(**args)
        assert exc.value.status_code == 400


def test_unsent_category_takes_the_config_default(monkeypatch):
    import app
    monkeypatch.setenv("CLIP_CATEGORY", "education")
    assert app._clipforge_job_env(None, None, None, None)["CLIP_CATEGORY"] == "education"
    assert app._clipforge_job_env("auto", None, None, None) == {"CATEGORY_MAX_FPS": "30"}


def test_options_endpoint_lists_everything():
    import app
    out = asyncio.run(app.clipforge_options())
    assert [c["id"] for c in out["categories"]] == list(cc.CATEGORIES)
    ids = [p["id"] for p in out["caption_presets"]]
    assert ids[:10] == list(subtitles.POPULAR_PRESETS)
    assert set(ids) == set(subtitles.CAPTION_PRESETS)
    assert out["caption_positions"][1] == "lower"
    assert "hunt" not in out["categories"][1]   # no prompt text to the browser


# --- audio ---------------------------------------------------------------------

def test_audio_profiles(monkeypatch):
    import ffmpeg_utils as fu
    monkeypatch.setenv("RENDER_PRESET", "hd")
    monkeypatch.setenv("AUDIO_PROFILE", "voice")
    assert fu.SPEECH_CHAIN in fu.hd_audio_filter()
    monkeypatch.setenv("AUDIO_PROFILE", "ambient")
    chain = fu.hd_audio_filter()
    assert "afftdn" not in chain and fu.AMBIENT_CHAIN in chain and "loudnorm" in chain
    monkeypatch.setenv("AUDIO_PROFILE", "music")
    assert fu.hd_audio_filter() == fu.LOUDNORM_FILTER
    monkeypatch.setenv("AUDIO_PROFILE", "bogus")
    assert fu.SPEECH_CHAIN in fu.hd_audio_filter()


def test_voice_focus_modes_and_decision(monkeypatch):
    monkeypatch.setenv("VOICE_FOCUS", "true")
    assert voice_focus.mode() == "on"
    monkeypatch.setenv("VOICE_FOCUS", "False")
    assert voice_focus.mode() == "off"
    monkeypatch.setenv("VOICE_FOCUS", "weird")
    assert voice_focus.mode() == "auto"
    assert voice_focus.decide(-18, -30, "auto", 20) is True     # bed 12 dB under
    assert voice_focus.decide(-18, -45, "auto", 20) is False    # clean recording
    assert voice_focus.decide(-18, -45, "on") is True
    assert voice_focus.decide(-18, -20, "off") is False


def test_remix_lowers_only_the_bed():
    voice = np.ones((2, 4), dtype=np.float32)
    bed = np.ones((2, 4), dtype=np.float32)
    out = voice_focus.remix(voice, bed, 20)
    assert np.allclose(out, 1.1)


def test_voice_focus_fails_open(monkeypatch, tmp_path):
    monkeypatch.setenv("VOICE_FOCUS", "off")
    assert voice_focus.prepare("x.mp4", 0, 5, str(tmp_path / "a.wav")) == (
        None, {"mode": "off", "applied": False})
    monkeypatch.setenv("VOICE_FOCUS", "auto")
    monkeypatch.setattr(voice_focus, "available", lambda: False)
    path, report = voice_focus.prepare("x.mp4", 0, 5, str(tmp_path / "a.wav"))
    assert path is None and report["skipped"] == "demucs not installed"
    monkeypatch.setattr(voice_focus, "available", lambda: True)
    monkeypatch.setattr(voice_focus, "_decode", lambda *a: (_ for _ in ()).throw(OSError("boom")))
    path, report = voice_focus.prepare("x.mp4", 0, 5, str(tmp_path / "a.wav"))
    assert path is None and report["skipped"] == "OSError"


def test_voice_focus_writes_the_remix(monkeypatch, tmp_path):
    rng = np.random.default_rng(0)
    voice = rng.normal(0, 0.2, (2, 44100)).astype(np.float32)
    bed = rng.normal(0, 0.05, (2, 44100)).astype(np.float32)
    monkeypatch.setenv("VOICE_FOCUS", "auto")
    monkeypatch.setattr(voice_focus, "available", lambda: True)
    monkeypatch.setattr(voice_focus, "_decode", lambda *a: voice + bed)
    monkeypatch.setattr(voice_focus, "_separate", lambda wav: (voice, bed))
    out = str(tmp_path / "focus.wav")
    path, report = voice_focus.prepare("x.mp4", 0, 1, out)
    assert path == out and report["applied"] is True
    assert report["gap_db"] == pytest.approx(12.0, abs=0.3)
    assert report["gap_after_db"] == pytest.approx(24.0, abs=0.3)
    import subprocess
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=channels,sample_rate",
                            "-of", "csv=p=0", out], capture_output=True, text=True).stdout
    assert probe.strip() == "44100,2"


# --- cut ------------------------------------------------------------------------

def _cut_command(monkeypatch, **kw):
    import ffmpeg_utils as fu
    seen = []

    class _R:
        returncode = 0
        stderr = ""

    def fake_run(cmd, **_):
        seen.append(cmd)
        open(cmd[-1], "wb").write(b"0" * (fu.MIN_CUT_BYTES + 1))
        return _R()

    monkeypatch.setattr(fu.subprocess, "run", fake_run)
    monkeypatch.setattr(fu, "cut_rate_filter", lambda _p: [])
    monkeypatch.setattr(fu, "_gpu_cut_ok", lambda _p: False)
    return fu, seen, kw


def test_cut_takes_the_remix_and_the_grade(monkeypatch, tmp_path):
    fu, seen, _ = _cut_command(monkeypatch)
    monkeypatch.delenv("CLIP_POLISH", raising=False)
    out = str(tmp_path / "cut.mp4")
    fu.cut_clip("src.mp4", out, 1, 5, 1, audio_path="focus.wav")
    cmd = seen[-1]
    assert cmd[cmd.index("-i", cmd.index("src.mp4")) + 1] == "focus.wav"
    assert "1:a:0" in cmd and "0:v:0" in cmd
    assert cmd[cmd.index("-vf") + 1] == fu.FINISH_GRADE
    monkeypatch.setenv("CLIP_POLISH", "0")
    fu.cut_clip("src.mp4", out, 1, 5, 1)
    assert "-vf" not in seen[-1] and "focus.wav" not in seen[-1]


def test_config_maps_the_new_keys():
    import clipforge_config as cfg
    for key, env in (("render.voice_focus", "VOICE_FOCUS"), ("captions.preset", "AUTO_CAPTION_PRESET"),
                     ("clips.category", "CLIP_CATEGORY"), ("render.polish", "CLIP_POLISH")):
        assert cfg.KEY_MAP[key] == env


def test_gpu_cut_downloads_frames_for_the_grade(monkeypatch, tmp_path):
    fu, seen, _ = _cut_command(monkeypatch)
    monkeypatch.delenv("CLIP_POLISH", raising=False)
    monkeypatch.setattr(fu, "_gpu_cut_ok", lambda _p: True)
    monkeypatch.setattr(fu, "cut_rate_filter", lambda _p: ["-vf", "fps=30/1"])
    fu.cut_clip("src.mp4", str(tmp_path / "cut.mp4"), 1, 5, 1)
    gpu = seen[0]
    assert "-hwaccel" in gpu
    assert gpu[gpu.index("-vf") + 1] == f"fps=30/1,hwdownload,format=nv12,{fu.FINISH_GRADE}"
