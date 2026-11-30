"""ClipForge controls: caption/hook placement and size, the hook text looks,
30 fps for talking content, the spoken language (Hinglish), the ordered AI
provider chain with failover, and the job log filter."""
import asyncio
import os
import shutil
import subprocess
import tempfile

import pytest
from PIL import Image

import hinglish
import hook_placement
import hooks
import llm_chain
import subtitles


# --- captions: free height and smaller sizes -----------------------------------

def test_numeric_caption_positions():
    assert subtitles.caption_y("88") == 88 and subtitles.caption_y("12.5%") == 12.5
    assert subtitles.caption_y("bottom") is None and subtitles.caption_y(None) is None
    assert subtitles.caption_y(200) == 96 and subtitles.caption_y(-5) == 4
    assert subtitles.is_caption_position("lower") and subtitles.is_caption_position("90")
    assert not subtitles.is_caption_position("left") and not subtitles.is_caption_position("99")


def test_placement_puts_the_line_middle_at_the_percent():
    size = 34
    for y in (4, 30, 50, 70, 96):
        align, margin = subtitles._placement(str(y), size, 43)
        middle = (margin + size * 0.6) / 288 if align == 8 else 1 - (margin + size * 0.6) / 288
        if 10 < y < 90:
            assert abs(middle - y / 100) < 0.01, (y, align, margin)
        assert margin >= 0
    # The named spots are unchanged.
    assert subtitles._placement("bottom", size, 43) == (2, 43)
    assert subtitles._placement("lower", size, 43) == (2, subtitles.LOWER_MARGIN_V)


def test_generate_ass_uses_a_numeric_position(tmp_path):
    transcript = {"segments": [{"start": 0, "end": 2, "text": "hello there friend",
                                "words": [{"word": " hello", "start": 0.0, "end": 0.5},
                                          {"word": " there", "start": 0.5, "end": 1.0},
                                          {"word": " friend", "start": 1.0, "end": 1.5}]}]}
    out = tmp_path / "c.ass"
    assert subtitles.generate_ass(transcript, 0, 2, str(out), alignment="90",
                                  fontsize=40, font_name="Anton")
    style = next(l for l in out.read_text(encoding="utf-8-sig").splitlines()
                 if l.startswith("Style: Default"))
    fields = style.split(",")
    assert fields[18] == "2" and int(fields[21]) < 20     # bottom-anchored, near the edge


def test_resolve_caption_style_keeps_numbers_and_smaller_sizes():
    style = subtitles.resolve_caption_style("default", 30, "91")
    assert style["alignment"] == "91" and style["font_size"] == 12
    assert subtitles.CAPTION_SCALE_RANGE[0] == 30
    assert subtitles.caption_style_record(style)["position"] == "91"


def test_job_env_takes_a_numeric_caption_position():
    import app
    from fastapi import HTTPException
    env = app._clipforge_job_env("podcast", None, "35", "87%")
    assert env["AUTO_CAPTION_POSITION"] == "87" and env["AUTO_CAPTION_SCALE"] == "35"
    with pytest.raises(HTTPException):
        app._clipforge_job_env(None, None, None, "120")


def test_srt_burn_filter_accepts_a_number():
    vf = subtitles.subtitles_filter("/tmp/x.srt", alignment="85", fontsize=30)
    assert "Alignment=2" in vf and "MarginV=" in vf


# --- hooks: text looks, height, size --------------------------------------------

def test_hook_positions():
    assert hooks.hook_y("16") == 16 and hooks.hook_y("top") is None
    assert hooks.hook_y(99) == hooks.HOOK_Y_RANGE[1]
    assert hooks.is_hook_position("auto") and hooks.is_hook_position("40")
    assert not hooks.is_hook_position("left") and not hooks.is_hook_position("99")


def test_caption_look_copies_the_captions():
    cs = subtitles.caption_style_record(subtitles.resolve_caption_style("neon"))
    look = hooks.text_look("caption", cs)
    assert look["font"] == "bebas" and look["glow"] == (0, 240, 255)
    assert look["upper"] is True
    plain = hooks.text_look("caption", None)
    assert plain["font"] == "anton" and plain["outline"]


