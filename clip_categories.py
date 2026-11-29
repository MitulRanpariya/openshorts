"""Content categories: one choice that tunes the whole pipeline for a genre.

Clipping agencies and channels work by niche, and what makes a clip work is
different in each: a podcast clip lives on a bold line and a complete thought;
a gaming clip on a play and the streamer's reaction, not on a sentence; a
music clip must never have its mix touched. Picking the category when the job
is created sets, for that job:

  * a CATEGORY BRIEF prepended to the moment-picker prompts (score, detail and
    the silent-footage pass): what to hunt for, how to open, where to end;
  * the clip length band;
  * the score weights of the editorial dimensions (clip_selection);
  * where clips may end: sentence boundaries (speech) or word snapping only
    (action payoffs: gaming, sports, music);
  * the audio treatment (ffmpeg_utils.AUDIO_PROFILE) and voice focus;
  * the default caption look, caption size and hook style;
  * whether the punch-in push runs.

Everything is a DEFAULT. A value the user set explicitly on the job (clip
count, length, hook style, caption preset, layout) always wins, and "auto"
changes nothing at all. The profiles come from clipping guides and caption
tool docs (nov-2026, see docs/clipforge/CATEGORIES.md); they are starting
points to tune against what each channel's clips actually do.

The job carries the choice to main.py as CLIP_CATEGORY plus the env overrides
of ``job_env``; ``brief()`` is read back there for the prompts.
"""
from __future__ import annotations

import os

DEFAULT = "auto"

