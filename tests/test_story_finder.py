"""Perfect story finder: whole stories by sentence id, checked in code."""
import os

import pytest

import clip_selection
import llm_chain
import story_finder


def _sents(n, length=5.0, gap=0.5, t0=0.0):
    """n sentences of ``length`` seconds with ``gap`` of silence between."""
    out, t = [], t0
    for i in range(n):
        out.append({"start": round(t, 3), "end": round(t + length, 3), "i0": i, "i1": i,
                    "text": f"Sentence {i}."})
        t += length + gap
    return out


def _words(sents):
    return [{"w": s["text"], "s": s["start"], "e": s["end"]} for s in sents]


def test_switch_reads_on_and_off():
    assert not story_finder.enabled({})
    assert story_finder.enabled({"CLIP_STORY_FINDER": "1"})
    assert story_finder.enabled({"CLIP_STORY_FINDER": "true"})
    assert not story_finder.enabled({"CLIP_STORY_FINDER": "0"})


def test_lead_model_defaults_and_overrides():
    assert story_finder.lead_models({}) == ["gemini-3.6-flash", "gemini-3.8-flash"]
    assert story_finder.lead_models({"STORY_MODEL": "default"}) == []
    assert story_finder.lead_models({"STORY_MODEL": "a, b"}) == ["a", "b"]


def test_best_band_inside_the_job_band():
    assert story_finder.band(15, 60) == (25, 45)
    lo, hi = story_finder.band(30, 90)
    assert 30 <= lo < hi <= 90


def test_chunks_cover_everything_with_overlap():
    sents = _sents(400)                       # ~36 minutes
    parts = story_finder.chunks(sents)
    assert parts[0][0] == 0 and parts[-1][1] == len(sents)
    for (a0, a1), (b0, b1) in zip(parts, parts[1:]):
        assert b0 < a1                        # overlap
        assert sents[a1 - 1]["end"] - sents[b0]["start"] >= story_finder.CHUNK_OVERLAP - 6
    for a, b in parts:
        assert sents[b - 1]["end"] - sents[a]["start"] <= story_finder.CHUNK_SECONDS + 400


def test_a_short_video_is_one_call():
    assert story_finder.chunks(_sents(60)) == [(0, 60)]


def test_whole_story_in_band_is_one_piece():
    sents = _sents(20)
    pieces, why = story_finder.pieces_for({"first": 2, "last": 7}, sents, 200, 15, 60)
    assert why == "" and len(pieces) == 1
    assert pieces[0]["start"] == pytest.approx(sents[2]["start"] - story_finder.LEAD_SECONDS)
    assert pieces[0]["end"] == pytest.approx(sents[7]["end"] + story_finder.TAIL_SECONDS)


def test_long_story_tightened_by_drops():
    sents = _sents(20)                        # 5.5 s per sentence
    story = {"first": 0, "last": 14, "drop": [3, 4, 9, 10, 11]}
    pieces, why = story_finder.pieces_for(story, sents, 200, 15, 60)
    assert why == "" and len(pieces) == 3
    kept = sum(p["end"] - p["start"] for p in pieces)
    assert kept <= 60
    # Pieces never reach into a dropped sentence.
    assert pieces[0]["end"] <= sents[3]["start"]
    assert pieces[1]["start"] >= sents[4]["end"]


def test_first_and_last_sentence_can_never_be_dropped():
    sents = _sents(10)
    pieces, _ = story_finder.pieces_for({"first": 1, "last": 6, "drop": [1, 6]}, sents, 100, 15, 60)
    assert len(pieces) == 1


def test_story_over_the_maximum_is_rejected_not_cut():
    sents = _sents(20)
    pieces, why = story_finder.pieces_for({"first": 0, "last": 15}, sents, 200, 15, 60)
    assert pieces is None and "max" in why


