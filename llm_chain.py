"""Ordered AI providers with automatic failover: ``LLM_1_*``, ``LLM_2_*`` ...

Put as many keys as you like in ``.env`` (or ``llm.chain`` in the config).
They are tried in number order; when one fails (busy, quota used up, a bad
key, a retired model, a timeout) the next one takes the same request:

    LLM_1_API_KEY=AIza...            # Gemini (provider found from the key)
    LLM_2_API_KEY=AIza...            # a second Gemini key (another account)
    LLM_3_API_KEY=gsk_...            # Groq
    LLM_3_MODEL=llama-3.3-70b-versatile
    LLM_4_PROVIDER=openrouter
    LLM_4_API_KEY=sk-or-...
    LLM_4_MODEL=google/gemini-2.5-flash
    LLM_5_BASE_URL=http://localhost:11434/v1   # any OpenAI-compatible server
    LLM_5_MODEL=qwen2.5:14b

Per slot: ``_API_KEY``, ``_MODEL`` (required except for Gemini, which uses
GEMINI_MODEL), ``_PROVIDER`` (gemini, openai, openrouter, groq, deepseek,
mistral, together, cerebras, xai, ollama; found from the key or the base URL
when left out) and ``_BASE_URL`` (any OpenAI-compatible server).

What can use which slot:
* text stages (moment scoring and detail, Hinglish romanizing): every slot;
* stages that send video or frames (layout picker, silent-video pass, ...):
  the Gemini slots only, through ``gemini_worker.make_client``, which hands
  out a client that moves to the next Gemini key by itself.

Without numbered slots nothing changes: GEMINI_API_KEY (and LLM_BASE_URL for
a local text model) work exactly as before. A configured GEMINI_API_KEY that
is not in the list is tried last.

Keys never leave this module in a log line: slots are named "LLM_2 groq/
llama-3.3-70b-versatile", never by their key.
"""
from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple

PRESET_URLS = {
    "openai": "https://api.openai.com/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "groq": "https://api.groq.com/openai/v1",
    "deepseek": "https://api.deepseek.com/v1",
    "mistral": "https://api.mistral.ai/v1",
    "together": "https://api.together.xyz/v1",
    "cerebras": "https://api.cerebras.ai/v1",
    "xai": "https://api.x.ai/v1",
    "ollama": "http://localhost:11434/v1",
}
# Key prefixes that name their provider (checked in order: "sk-or-" before "sk-").
KEY_PREFIXES = (("AIza", "gemini"), ("sk-or-", "openrouter"), ("gsk_", "groq"),
                ("csk-", "cerebras"), ("xai-", "xai"), ("sk-", "openai"))
DEFAULT_GEMINI_MODEL = "gemini-3.1-flash-lite"
REMOTE_TIMEOUT = 180.0
_SLOT_VAR = re.compile(r"^LLM_(\d+)_(API_KEY|BASE_URL|MODEL|PROVIDER)$")


@dataclass(frozen=True)
class Slot:
    name: str            # "LLM_2"
    provider: str        # gemini | openai | openrouter | groq | ... | custom
    api_key: str
    model: str
    base_url: str = ""

    @property
    def gemini(self) -> bool:
        return self.provider == "gemini"

    @property
    def label(self) -> str:
        return f"{self.name} {self.provider}/{self.model}"


def _env(environ, name):
    return str(environ.get(name, "") or "").strip()


def _provider_for(provider, key, base_url):
    provider = provider.lower().replace("-compatible", "").replace("_", "")
    if provider in ("google", "googleai"):
        provider = "gemini"
    if provider in ("local", "openaicompatible", "custom"):
        provider = "openai" if not base_url else "custom"
    if provider:
        return provider
    if base_url:
        for name, url in PRESET_URLS.items():
            if base_url.rstrip("/") == url:
                return name
        return "custom"
    for prefix, name in KEY_PREFIXES:
        if key.startswith(prefix):
            return name
    return ""


def gemini_model(environ=None) -> str:
    environ = os.environ if environ is None else environ
    return _env(environ, "GEMINI_MODEL") or DEFAULT_GEMINI_MODEL