# Fields per profile:
#   label, icon, blurb        dashboard
#   seconds                   (min, max) clip length band
#   hook_style                hooks.HOOK_STYLES id
#   caption_preset            subtitles.CAPTION_PRESETS id
#   caption_scale             percent of the preset's size (100 = as designed)
#   audio                     voice | ambient | music (ffmpeg_utils.AUDIO_PROFILES)
#   voice_focus               auto | off
#   endings                   sentence | action
#   punch_in                  bool
#   weights                   overrides of clip_selection.SCORE_DIMENSIONS
#   hunt / hook / ending / avoid   the brief, in plain sentences
CATEGORIES: dict[str, dict] = {
    "auto": {
        "label": "Auto", "icon": "✨",
        "blurb": "Let the AI judge the video as it is (no genre tuning).",
    },
    "podcast": {
        "label": "Podcast / Interview", "icon": "🎙️",
        "blurb": "Hot takes, stories with a turn, guest confessions.",
        "seconds": (20, 60), "hook_style": "caption", "caption_preset": "hormozi",
        "audio": "voice", "voice_focus": "auto", "endings": "sentence", "punch_in": True,
        "weights": {"hook": 0.24, "stands_alone": 0.24, "payoff": 0.20,
                    "value": 0.12, "emotion": 0.10, "ending": 0.10},
        "hunt": "hot takes and contrarian opinions, a surprising number, a personal story "
                "that turns, a guest's confession, a disagreement between the speakers, "
                "a one-line answer that lands",
        "hook": "open ON the most striking line (a bold claim), never on the host's question "
                "and never on a greeting",
        "ending": "end on the last word of the thought, not the next breath; a cliffhanger "
                  "only when the answer is genuinely the next clip",
        "avoid": "inside jokes and running bits, trailing filler ('yeah, so...'), "
                 "sponsor reads",
    },
    "business": {
        "label": "Business / Finance", "icon": "💰",
        "blurb": "Numbers, frameworks, money mistakes, contrarian advice.",
        "seconds": (30, 60), "hook_style": "caption", "caption_preset": "hormozi",
        "audio": "voice", "voice_focus": "auto", "endings": "sentence", "punch_in": True,
        "weights": {"hook": 0.22, "stands_alone": 0.20, "payoff": 0.20,
                    "value": 0.22, "emotion": 0.06, "ending": 0.10},
        "hunt": "concrete numbers ('I made $X', '97% of...'), a framework in steps, a money "
                "mistake, contrarian advice, a before/after",
        "hook": "a bold claim or the number itself in the first sentence",
        "ending": "end once the advice or the number's lesson is complete",
        "avoid": "vague motivation without a takeaway, claims the clip does not back up",
    },
    "motivation": {
        "label": "Motivation / Self-improvement", "icon": "🔥",
        "blurb": "Quotable lines, emotional peaks, hardship-to-triumph.",
        "seconds": (15, 45), "hook_style": "caption", "caption_preset": "karaoke",
        "audio": "voice", "voice_focus": "auto", "endings": "sentence", "punch_in": True,
        "weights": {"hook": 0.24, "stands_alone": 0.22, "payoff": 0.22,
                    "value": 0.08, "emotion": 0.16, "ending": 0.08},
        "hunt": "a quotable line, an emotional peak, a hardship-to-triumph arc, a direct "
                "challenge to the viewer",
        "hook": "a bold statement; the real hook is often the SECOND sentence, so start there "
                "when the first is a warm-up",
        "ending": "end on the payoff line and let it breathe; never mid-build",
        "avoid": "generic platitudes with no story or image behind them",
    },
    "education": {
        "label": "Education / Explainer", "icon": "🧠",
        "blurb": "Aha facts, myth-busts, one how-to step, analogies.",
        "seconds": (30, 60), "hook_style": "caption", "caption_preset": "ali",
        "audio": "voice", "voice_focus": "auto", "endings": "sentence", "punch_in": True,
        "weights": {"hook": 0.20, "stands_alone": 0.24, "payoff": 0.20,
                    "value": 0.22, "emotion": 0.04, "ending": 0.10},
        "hunt": "a surprising fact, a myth being busted, one complete how-to step, a vivid "
                "analogy, a 'most people get this wrong'",
        "hook": "a curiosity gap or a question the clip itself answers",
        "ending": "end on the complete answer; the viewer must leave knowing the thing",
        "avoid": "moments that depend on an earlier slide or explanation, unexplained jargon",
    },
    "spiritual": {
        "label": "Spiritual / Religion", "icon": "🕉️",
        "blurb": "Teaching climaxes, scripture insights, testimonies.",
        "seconds": (25, 60), "hook_style": "caption", "caption_preset": "karaoke",
        "audio": "voice", "voice_focus": "auto", "endings": "sentence", "punch_in": False,
        "weights": {"hook": 0.20, "stands_alone": 0.24, "payoff": 0.22,
                    "value": 0.16, "emotion": 0.10, "ending": 0.08},
        "hunt": "the climax of a teaching, a scripture or verse explained simply, a personal "
                "testimony, a parable or story with a lesson, life advice",
        "hook": "a question the viewer has about their own life, or a bold line of wisdom",
        "ending": "end on the complete lesson; keep the speaker's cadence",
        "avoid": "cutting a verse or story before its meaning lands, meme-style framing",
    },
    "comedy": {
        "label": "Comedy / Stand-up", "icon": "😂",
        "blurb": "Self-contained bits, crowd work, big laughs.",
        "seconds": (20, 50), "hook_style": "caption", "caption_preset": "mrbeast",
        "audio": "ambient", "voice_focus": "off", "endings": "sentence", "punch_in": False,
        "weights": {"hook": 0.18, "stands_alone": 0.24, "payoff": 0.28,
                    "value": 0.02, "emotion": 0.18, "ending": 0.10},
        "hunt": "a self-contained bit with setup and punchline, crowd work, the biggest "
                "laughs, an absurd story",
        "hook": "start within a second of the setup's first word; the setup is most of the clip",
        "ending": "end 2-4 seconds after the biggest laugh (keep the laughter); keep a tag "
                  "only if it lands within 5 seconds",
        "avoid": "bits that need an earlier callback, stepping on a comedic pause",
    },
    "gaming": {
        "label": "Gaming / Streamer", "icon": "🎮",
        "blurb": "Clutches, fails, scares, rage, improbable plays.",
        "seconds": (15, 40), "hook_style": "caption", "caption_preset": "neon",
        "caption_scale": 85,
        "audio": "ambient", "voice_focus": "off", "endings": "action", "punch_in": False,
        "weights": {"hook": 0.28, "stands_alone": 0.18, "payoff": 0.28,
                    "value": 0.02, "emotion": 0.20, "ending": 0.04},
        "hunt": "clutch plays, fails, genuine scares or laughter, rage moments, an improbable "
                "play followed by the streamer's real reaction, chat-driven moments",
        "hook": "start at or just before the peak: the turn must arrive within 3 seconds; "
                "no wandering lead-in",
        "ending": "end on the action's payoff plus the streamer's reaction, never on a "
                  "cliffhanger; the end does NOT need to be a full sentence",
        "avoid": "15 seconds of walking around before anything happens, menus and loading",
    },
    "irl": {
        "label": "IRL / Just Chatting", "icon": "📱",
        "blurb": "Chat interactions, confrontations, absurd moments.",
        "seconds": (15, 40), "hook_style": "caption", "caption_preset": "mrbeast",
        "audio": "ambient", "voice_focus": "off", "endings": "action", "punch_in": False,
        "weights": {"hook": 0.26, "stands_alone": 0.20, "payoff": 0.24,
                    "value": 0.02, "emotion": 0.22, "ending": 0.06},
        "hunt": "public interactions, confrontations, absurd or awkward moments, donation "
                "and chat reactions, a stranger's unexpected answer",
        "hook": "'wait for it' or a curiosity gap: show that something is about to happen",
        "ending": "end on the reaction, not after it fades",
        "avoid": "long stretches of walking or reading chat with no payoff",
    },
    "sports": {
        "label": "Sports", "icon": "⚽",
        "blurb": "Spectacular plays, legendary calls, celebrations.",
        "seconds": (10, 35), "hook_style": "caption", "caption_preset": "mrbeast",
        "caption_scale": 85,
        "audio": "ambient", "voice_focus": "off", "endings": "action", "punch_in": False,
        "weights": {"hook": 0.28, "stands_alone": 0.18, "payoff": 0.30,
                    "value": 0.04, "emotion": 0.16, "ending": 0.04},
        "hunt": "spectacular plays, goals and their 5-10 second build-up, legendary "
                "commentary calls, controversial calls, milestones, celebrations",
        "hook": "open on the action or the stakes (score, time left)",
        "ending": "end on the payoff plus the celebration or crowd reaction",
        "avoid": "dead time between plays, replays of a play the clip already showed",
    },
    "tech": {
        "label": "Tech / AI", "icon": "🤖",
        "blurb": "Demos, surprising capabilities, product hot takes.",
        "seconds": (20, 50), "hook_style": "caption", "caption_preset": "ali",
        "audio": "voice", "voice_focus": "auto", "endings": "sentence", "punch_in": True,
        "weights": {"hook": 0.22, "stands_alone": 0.22, "payoff": 0.20,
                    "value": 0.20, "emotion": 0.06, "ending": 0.10},
        "hunt": "a demo and its result, a surprising capability, a hot take on a company or "
                "product, a reveal, a prediction",
        "hook": "a curiosity gap or bold claim about what the thing can do",
        "ending": "end on the demo's result or a complete thought",
        "avoid": "rambling setup before the demo, specs read out with no point",
    },
    "news": {
        "label": "News / Commentary", "icon": "📰",
        "blurb": "Heated exchanges, rebuttals, breaking reveals.",
        "seconds": (20, 60), "hook_style": "caption", "caption_preset": "boxed",
        "audio": "voice", "voice_focus": "auto", "endings": "sentence", "punch_in": False,
        "weights": {"hook": 0.22, "stands_alone": 0.24, "payoff": 0.20,
                    "value": 0.16, "emotion": 0.08, "ending": 0.10},
        "hunt": "a heated exchange, a one-line rebuttal, a breaking reveal, a gaffe, a "
                "clear explanation of what happened",
        "hook": "a bold claim or the direct quote that makes the point",
        "ending": "end on a complete sentence; never cut in a way that changes what the "
                  "speaker meant",
        "avoid": "misleading edits, stale context, quotes without who said them",
    },
    "reaction": {
        "label": "Reaction", "icon": "😮",
        "blurb": "The reactor's peak moment to what they watch.",
        "seconds": (15, 35), "hook_style": "caption", "caption_preset": "mrbeast",
        "audio": "ambient", "voice_focus": "off", "endings": "action", "punch_in": False,
        "weights": {"hook": 0.26, "stands_alone": 0.20, "payoff": 0.26,
                    "value": 0.04, "emotion": 0.20, "ending": 0.04},
        "hunt": "the reactor's biggest genuine reaction, a shocked or hilarious response, "
                "a strong opinion about what they are watching",
        "hook": "'wait for it': open just before the moment that triggers the reaction",
        "ending": "end on the reaction",
        "avoid": "long stretches of the reacted-to media with no reaction",
    },
    "vlog": {
        "label": "Vlog / Lifestyle", "icon": "🎒",
        "blurb": "Story beats, reveals, travel moments, day-in-life.",
        "seconds": (20, 45), "hook_style": "caption", "caption_preset": "gadzhi",
        "audio": "ambient", "voice_focus": "auto", "endings": "sentence", "punch_in": False,
        "weights": {"hook": 0.24, "stands_alone": 0.22, "payoff": 0.20,
                    "value": 0.10, "emotion": 0.16, "ending": 0.08},
        "hunt": "a story beat with a turn, a reveal (a place, a result, a surprise), a funny "
                "or awkward moment, an honest confession, a practical tip",
        "hook": "a POV or curiosity line that sets up the reveal",
        "ending": "end once the reveal or story beat lands",
        "avoid": "B-roll with nothing said or happening, long establishing shots",
    },
    "music": {
        "label": "Music / Performance", "icon": "🎵",
        "blurb": "The drop, vocal runs, the chorus, crowd moments.",
        "seconds": (15, 35), "hook_style": "caption", "caption_preset": "karaoke",
        "audio": "music", "voice_focus": "off", "endings": "action", "punch_in": False,
        "weights": {"hook": 0.26, "stands_alone": 0.18, "payoff": 0.30,
                    "value": 0.02, "emotion": 0.20, "ending": 0.04},
        "hunt": "the drop, a vocal run, the chorus, a crowd sing-along, a solo",
        "hook": "open a bar or two before the moment so it builds",
        "ending": "end on a musical phrase boundary, never mid-bar",
        "avoid": "talking between songs, tuning, cutting a phrase in half",
    },
}