def test_too_short_and_over_cut_and_bad_ids_are_rejected():
    sents = _sents(30)
    assert story_finder.pieces_for({"first": 3, "last": 3}, sents, 300, 15, 60)[0] is None
    over = {"first": 0, "last": 9, "drop": [1, 2, 3, 4, 5, 6, 7]}
    assert "cuts" in story_finder.pieces_for(over, sents, 300, 15, 60)[1]
    assert story_finder.pieces_for({"first": 5, "last": 99}, sents, 300, 15, 60)[0] is None
    assert story_finder.pieces_for({"first": "x", "last": 2}, sents, 300, 15, 60)[0] is None


def test_a_tiny_dropped_gap_stays_in():
    sents, t = [], 0.0
    for i in range(12):
        length = 0.6 if i == 5 else 5.0          # sentence 5: a 0.6 s aside
        sents.append({"start": t, "end": t + length, "text": f"S{i}."})
        t += length + 0.2
    pieces, _ = story_finder.pieces_for({"first": 2, "last": 9, "drop": [5]}, sents, 100, 15, 60)
    assert len(pieces) == 1


def test_never_more_pieces_than_the_editor_takes():
    sents = _sents(60, length=2.0, gap=0.5)
    drop = list(range(2, 58, 2))[:26]
    pieces, why = story_finder.pieces_for({"first": 0, "last": 57, "drop": drop},
                                          sents, 200, 15, 120)
    assert why == ""
    assert pieces is not None and len(pieces) <= story_finder.MAX_PIECES


def test_short_shape_and_pieces_only_when_cut():
    sents = _sents(20)
    story = {"first": 2, "last": 6, "title": "T", "hook": "H", "description": "D #x",
             "why": "W", "score": 140, "emphasis_words": ["a", "b", "c", "d", "e"]}
    pieces, _ = story_finder.pieces_for(story, sents, 200, 15, 60)
    short = story_finder.to_short(story, pieces, sents)
    assert short["predicted_score"] == 100
    assert short["video_title_for_youtube_short"] == "T" and short["viral_hook_text"] == "H"
    assert short["video_description_for_tiktok"] == short["video_description_for_instagram"] == "D #x"
    assert len(short["emphasis_words"]) == 4
    assert "story_pieces" not in short
    cut = dict(story, last=12, drop=[5, 6, 7])
    pieces, _ = story_finder.pieces_for(cut, sents, 200, 15, 60)
    assert len(story_finder.to_short(cut, pieces, sents)["story_pieces"]) == 2


def test_find_checks_dedupes_and_orders(capsys):
    sents = _sents(30)
    calls = []

    def gen(prompt, schema=None):
        calls.append(prompt)
        if schema is story_finder.RepairModel:
            # The too-long story, tightened: ends two sentences earlier.
            assert "[18 | " in prompt and "[30 | " not in prompt
            return {"first": 18, "last": 27, "drop": []}, {"model": "m", "total_cost": 0.001}
        assert "[0 | 0.0 | 5.0s]" in prompt and "Hinglish" in prompt
        return {"stories": [
            {"first": 10, "last": 15, "title": "B", "hook": "h", "score": 70},
            {"first": 10, "last": 16, "title": "B again", "hook": "h", "score": 60},
            {"first": 1, "last": 5, "title": "A", "hook": "h", "score": 90},
            {"first": 18, "last": 29, "title": "Too long", "hook": "h", "score": 99},
        ]}, {"model": "m", "total_cost": 0.01}

    out = story_finder.find(_words(sents), 170, "Hinglish", generate=gen)
    assert len(calls) == 2                       # the stories + one tightening
    assert [s["video_title_for_youtube_short"] for s in out["shorts"]] == ["A", "B", "Too long"]
    assert out["shorts"][2]["story"]["last"] == 27
    assert len(out["costs"]) == 2
    printed = capsys.readouterr().out
    assert "tightened 1 of 1" in printed and "repeated a better one" in printed