def numbered_slots(environ=None) -> Tuple[List[Slot], List[str]]:
    """(the LLM_<n> slots in number order, warnings about unusable ones)."""
    environ = os.environ if environ is None else environ
    numbers = sorted({int(m.group(1)) for k in environ for m in [_SLOT_VAR.match(k)] if m})
    slots, problems = [], []
    for n in numbers:
        name = f"LLM_{n}"
        key = _env(environ, f"{name}_API_KEY")
        base = _env(environ, f"{name}_BASE_URL").rstrip("/")
        model = _env(environ, f"{name}_MODEL")
        provider = _provider_for(_env(environ, f"{name}_PROVIDER"), key, base)
        if provider == "gemini":
            if not key:
                problems.append(f"{name}: a Gemini slot needs {name}_API_KEY")
                continue
            slots.append(Slot(name, "gemini", key, model or gemini_model(environ)))
            continue
        if not provider:
            problems.append(f"{name}: set {name}_PROVIDER or {name}_BASE_URL "
                            f"(the key does not say which service it is for)")
            continue
        base = base or PRESET_URLS.get(provider, "")
        if not base:
            problems.append(f"{name}: unknown provider {provider!r}; set {name}_BASE_URL")
            continue
        if not model:
            problems.append(f"{name}: set {name}_MODEL (e.g. llama-3.3-70b-versatile)")
            continue
        if not key and provider not in ("ollama", "custom"):
            problems.append(f"{name}: set {name}_API_KEY")
            continue
        slots.append(Slot(name, provider, key, model, base))
    return slots, problems


def slots(environ=None, media=False) -> List[Slot]:
    """Every provider to try, in order. ``media``: only those that can take
    video and frames (Gemini)."""
    environ = os.environ if environ is None else environ
    out, _ = numbered_slots(environ)
    if not out:
        # No numbered slots: the classic setup, unchanged.
        import llm_backend
        if llm_backend.active() and not media:
            out.append(Slot("LLM_BASE_URL", "custom", _env(environ, "LLM_API_KEY"),
                            llm_backend.model_name(), llm_backend.base_url()))
    legacy = _env(environ, "GEMINI_API_KEY")
    if legacy and all(s.api_key != legacy for s in out):
        out.append(Slot("GEMINI_API_KEY", "gemini", legacy, gemini_model(environ)))
    return [s for s in out if s.gemini] if media else out


def configured(environ=None) -> bool:
    """True when numbered slots are set (the chain decides who answers)."""
    return bool(numbered_slots(environ)[0])


def gemini_keys(environ=None) -> List[str]:
    """The Gemini keys in failover order."""
    keys = []
    for s in slots(environ, media=True):
        if s.api_key not in keys:
            keys.append(s.api_key)
    return keys


def primary_gemini_key(environ=None) -> Optional[str]:
    keys = gemini_keys(environ)
    return keys[0] if keys else None


def describe(environ=None) -> List[str]:
    """Slot labels for logs and /api/config (never a key)."""
    return [s.label for s in slots(environ)]


# --- calling -------------------------------------------------------------------

def _flaky(error) -> bool:
    """Worth one more try on the same slot: an empty or broken body."""
    msg = str(error)
    return any(t in msg for t in ("empty response body", "did not contain a JSON object",
                                  "Failed to parse Gemini JSON response", "validation error",
                                  "500", "INTERNAL", "RemoteProtocolError"))


def _call_slot(slot: Slot, prompt, schema, gemini_config=None):
    import gemini_worker
    if slot.gemini:
        from google.genai import types as genai_types
        client = gemini_worker.make_plain_client(slot.api_key)
        config = gemini_config or genai_types.GenerateContentConfig(
            response_mime_type="application/json", response_schema=schema)
        response = client.models.generate_content(model=slot.model, contents=prompt,
                                                  config=config)
        gemini_worker.raise_if_blocked(response)
        parsed_obj = getattr(response, "parsed", None)
        if parsed_obj is not None:
            parsed = parsed_obj.model_dump() if hasattr(parsed_obj, "model_dump") else parsed_obj
        else:
            parsed = gemini_worker._parse_json_response_text(
                gemini_worker._get_response_text(response))
        return parsed, gemini_worker._calculate_cost_analysis(response, slot.model)
    import llm_backend
    local = slot.provider in ("ollama", "custom")
    return llm_backend.generate_json(prompt, schema, model=slot.model, url_base=slot.base_url,
                                     api_key=slot.api_key or None,
                                     timeout=None if local else REMOTE_TIMEOUT)


def _rounds():
    """Rounds over the whole list and the pause between them (the same
    settings the Gemini-only path uses)."""
    try:
        rounds = max(1, int(os.environ.get("GEMINI_OVERLOAD_ROUNDS", "") or 4))
    except ValueError:
        rounds = 4
    try:
        pause = max(0.0, float(os.environ.get("GEMINI_OVERLOAD_PAUSE_SECONDS", "") or 60))
    except ValueError:
        pause = 60.0
    return rounds, pause