def normalise(category) -> str:
    key = str(category or "").strip().lower().replace("-", "_").replace(" ", "_")
    return key if key in CATEGORIES else DEFAULT


def profile(category=None) -> dict:
    """The profile of ``category`` (default: this process's CLIP_CATEGORY)."""
    if category is None:
        category = os.environ.get("CLIP_CATEGORY", DEFAULT)
    return CATEGORIES[normalise(category)]


def brief(category=None) -> str:
    """The prompt block for the moment-picker passes ('' for auto)."""
    key = normalise(category if category is not None
                    else os.environ.get("CLIP_CATEGORY", DEFAULT))
    p = CATEGORIES[key]
    if key == DEFAULT or "hunt" not in p:
        return ""
    lo, hi = p["seconds"]
    return (
        "CONTENT CATEGORY (chosen by the user — judge every window as this kind of video):\n"
        f"- Category: {p['label']}.\n"
        f"- What goes viral here: {p['hunt']}.\n"
        f"- Opening: {p['hook']}.\n"
        f"- Ending: {p['ending']}.\n"
        f"- Avoid: {p['avoid']}.\n"
        f"- Typical length for this category: {lo}-{hi} seconds.\n"
        "The rules below still apply; this only tells you what a great clip of this "
        "category looks like.\n\n"
    )