def test_tightening_gets_a_second_round_with_its_own_numbers():
    sents = _sents(30)
    asks = []

    def gen(prompt, schema=None):
        if schema is story_finder.RepairModel:
            asks.append(prompt)
            if len(asks) == 1:
                return {"first": 18, "last": 29, "drop": [29]}, None   # still too long
            assert "was rejected" in prompt and "drop [29]" in prompt
            return {"first": 18, "last": 29, "drop": [20, 21, 25]}, None
        return {"stories": [{"first": 18, "last": 29, "title": "Long", "hook": "h",
                             "score": 99}]}, None

    out = story_finder.find(_words(sents), 170, "en", generate=gen)
    assert len(asks) == 2 and "at least" in asks[0]
    assert len(out["shorts"]) == 1 and out["shorts"][0]["story"]["pieces"] >= 2


def test_busy_story_models_are_skipped_by_later_calls(monkeypatch):
    import llm_chain as chain_mod
    calls = []

    def fake(prompt, schema, label="", lead_models=(), lead_only=False, rounds=None, **kw):
        calls.append(lead_only)
        if lead_only:
            raise RuntimeError("503 UNAVAILABLE")
        return {"stories": []}, None
    monkeypatch.setattr(chain_mod, "generate_json", fake)
    gen = story_finder._default_generate({"STORY_MODEL": "x"}, sleep=lambda s: None)
    gen("p")
    gen("p")
    assert calls == [True, True, False, False]


def test_a_story_that_cannot_be_tightened_is_dropped():
    sents = _sents(30)

    def gen(prompt, schema=None):
        if schema is story_finder.RepairModel:
            # Tries to escape the story it was given and still does not fit.
            return {"first": 0, "last": 29, "drop": []}, None
        return {"stories": [{"first": 18, "last": 29, "title": "Long", "hook": "h",
                             "score": 99}]}, None

    out = story_finder.find(_words(sents), 170, "en", generate=gen)
    assert out["shorts"] == []


def test_find_survives_one_failed_stretch_and_reports_total_failure():
    sents = _sents(400)
    n = {"i": 0}

    def gen(prompt, schema=None):
        n["i"] += 1
        if n["i"] == 1:
            raise RuntimeError("503 UNAVAILABLE")
        first = int(prompt.split("TRANSCRIPT:\n[", 1)[1].split(" ", 1)[0])
        return {"stories": [{"first": first + 3, "last": first + 8, "title": "S",
                             "hook": "h", "score": 50}]}, None

    out = story_finder.find(_words(sents), 2400, "en", generate=gen)
    assert out is not None and len(out["shorts"]) >= 1

    def dead(prompt, schema=None):
        raise RuntimeError("401 bad key")
    assert story_finder.find(_words(sents), 2400, "en", generate=dead) is None


def test_clip_counts_follow_the_user_or_the_length(monkeypatch):
    monkeypatch.delenv("CLIP_MAX_PER_JOB", raising=False)
    assert story_finder.clip_counts(900, {}) == (3, 6)
    assert story_finder.clip_counts(3600, {})[1] == 24
    assert story_finder.clip_counts(120, {})[0] == 1
    assert story_finder.clip_counts(900, {"CLIP_TARGET_MIN": "2", "CLIP_TARGET_MAX": "4"}) == (2, 4)
    assert story_finder.clip_counts(900, {"CLIP_TARGET_MAX": "1"}) == (1, 1)


# --- the AI chain asks the story model first -------------------------------------

def test_lead_models_go_first_on_the_first_gemini_key():
    env = {"LLM_1_API_KEY": "gsk_x", "LLM_1_MODEL": "llama", "LLM_2_API_KEY": "AIzaKEY2"}
    chain = llm_chain.slots(env)
    lead = llm_chain.with_lead_models(chain, ["gemini-3.6-flash"])
    assert (lead[0].provider, lead[0].model, lead[0].api_key) == ("gemini", "gemini-3.6-flash", "AIzaKEY2")
    assert lead[1:] == chain
    assert llm_chain.with_lead_models(chain, []) == chain
    no_gemini = llm_chain.slots({"LLM_1_API_KEY": "gsk_x", "LLM_1_MODEL": "llama"})
    assert llm_chain.with_lead_models(no_gemini, ["gemini-3.6-flash"]) == no_gemini