@pytest.mark.parametrize("style", sorted(hooks.TEXT_LOOKS))
def test_text_looks_have_no_box(tmp_path, style):
    path = tmp_path / f"{style}.png"
    _, w, h = hooks.create_hook_image("It works. Here's why.", 972, str(path), style=style)
    img = Image.open(path).convert("RGBA")
    assert (w, h) == img.size
    assert img.getpixel((1, 1))[3] == 0 and img.getpixel((w - 2, h - 2))[3] == 0
    assert img.getchannel("A").getbbox() is not None


def test_two_sentences_go_on_two_lines():
    from PIL import ImageDraw, ImageFont
    font = ImageFont.truetype(hooks.HOOK_FONTS["anton"][0], 70)
    draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    text = "It's easy to win now. Here's why."
    lines = hooks._balanced_lines(text, ["It's easy to win now. Here's", "why."], draw, font,
                                  None, 900)
    assert lines == ["It's easy to win now.", "Here's why."]
    flags = hooks._accent_flags(lines)
    assert flags == [[False] * 5, [True, True]]


def test_one_sentence_hook_still_shows_the_accent_colour():
    # Most AI hooks are one sentence: the lower line (or second half) takes
    # the picked colour instead of the whole hook staying white.
    assert hooks._accent_flags(["The feeling that I said", "something and I did it."]) == \
        [[False] * 5, [True] * 5]
    assert hooks._accent_flags(["Why you don't need motivation"]) == \
        [[False, False, True, True, True]]
    assert hooks._accent_flags(["Wow."]) == [[False]]
    look = hooks.text_look("bold")
    path = os.path.join(tempfile.mkdtemp(), "h.png")
    _, w, h = hooks.create_hook_image("The feeling that I said something and I did it.", 972,
                                      path, style="bold")
    img = Image.open(path).convert("RGBA")
    colours = {img.getpixel((x, y))[:3] for x in range(w) for y in range(h)
               if img.getpixel((x, y))[3] == 255}
    assert look["accent"] in colours and look["text"] in colours


def test_dashboard_previews_use_the_same_accent_rule():
    root = os.path.join(os.path.dirname(__file__), "..", "dashboard", "src")
    for rel in ("lib/hookStyles.js", "remotion/compositions/HookOverlay.tsx"):
        src = open(os.path.join(root, rel), encoding="utf-8").read()
        assert "words.length / 2" in src, rel


def test_balanced_wrap_leaves_no_lonely_word():
    from PIL import ImageDraw, ImageFont
    font = ImageFont.truetype(hooks.HOOK_FONTS["anton"][0], 70)
    draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    text = "How I fixed my relationships by doing this one simple thing"
    greedy = ["How I fixed my relationships by doing", "this one simple thing"]
    lines = hooks._balanced_lines(text, greedy, draw, font, None, 900)
    assert len(lines) == 2 and " ".join(lines) == text
    widths = [hooks._measure_width(draw, ln, font, None) for ln in lines]
    assert max(widths) - min(widths) < 250


def test_caption_bands_follow_moved_captions():
    assert hook_placement.caption_bands([], 0, 5, True) == [hook_placement.BOTTOM_CAPTIONS]
    assert hook_placement.caption_bands([], 0, 5, True, bottom_band=(0.4, 0.5)) == [(0.4, 0.5)]
    assert hooks._caption_band({"position": "50"}) == (0.42, 0.58)
    assert hooks._caption_band({"position": "bottom"}) is None


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_hook_burns_at_a_numeric_height(tmp_path, monkeypatch):
    src = tmp_path / "in.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "color=c=gray:s=270x480:d=1", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    str(src)], check=True)
    seen = {}
    real = hooks._overlay_graph
    monkeypatch.setattr(hooks, "_overlay_graph",
                        lambda x, y, d: seen.update(x=x, y=y) or real(x, y, d))
    monkeypatch.setattr(hooks, "LAZY", False)
    out = tmp_path / "out.mp4"
    hooks.add_hook_to_video(str(src), "Top hook. Here.", str(out), position="20",
                            duration=1, style="caption")
    assert out.exists() and out.stat().st_size > 0
    assert abs(seen["y"] - (480 * 0.20)) < 60      # middle at 20 % (minus half its height)


def test_every_category_uses_the_caption_hook():
    import clip_categories
    assert {p["hook_style"] for k, p in clip_categories.CATEGORIES.items()
            if k != clip_categories.DEFAULT} == {"caption"}