def score_weights(category=None):
    """The editorial weights for the category, or None for the default ones."""
    return profile(category).get("weights")


# Genres whose clips keep the source's frame rate (60 fps motion matters);
# everything else is talking content, rendered at 30 fps: the same look on
# a phone at half the download, decode and encode (render.max_fps overrides).
SOURCE_RATE_CATEGORIES = frozenset({"gaming", "sports", "music"})
TALKING_MAX_FPS = 30


def max_fps(category) -> int:
    """The frame rate a category's clips are rendered at (0 = the source's)."""
    return 0 if normalise(category) in SOURCE_RATE_CATEGORIES else TALKING_MAX_FPS


def job_env(category, explicit=None) -> dict:
    """Env overrides for a job of ``category``.

    ``explicit``: names the user set on the job themselves ("clip_seconds",
    "hook_style", "caption_preset", "caption_scale", "layout"), which the
    category must not override. Returns {} for auto.
    """
    key = normalise(category)
    if key == DEFAULT:
        return {}
    explicit = set(explicit or ())
    p = CATEGORIES[key]
    env = {"CLIP_CATEGORY": key, "AUDIO_PROFILE": p["audio"]}
    if p.get("voice_focus") == "off":
        env["VOICE_FOCUS"] = "off"
    if "clip_seconds" not in explicit:
        lo, hi = p["seconds"]
        env["CLIP_MIN_SECONDS"], env["CLIP_MAX_SECONDS"] = str(lo), str(hi)
    if p["endings"] == "action":
        # Word snapping only: an action payoff is not where a sentence ends.
        env["CLIP_REFINE"] = "0"
    if "hook_style" not in explicit:
        env["AUTO_HOOK_STYLE"] = p["hook_style"]
    if "caption_preset" not in explicit:
        env["AUTO_CAPTION_PRESET"] = p["caption_preset"]
    if "caption_scale" not in explicit and p.get("caption_scale"):
        env["AUTO_CAPTION_SCALE"] = str(p["caption_scale"])
    if p.get("punch_in") and "layout" not in explicit:
        env["PUNCH_IN"] = "1"
    return env


def catalogue() -> list:
    """The categories for the dashboard (no prompt text)."""
    out = []
    for key, p in CATEGORIES.items():
        item = {"id": key, "label": p["label"], "icon": p["icon"], "blurb": p["blurb"]}
        if key != DEFAULT:
            item.update(seconds=list(p["seconds"]), caption_preset=p["caption_preset"],
                        hook_style=p["hook_style"], audio=p["audio"])
        out.append(item)
    return out