def test_generate_json_falls_back_from_a_busy_lead_model(monkeypatch):
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "")
    env = {"LLM_1_API_KEY": "AIzaKEY1", "GEMINI_MODEL": "gemini-3.1-flash-lite"}
    seen = []

    def call(slot, prompt, schema):
        seen.append(slot.model)
        if slot.model == "gemini-3.6-flash":
            raise RuntimeError("503 UNAVAILABLE high demand")
        return {"ok": True}, None

    out = llm_chain.generate_json("p", None, call=call, environ=env, sleep=lambda s: None,
                                  lead_models=["gemini-3.6-flash"])
    assert out == ({"ok": True}, None)
    assert seen == ["gemini-3.6-flash", "gemini-3.1-flash-lite"]


def test_busy_story_models_get_a_second_ask_then_the_chain(monkeypatch):
    import llm_chain as chain_mod
    calls, naps = [], []

    def fake(prompt, schema, label="", lead_models=(), lead_only=False, rounds=None, **kw):
        calls.append((tuple(lead_models), lead_only, rounds))
        if lead_only:
            raise RuntimeError("503 UNAVAILABLE")
        return {"stories": []}, None
    monkeypatch.setattr(chain_mod, "generate_json", fake)
    gen = story_finder._default_generate({"STORY_MODEL": "gemini-3.6-flash"}, sleep=naps.append)
    assert gen("p") == ({"stories": []}, None)
    assert calls == [(("gemini-3.6-flash",), True, 1), (("gemini-3.6-flash",), True, 1),
                     ((), False, None)]
    assert naps == [story_finder.LEAD_RETRY_PAUSE]
    # A key problem (not "busy") goes to the chain at once.
    calls.clear()
    monkeypatch.setattr(chain_mod, "generate_json", lambda *a, lead_only=False, **k: (
        (_ for _ in ()).throw(RuntimeError("401 bad key")) if lead_only else ({"ok": 1}, None)))
    assert gen("p") == ({"ok": 1}, None)


def test_lead_only_asks_just_the_story_models(monkeypatch):
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "")
    env = {"LLM_1_API_KEY": "AIzaKEY1", "GEMINI_MODEL": "gemini-3.1-flash-lite"}
    seen = []

    def call(slot, prompt, schema):
        seen.append(slot.model)
        raise RuntimeError("503 UNAVAILABLE")
    with pytest.raises(RuntimeError):
        llm_chain.generate_json("p", None, call=call, environ=env, sleep=lambda s: None,
                                lead_models=["a", "b"], lead_only=True, rounds=1)
    assert seen == ["a", "b"]


def test_prices_for_the_story_models():
    assert clip_selection.lookup_model_prices("gemini-3.6-flash") == (0.75, 3.75)
    # Not 3.5 Flash's price by prefix any more.
    assert clip_selection.lookup_model_prices("gemini-3.5-flash-lite") == (0.30, 2.50)


# --- main.py: the switch, the safety net, the cut ---------------------------------

def _transcript(n=30):
    sents = _sents(n)
    return {"language": "en", "segments": [
        {"start": s["start"], "end": s["end"], "text": s["text"],
         "words": [{"word": " " + s["text"], "start": s["start"], "end": s["end"]}]}
        for s in sents]}


def test_switch_off_runs_the_classic_picker_untouched(monkeypatch):
    import main
    monkeypatch.delenv("CLIP_STORY_FINDER", raising=False)
    monkeypatch.setattr(main, "_two_pass_clips", lambda t, d, viewer_clips=None: {"shorts": ["classic"]})
    monkeypatch.setattr(main, "_story_clips", lambda *a: pytest.fail("story finder ran"))
    assert main.get_viral_clips(_transcript(), 170) == {"shorts": ["classic"]}