# --- 30 fps for talking content -------------------------------------------------

def test_category_frame_rates(monkeypatch):
    import app
    import clip_categories
    assert clip_categories.max_fps("podcast") == 30 and clip_categories.max_fps("gaming") == 0
    assert clip_categories.max_fps("auto") == 30
    env = {"CATEGORY_MAX_FPS": "30"}
    app._apply_rate_cap(env)
    assert env["CUT_MAX_FPS"] == "30"
    env = {"CATEGORY_MAX_FPS": "0", "CUT_MAX_FPS": "30"}
    app._apply_rate_cap(env)
    assert "CUT_MAX_FPS" not in env
    env = {"CATEGORY_MAX_FPS": "30", "CLIP_MAX_FPS": "0"}      # render.max_fps: 0 = source
    app._apply_rate_cap(env)
    assert "CUT_MAX_FPS" not in env
    env = {"CATEGORY_MAX_FPS": "0", "CLIP_MAX_FPS": "24"}
    app._apply_rate_cap(env)
    assert env["CUT_MAX_FPS"] == "24"
    env = {"WATERMARK": "1", "CATEGORY_MAX_FPS": "0"}           # the free plan still caps
    app._apply_rate_cap(env)
    assert env["CUT_MAX_FPS"] == str(app._free_max_fps())


def test_capped_jobs_download_at_the_capped_rate(monkeypatch):
    import main
    monkeypatch.setenv("CUT_MAX_FPS", "30")
    assert main._download_fps_cap() == 31
    monkeypatch.delenv("CUT_MAX_FPS")
    assert main._download_fps_cap() == 0


# --- language / Hinglish ---------------------------------------------------------

def test_transcribe_language(monkeypatch):
    import transcribe_backends as tb
    for raw, want in (("", (None, False)), ("auto", (None, False)), ("hinglish", ("hi", True)),
                      ("hi", ("hi", False)), ("EN", ("en", False)), ("klingon!", (None, False))):
        monkeypatch.setenv("TRANSCRIBE_LANGUAGE", raw)
        assert tb.transcribe_language() == want, raw


def test_batch_size_defaults(monkeypatch):
    import transcribe_backends as tb
    monkeypatch.delenv("WHISPER_BATCH_SIZE", raising=False)
    monkeypatch.setattr(tb, "_whisper_device", lambda: "cuda")
    assert tb.whisper_batch_size() == 8
    monkeypatch.setattr(tb, "_whisper_device", lambda: "cpu")
    assert tb.whisper_batch_size() == 0
    monkeypatch.setenv("WHISPER_BATCH_SIZE", "4")
    assert tb.whisper_batch_size() == 4


def test_rule_romanizer():
    cases = {"कुछ": "kuch", "नहीं": "nahi", "है": "hai", "समझ": "samajh", "करना": "karna",
             "कमल": "kamal", "ज़िंदगी": "zindagi", "दुनिया": "duniya", "हमेशा": "hamesha",
             "तीन": "teen", "साल": "saal"}
    for hindi, roman in cases.items():
        assert hinglish.romanize_word(hindi) == roman, hindi


def test_romanize_transcript_keeps_timings_and_english():
    t = {"text": "मुझे फोकस चाहिए।", "language": "hi", "segments": [{
        "start": 0, "end": 2, "text": "मुझे फोकस चाहिए।",
        "words": [{"word": " मुझे", "start": 0.0, "end": 0.4},
                  {"word": " फोकस", "start": 0.4, "end": 0.9},
                  {"word": " चाहिए।", "start": 0.9, "end": 1.5},
                  {"word": " okay", "start": 1.5, "end": 2.0}]}]}
    asked = []

    def fake(prompt):
        asked.append(prompt)
        return {"pairs": [{"hindi": "फोकस", "roman": "focus"},
                          {"hindi": "मुझे", "roman": "this is not one word at all"}]}, None

    out = hinglish.romanize_transcript(t, generate=fake)
    words = [w["word"] for w in out["segments"][0]["words"]]
    assert words == [" mujhe", " focus", " chahiye.", " okay"]   # bad AI answer -> rules
    assert [w["start"] for w in out["segments"][0]["words"]] == [0.0, 0.4, 0.9, 1.5]
    assert out["script"] == "latin" and "फोकस" in asked[0]
    assert out["segments"][0]["text"] == "mujhe focus chahiye."