def with_backup_models(chain: List[Slot]) -> List[Slot]:
    """``chain`` plus Gemini's backup models (GEMINI_FALLBACK_MODELS) on the
    first Gemini key, after every slot the user listed: Google's "high
    demand" spells hit one model at a time."""
    import gemini_worker
    first = next((s for s in chain if s.gemini), None)
    if first is None:
        return list(chain)
    used = {(s.api_key, s.model) for s in chain}
    extra = [Slot(f"{first.name}+backup", "gemini", first.api_key, m)
             for m in gemini_worker.fallback_models(first.model)
             if (first.api_key, m) not in used]
    return list(chain) + extra


def with_lead_models(chain: List[Slot], models) -> List[Slot]:
    """``models`` on the first Gemini key, ahead of ``chain``: a stage that
    wants a stronger model (the story finder) asks it first and still has the
    whole chain behind it when it is busy or out of quota."""
    first = next((s for s in chain if s.gemini), None)
    if first is None or not models:
        return list(chain)
    lead = []
    for m in models:
        if all((s.api_key, s.model) != (first.api_key, m) for s in lead):
            lead.append(Slot(f"{first.name}+lead", "gemini", first.api_key, m))
    rest = [s for s in chain if all((s.api_key, s.model) != (x.api_key, x.model) for x in lead)]
    return lead + rest


def generate_json(prompt, schema, label="step", sleep=time.sleep,
                  call: Callable = None, environ=None, lead_models=(), lead_only=False,
                  rounds=None):
    """``(parsed, cost)`` from the first slot that answers ``prompt`` with
    JSON matching ``schema``.

    Each slot gets one call, plus one retry for a broken body; anything else
    (busy, quota, bad key, retired model, timeout) moves on to the next slot
    at once. When every slot failed on something that passes (busy, quota,
    timeout) the whole list is tried again after a pause, a few rounds. A
    Gemini policy block is tried on the non-Gemini slots, then raised.
    ``lead_models``: Gemini models asked first (``with_lead_models``);
    ``lead_only``: those alone. ``rounds``: overrides GEMINI_OVERLOAD_ROUNDS
    (the pause stays GEMINI_OVERLOAD_PAUSE_SECONDS)."""
    import gemini_worker
    call = call or _call_slot
    chain = with_lead_models(with_backup_models(slots(environ)), list(lead_models or ()))
    if lead_only:
        chain = [s for s in chain if s.name.endswith("+lead")]
    if not chain:
        raise RuntimeError("No AI provider configured: set GEMINI_API_KEY or LLM_1_API_KEY.")
    rounds_default, pause = _rounds()
    rounds = max(1, int(rounds)) if rounds else rounds_default
    dead, blocked, last = set(), None, None
    for round_no in range(1, rounds + 1):
        if round_no > 1:
            print(f"⏳ Every AI provider is busy; waiting {pause:.0f}s before round "
                  f"{round_no}/{rounds} ({label}).", flush=True)
            sleep(pause)
        for i, slot in enumerate(chain):
            if slot.label in dead or (blocked and slot.gemini):
                continue
            for attempt in (1, 2):
                try:
                    result = call(slot, prompt, schema)
                    if i or round_no > 1:
                        print(f"✅ {label}: answered by {slot.label}", flush=True)
                    return result
                except gemini_worker.GeminiBlockedError as e:
                    blocked = e
                    break
                except Exception as e:
                    last = e
                    if attempt == 1 and _flaky(e):
                        sleep(2)
                        continue
                    passing = gemini_worker.is_overload(e)
                    if not passing:
                        dead.add(slot.label)  # a bad key / model will not get better
                    nxt = next((s for s in chain[i + 1:] if s.label not in dead), None)
                    reason = _short(e)
                    print(f"⚠️ {label}: {slot.label} failed ({reason})"
                          + (f" → trying {nxt.label}" if nxt else ""), flush=True)
                    break
        if blocked and all(s.gemini or s.label in dead for s in chain):
            raise blocked
        if all(s.label in dead for s in chain):
            break
    if blocked:
        raise blocked
    raise last or RuntimeError("every AI provider failed")


def _short(error) -> str:
    text = re.sub(r"\s+", " ", str(error)).strip()
    for token in ("503", "429", "RESOURCE_EXHAUSTED", "UNAVAILABLE", "401", "403", "404",
                  "timed out", "Timeout", "DEADLINE_EXCEEDED"):
        if token in text:
            return f"{token}: {text[:90]}"
    return text[:120]