def test_switch_on_uses_stories_and_falls_back(monkeypatch):
    import main
    monkeypatch.setenv("CLIP_STORY_FINDER", "1")
    story = {"start": 10.0, "end": 40.0, "predicted_score": 80}
    monkeypatch.setattr(main, "_two_pass_clips", lambda t, d, viewer_clips=None: {
        "shorts": [{"start": 20.0, "end": 50.0, "predicted_score": 99},
                   {"start": 60.0, "end": 90.0, "predicted_score": 70},
                   {"start": 100.0, "end": 130.0, "predicted_score": 60}]})
    # Enough stories: the classic picker never runs.
    monkeypatch.setattr(main, "_story_clips", lambda t, d: {"shorts": [story] * 3})
    monkeypatch.setattr(main.story_finder if hasattr(main, "story_finder") else story_finder,
                        "clip_counts", lambda d, environ=None: (3, 6))
    assert len(main.get_viral_clips(_transcript(), 900)["shorts"]) == 3
    # Too few: classic clips that overlap no story fill up to the floor.
    monkeypatch.setattr(main, "_story_clips", lambda t, d: {"shorts": [dict(story)]})
    got = main.get_viral_clips(_transcript(), 900)["shorts"]
    assert [c["start"] for c in got] == [10.0, 60.0, 100.0]
    # No AI answered the story pass: the job runs as without the switch.
    monkeypatch.setattr(main, "_story_clips", lambda t, d: None)
    assert len(main.get_viral_clips(_transcript(), 900)["shorts"]) == 3


def test_story_clips_end_to_end_with_a_fake_model(monkeypatch):
    import main
    monkeypatch.setenv("CLIP_STORY_FINDER", "1")

    def fake_find(words, duration, language, **kw):
        return {"shorts": [story_finder.to_short(
            {"first": 1, "last": 4, "title": "T", "hook": "H", "score": 80},
            [{"start": 5.0, "end": 27.0}], [])], "costs": [{"model": "gemini-3.6-flash",
                                                            "total_cost": 0.02}],
            "calls": 1, "sentences": 30}
    monkeypatch.setattr(story_finder, "find", fake_find)
    out = main._story_clips(_transcript(), 170)
    assert out["selection"] == "story"
    assert out["shorts"][0]["viral_hook_text"] == "H"
    assert out["cost_analysis"]["model"] == "gemini-3.6-flash"


def test_story_timeline_records_the_pieces_like_an_editor_trim():
    import main
    clip = {"start": 100.0, "end": 160.0,
            "story_pieces": [{"start": 100.0, "end": 120.0}, {"start": 140.0, "end": 160.0}]}
    transcript = {"segments": [{"words": [
        {"word": " a", "start": 101.0, "end": 102.0},
        {"word": " cut", "start": 130.0, "end": 131.0},
        {"word": " b", "start": 141.0, "end": 142.0}]}]}
    words, w0, w1 = main.story_timeline(clip, transcript)
    assert (w0, w1) == (0.0, 40.0)
    spoken = [(w["word"].strip(), w["start"]) for s in words["segments"] for w in s["words"]]
    assert spoken == [("a", 1.0), ("b", 21.0)]          # the cut word is gone
    assert clip["recipe"]["segments"] == clip["story_pieces"]
    # The clean file starts with the first piece: the editor's fast path is
    # only right inside it.
    assert clip["recipe"]["canonical_range"] == {"start": 100.0, "end": 120.0}


def _has_ffmpeg():
    import shutil
    return shutil.which("ffmpeg") and shutil.which("ffprobe")


@pytest.mark.skipif(not _has_ffmpeg(), reason="needs ffmpeg")
def test_cut_story_joins_source_pieces_without_another_video_encode(tmp_path, monkeypatch):
    import json
    import subprocess

    import main
    import voice_focus
    monkeypatch.setenv("FFMPEG_ENCODER", "x264")
    monkeypatch.setattr(voice_focus, "prepare", lambda *a: (None, {"mode": "off", "applied": False}))
    src = tmp_path / "src.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-t", "8",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(src)],
                   check=True)
    encodes = []
    real_cut = main.cut_clip

    def counting_cut(*a, **k):
        encodes.append(a[2:4])
        return real_cut(*a, **k)
    monkeypatch.setattr(main, "cut_clip", counting_cut)
    out = tmp_path / "story.mp4"
    report = main.cut_story(str(src), str(out), [{"start": 0.5, "end": 2.5}, {"start": 5.0, "end": 7.0}],
                            1, str(tmp_path))
    assert encodes == [(0.5, 2.5), (5.0, 7.0)]          # one source cut per piece, nothing else
    probe = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type",
         "-of", "json", str(out)], capture_output=True, text=True).stdout)
    assert abs(float(probe["format"]["duration"]) - 4.0) < 0.3
    assert {s["codec_type"] for s in probe["streams"]} == {"video", "audio"}
    assert report == {"mode": "off", "applied": False}
    assert not [p for p in os.listdir(tmp_path) if p.startswith(".story_")]   # parts cleaned up