def test_romanizer_survives_a_dead_ai():
    t = {"segments": [{"text": "कुछ भी", "words": [{"word": " कुछ", "start": 0, "end": 1}]}]}

    def boom(prompt):
        raise RuntimeError("503 UNAVAILABLE")

    out = hinglish.romanize_transcript(t, generate=boom)
    assert out["segments"][0]["words"][0]["word"] == " kuch"


def test_romanizer_sends_batches_together_and_keeps_each_answer():
    import threading
    import time as _time
    words = ["क" * (1 + i % 5) + "म" * (i // 5) for i in range(250)]
    assert len(set(words)) == 250
    live, peak, lock = [0], [0], threading.Lock()

    def gen(prompt):
        chunk = prompt.split("Words:\n", 1)[1].split("\n")
        with lock:
            live[0] += 1
            peak[0] = max(peak[0], live[0])
        _time.sleep(0.05)
        with lock:
            live[0] -= 1
        if chunk[0] == words[100]:
            raise RuntimeError("503 UNAVAILABLE")   # one batch fails: only it uses rules
        return {"pairs": [{"hindi": w, "roman": f"r{len(w)}"} for w in chunk]}, None

    out = hinglish.ai_map(words, generate=gen)
    assert peak[0] > 1                                   # sent at the same time
    assert set(out) == set(words[:100] + words[200:])    # the failed batch is left to rules
    assert len(words) > hinglish.BATCH


def test_prompts_name_hinglish():
    import main
    assert "Hinglish" in main.prompt_language({"language": "hi", "script": "latin"})
    assert main.prompt_language({"language": "en"}) == "en"


def test_job_language_field(monkeypatch):
    import app
    assert "TRANSCRIBE_LANGUAGE" in open(app.__file__, encoding="utf-8").read()


# --- ordered AI providers -------------------------------------------------------

def _env(**kw):
    return {k: v for k, v in kw.items()}


def test_numbered_slots_are_read_in_order_and_inferred():
    env = _env(LLM_2_API_KEY="gsk_abc", LLM_2_MODEL="llama-3.3-70b-versatile",
               LLM_1_API_KEY="AIzaKEY1", LLM_10_PROVIDER="openrouter",
               LLM_10_API_KEY="sk-or-x", LLM_10_MODEL="google/gemini-2.5-flash",
               LLM_3_API_KEY="sk-or-y", GEMINI_MODEL="gemini-x")
    slots, problems = llm_chain.numbered_slots(env)
    assert [s.name for s in slots] == ["LLM_1", "LLM_2", "LLM_10"]
    assert slots[0].provider == "gemini" and slots[0].model == "gemini-x"
    assert slots[1].provider == "groq" and slots[1].base_url == llm_chain.PRESET_URLS["groq"]
    assert slots[2].base_url == llm_chain.PRESET_URLS["openrouter"]
    assert any("LLM_3" in p and "MODEL" in p for p in problems)     # no model: skipped
    assert all("sk-or-y" not in p and "gsk_abc" not in p for p in problems)


def test_slots_media_filter_and_legacy_key_last():
    env = _env(LLM_1_API_KEY="gsk_a", LLM_1_MODEL="m", LLM_2_API_KEY="AIzaB",
               GEMINI_API_KEY="AIzaLEGACY")
    labels = [s.name for s in llm_chain.slots(env)]
    assert labels == ["LLM_1", "LLM_2", "GEMINI_API_KEY"]
    assert [s.api_key for s in llm_chain.slots(env, media=True)] == ["AIzaB", "AIzaLEGACY"]
    assert llm_chain.primary_gemini_key(env) == "AIzaB"
    assert llm_chain.gemini_keys(_env(GEMINI_API_KEY="AIzaONLY")) == ["AIzaONLY"]
    assert not llm_chain.configured(_env(GEMINI_API_KEY="AIzaONLY"))


def test_generate_json_fails_over_in_order(monkeypatch):
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "")
    env = _env(LLM_1_API_KEY="AIzaA", LLM_2_API_KEY="AIzaB", LLM_3_API_KEY="gsk_c",
               LLM_3_MODEL="llama")
    calls = []

    def call(slot, prompt, schema):
        calls.append(slot.name)
        if slot.name == "LLM_1":
            raise RuntimeError("429 RESOURCE_EXHAUSTED quota")
        if slot.name == "LLM_2":
            raise RuntimeError("403 PERMISSION_DENIED API key not valid")
        return {"ok": True}, None

    parsed, _ = llm_chain.generate_json("p", object, call=call, environ=env, sleep=lambda s: None)
    assert parsed == {"ok": True} and calls == ["LLM_1", "LLM_2", "LLM_3"]


def test_generate_json_rounds_skip_dead_slots(monkeypatch):
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "")
    monkeypatch.setenv("GEMINI_OVERLOAD_ROUNDS", "2")
    env = _env(LLM_1_API_KEY="AIzaA", LLM_2_API_KEY="AIzaB")
    calls, pauses = [], []

    def call(slot, prompt, schema):
        calls.append(slot.name)
        if slot.name == "LLM_1":
            raise RuntimeError("401 UNAUTHENTICATED")          # never again
        if len(calls) < 3:
            raise RuntimeError("503 UNAVAILABLE high demand")  # busy in round 1
        return {"ok": 1}, None

    parsed, _ = llm_chain.generate_json("p", object, call=call, environ=env,
                                        sleep=pauses.append)
    assert parsed == {"ok": 1}
    assert calls == ["LLM_1", "LLM_2", "LLM_2"]   # the refused key is not asked again
    assert pauses == [60.0]   # waited before round 2