def test_api_and_config_carry_the_switch():
    import app
    import clipforge_config
    src = open(app.__file__, encoding="utf-8").read()
    assert 'story_finder: Optional[str] = Form(None)' in src
    assert 'env["CLIP_STORY_FINDER"] = "1"' in src
    assert clipforge_config.KEY_MAP["clips.story_finder"] == "CLIP_STORY_FINDER"
    import remote_worker
    assert remote_worker.allowed_option("CLIP_STORY_FINDER", "1")
    dash = os.path.join(os.path.dirname(__file__), "..", "dashboard", "src")
    assert "story_finder: data.storyFinder" in open(os.path.join(dash, "App.jsx"), encoding="utf-8").read()


def test_half_sentences_stay_with_their_other_half():
    sents = _sents(20)
    # Sentence 8 is the first half of a sentence split at a pause (no full stop).
    sents[8] = dict(sents[8], text="and when the alarm rings the mind says")
    # Dropping 8 but keeping 9 would start a piece mid-sentence: 8 stays in.
    pieces, _ = story_finder.pieces_for({"first": 2, "last": 10, "drop": [6, 7, 8]},
                                        sents, 200, 15, 60)
    assert any(abs(p["start"] - (sents[8]["start"] - story_finder.LEAD_SECONDS)) < 1e-6
               for p in pieces)
    # A story may not start right after a half sentence either: it reaches back.
    sents[1] = dict(sents[1], text="so what I tell people is")
    pieces, _ = story_finder.pieces_for({"first": 2, "last": 6}, sents, 200, 15, 60)
    assert pieces[0]["start"] < sents[2]["start"] - 1


def test_long_unpunctuated_lines_are_split_at_pauses():
    words, t = [], 0.0
    for i in range(60):                     # 60 words, one 30 s run-on "sentence"
        words.append({"w": f"w{i}", "s": t, "e": t + 0.45})
        t += 0.5 if i != 29 else 1.2       # one clear breath after word 29
    u = story_finder.units(words)
    assert len(u) >= 3 and max(x["end"] - x["start"] for x in u) <= story_finder.UNIT_SECONDS
    assert any(x["i1"] == 29 for x in u)   # split at the breath
    assert next(x for x in u if x["i1"] == 29)["fin"]   # a clear pause ends a thought


def test_unpunctuated_transcript_still_allows_cuts():
    words, t = [], 0.0
    for i in range(240):                    # 2 minutes, no punctuation, no pauses
        words.append({"w": f"w{i}", "s": t, "e": t + 0.5})
        t += 0.5
    seen = {}

    def gen(prompt, schema=None):
        seen["prompt"] = prompt
        return {"stories": [{"first": 0, "last": 8, "drop": [3, 4], "title": "S",
                             "hook": "h", "score": 70}]}, None

    out = story_finder.find(words, 120, "en", generate=gen)
    assert len(out["shorts"]) == 1 and out["shorts"][0]["story"]["pieces"] == 2


def test_run_on_lines_break_where_a_clause_starts():
    text = ("you want to do it but if you do not deal with it then the mind will become "
            "your enemy and will lead to your downfall every single day of your life").split()
    words = [{"w": w, "s": i * 0.5, "e": i * 0.5 + 0.5} for i, w in enumerate(text)]  # no pauses
    u = story_finder.units(words)
    assert len(u) >= 2
    starts = [x["text"].split()[0] for x in u[1:]]
    assert all(w in story_finder.CLAUSE_STARTERS for w in starts), starts
    assert "to" not in story_finder.CLAUSE_STARTERS