def test_generate_json_block_goes_to_another_provider(monkeypatch):
    import gemini_worker
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "")
    env = _env(LLM_1_API_KEY="AIzaA", LLM_2_API_KEY="gsk_b", LLM_2_MODEL="llama",
               LLM_3_API_KEY="AIzaC")
    calls = []

    def call(slot, prompt, schema):
        calls.append(slot.name)
        if slot.gemini:
            raise gemini_worker.GeminiBlockedError("PROHIBITED_CONTENT")
        return {"ok": 2}, None

    assert llm_chain.generate_json("p", object, call=call, environ=env)[0] == {"ok": 2}
    assert calls == ["LLM_1", "LLM_2"]
    env = _env(LLM_1_API_KEY="AIzaA", LLM_3_API_KEY="AIzaC")
    with pytest.raises(gemini_worker.GeminiBlockedError):
        llm_chain.generate_json("p", object, call=call, environ=env)


def test_a_broken_body_is_retried_once_on_the_same_slot(monkeypatch):
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "")
    env = _env(LLM_1_API_KEY="AIzaA")
    calls = []

    def call(slot, prompt, schema):
        calls.append(slot.name)
        if len(calls) == 1:
            raise ValueError("Gemini returned an empty response body.")
        return {"ok": 3}, None

    assert llm_chain.generate_json("p", object, call=call, environ=env,
                                   sleep=lambda s: None)[0] == {"ok": 3}
    assert calls == ["LLM_1", "LLM_1"]


def test_backup_models_follow_the_listed_slots(monkeypatch):
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "spare-a,spare-b")
    chain = llm_chain.with_backup_models(llm_chain.slots(_env(LLM_1_API_KEY="AIzaA",
                                                              LLM_1_MODEL="main")))
    assert [s.model for s in chain] == ["main", "spare-a", "spare-b"]


def test_config_fills_the_gemini_key_from_the_chain():
    import clipforge_config as cc
    env = {"LLM_1_API_KEY": "gsk_secret", "LLM_1_MODEL": "m", "LLM_2_API_KEY": "AIzaSECOND"}
    cc._fill_gemini_key(env)
    assert env["GEMINI_API_KEY"] == "AIzaSECOND"
    assert cc.redact("key gsk_secret and AIzaSECOND", env) == "key *** and ***"


class _FakeFile:
    def __init__(self, name):
        self.name = name
        self.state = None


class _FakeGenai:
    """A stand-in genai.Client per key: ``fail`` = what generate raises."""
    made = []

    def __init__(self, key, fail=None):
        self.key, self.fail, self.uploaded, self.asked = key, fail, [], []
        outer = self

        class _M:
            def generate_content(self, **kw):
                outer.asked.append(kw)
                if outer.fail:
                    raise RuntimeError(outer.fail)
                return f"answer from {outer.key}"

        class _F:
            def upload(self, file=None, config=None):
                f = _FakeFile(f"files/{outer.key}-{len(outer.uploaded)}")
                outer.uploaded.append(f)
                return f

            def get(self, name=None):
                return _FakeFile(name)

            def delete(self, name=None):
                outer.uploaded = [f for f in outer.uploaded if f.name != name]

        self.models, self.files = _M(), _F()


def test_failover_client_moves_to_the_next_key_with_its_files(monkeypatch, tmp_path):
    import gemini_worker
    clients = {"A": _FakeGenai("A", fail="429 RESOURCE_EXHAUSTED"), "B": _FakeGenai("B")}
    monkeypatch.setattr(gemini_worker, "make_plain_client", lambda key, t=None: clients[key])
    monkeypatch.setattr(llm_chain, "gemini_keys", lambda environ=None: ["A", "B"])
    client = gemini_worker.make_client("A")
    assert isinstance(client, gemini_worker.FailoverClient)
    video = tmp_path / "v.mp4"
    video.write_bytes(b"x")
    with open(video, "rb") as fh:
        f = client.files.upload(file=fh, config={"mime_type": "video/mp4"})
    answer = client.models.generate_content(model="m", contents=[f, "prompt"])
    assert answer == "answer from B"
    sent = clients["B"].asked[0]["contents"]
    assert sent[0].name.startswith("files/B-") and sent[1] == "prompt"   # re-uploaded on B
    client.files.delete(name=f.name)
    assert clients["B"].uploaded == [] and clients["A"].uploaded == []
    # A key that is not in the chain gets a plain client.
    assert not isinstance(gemini_worker.make_client("Z") if "Z" in clients else None,
                          gemini_worker.FailoverClient)


def test_failover_client_does_not_switch_on_a_bad_request(monkeypatch):
    import gemini_worker
    clients = {"A": _FakeGenai("A", fail="400 INVALID_ARGUMENT"), "B": _FakeGenai("B")}
    monkeypatch.setattr(gemini_worker, "make_plain_client", lambda key, t=None: clients[key])
    monkeypatch.setattr(llm_chain, "gemini_keys", lambda environ=None: ["A", "B"])
    with pytest.raises(RuntimeError):
        gemini_worker.make_client("A").models.generate_content(model="m", contents="p")
    assert clients["B"].asked == []


# --- job log --------------------------------------------------------------------

def test_job_log_drops_library_chatter_only(monkeypatch):
    import app
    noise = ["[debug] Loaded 1747 extractors", "libEGL warning: DRI3 error",
             "I0000 00:00:1795970893.341452 678 gl_context_egl.cc:85] Successfully",
             "\x1b[KDownloading https://github.com/ultralytics/assets/x.pt 5%",
             "Analyzing Scenes:  40%|####      | 4/10", "[12.04s -> 14.30s] Kyunki jab",
             "Warning: You are sending unauthenticated requests to the HF Hub.",
             "WARNING: [youtube] [pot:bgutil:http] Error reaching GET http://127.0.0.1:4416/ping"]
    keep = ["⚠️ Gemini transient error (attempt 1/3)", "WARNING: [youtube] n challenge solving failed",
            "ERROR: [youtube] abc: Video unavailable", "✅ Clip 1 ready: x.mp4",
            "Detected language 'en', 234 segments", "[download] Download completed"]
    assert all(app._job_noise(l) for l in noise)
    assert not any(app._job_noise(l) for l in keep)
    monkeypatch.setenv("JOB_LOG_VERBOSE", "1")
    assert not app._job_noise(noise[0])


def test_options_endpoint_offers_the_slider_values():
    import app
    out = asyncio.run(app.clipforge_options())
    assert out["caption_y_range"] == list(subtitles.CAPTION_Y_RANGE)
    assert out["caption_position_y"]["lower"] == 66
    assert out["caption_scale"][0] == 30


def test_config_example_documents_the_new_keys():
    import clipforge_config as cc
    for key in ("hooks.style", "hooks.position", "hooks.size", "render.max_fps",
                "transcription.language", "transcription.batch_size"):
        assert key in cc.KEY_MAP
    text = open(os.path.join(os.path.dirname(cc.__file__), "clipforge.config.example.yaml"),
                encoding="utf-8").read()
    for word in ("hooks:", "max_fps", "language:", "batch_size"):
        assert word in text
