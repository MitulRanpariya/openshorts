"""Hindi transcripts in Roman letters ("Hinglish"): कुछ भी नहीं -> kuch bhi nahi.

Indian Shorts/Reels captions are written the way people type on WhatsApp:
Hindi in Latin letters, English words in English. Whisper writes Hindi in
Devanagari (told the audio is Hindi) or translates it to English (when it
guesses English, as it did on a Hinglish podcast). TRANSCRIBE_LANGUAGE=
hinglish transcribes as Hindi and then romanizes every word here, keeping
its timestamps, so the karaoke captions stay in sync.

Two passes:
* the AI chain (llm_chain) maps the unique Devanagari words to the spelling
  people actually type ("नहीं" -> "nahi", "फोकस" -> "focus"), a few hundred
  words per call;
* ``romanize_word`` (rules, no network) covers whatever the AI did not
  return, and everything when no AI answers.
Words already in Latin letters (English said in Hinglish) are left alone.
"""
from __future__ import annotations

import re
from typing import Dict, Iterable, List

from pydantic import BaseModel

DEVANAGARI = re.compile("[ऀ-ॿ]")
# A word: Devanagari letters and signs, not the danda (U+0964/5), which is punctuation.
_RUN = re.compile("[\u0900-\u0963\u0966-\u097F\u200c\u200d]+")
BATCH = 100        # words per AI call
PARALLEL = 4       # calls at once: a 15-minute talk has ~300-600 unique words

# --- rules -----------------------------------------------------------------

_VOWELS = {"अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo", "ऋ": "ri",
           "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऑ": "o", "ऍ": "e"}
_MATRAS = {"ा": "aa", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo", "ृ": "ri", "े": "e",
           "ै": "ai", "ो": "o", "ौ": "au", "ॉ": "o", "ॅ": "e"}
_CONSONANTS = {"क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n", "च": "ch", "छ": "chh",
               "ज": "j", "झ": "jh", "ञ": "n", "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh",
               "ण": "n", "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n", "प": "p",
               "फ": "ph", "ब": "b", "भ": "bh", "म": "m", "य": "y", "र": "r", "ल": "l",
               "व": "v", "श": "sh", "ष": "sh", "स": "s", "ह": "h", "ळ": "l",
               "क़": "q", "ख़": "kh", "ग़": "gh", "ज़": "z", "ड़": "d", "ढ़": "dh", "फ़": "f",
               "य़": "y"}
_NUKTA_BASE = {"क": "क़", "ख": "ख़", "ग": "ग़", "ज": "ज़", "ड": "ड़", "ढ": "ढ़", "फ": "फ़", "य": "य़"}
_DIGITS = {chr(0x0966 + i): str(i) for i in range(10)}
_VIRAMA, _NUKTA, _ANUSVARA, _CANDRA, _VISARGA = "्", "़", "ं", "ँ", "ः"
_LABIALS = set("पफबभम")
# The spellings people type for the commonest words, which the rules miss.
COMMON = {"है": "hai", "हैं": "hain", "नहीं": "nahi", "नही": "nahi", "क्या": "kya",
          "मैं": "main", "में": "mein", "मे": "me", "हम": "hum", "तुम": "tum", "आप": "aap",
          "यह": "yeh", "वह": "woh", "वो": "woh", "ये": "ye", "कुछ": "kuch", "भी": "bhi",
          "तो": "toh", "और": "aur", "कि": "ki", "की": "ki", "के": "ke", "का": "ka",
          "को": "ko", "से": "se", "पर": "par", "था": "tha", "थी": "thi", "थे": "the",
          "हो": "ho", "हूँ": "hoon", "हूं": "hoon", "रहा": "raha", "रही": "rahi",
          "रहे": "rahe", "कर": "kar", "करो": "karo", "करना": "karna", "जो": "jo",
          "क्यों": "kyun", "कैसे": "kaise", "कब": "kab", "कहाँ": "kahan", "कहां": "kahan",
          "अगर": "agar", "लेकिन": "lekin", "बहुत": "bahut", "अपने": "apne", "अपना": "apna",
          "सब": "sab", "एक": "ek", "दो": "do", "हाँ": "haan", "हां": "haan", "ना": "na",
          "वाला": "wala", "वाले": "wale", "वाली": "wali", "जब": "jab", "तब": "tab",
          "यार": "yaar", "मुझे": "mujhe", "तुम्हें": "tumhe", "उसको": "usko", "इसको": "isko",
          "चाहिए": "chahiye", "सकते": "sakte", "सकता": "sakta", "मतलब": "matlab"}


def _syllables(word):
    """[(consonant or vowel letter(s), vowel sign or None, explicit)] units."""
    units, i = [], 0
    chars = list(word)
    while i < len(chars):
        ch = chars[i]
        if i + 1 < len(chars) and chars[i + 1] == _NUKTA and ch in _NUKTA_BASE:
            ch = _NUKTA_BASE[ch]
            i += 1
        if ch in _CONSONANTS:
            vowel, nxt = "a", chars[i + 1] if i + 1 < len(chars) else ""
            explicit = False
            if nxt in _MATRAS:
                vowel, explicit = _MATRAS[nxt], True
                i += 1
            elif nxt == _VIRAMA:
                vowel, explicit = "", True
                i += 1
            units.append(["c", _CONSONANTS[ch], vowel, explicit, ch])
        elif ch in _VOWELS:
            units.append(["v", "", _VOWELS[ch], True, ch])
        elif ch in (_ANUSVARA, _CANDRA):
            units.append(["n", "", "", True, ch])
        elif ch == _VISARGA:
            units.append(["h", "h", "", True, ch])
        elif ch in _DIGITS:
            units.append(["d", _DIGITS[ch], "", True, ch])
        i += 1
    return units


def romanize_word(word: str) -> str:
    """Devanagari -> plain Roman Hinglish by rule (schwa deletion included)."""
    core = word.replace("‌", "").replace("‍", "")
    if core in COMMON:
        return COMMON[core]
    units = _syllables(core)
    if not units:
        return word
    # Schwa deletion: the inherent "a" goes at the end of a word and between
    # a vowelled syllable and a following vowelled consonant (कमरा -> kamra).
    cons = [i for i, u in enumerate(units) if u[0] == "c"]
    last_c = cons[-1] if cons else -1
    if last_c >= 0 and not units[last_c][3] and len(units) > 1 and last_c == len(units) - 1:
        units[last_c][2] = ""
    for idx in range(len(units) - 2, 0, -1):
        u, prev, nxt = units[idx], units[idx - 1], units[idx + 1]
        if (u[0] == "c" and not u[3] and nxt[0] == "c" and nxt[2]
                and prev[2] and prev[0] in ("c", "v")):
            u[2] = ""
    out = []
    for idx, (kind, letters, vowel, _explicit, src) in enumerate(units):
        if kind == "n":
            nxt = units[idx + 1][4] if idx + 1 < len(units) else ""
            out.append("m" if nxt in _LABIALS else "n")
        else:
            out.append(letters + vowel)
    text = "".join(out)
    # How people type it: a final long vowel is written short.
    text = re.sub(r"aa$", "a", text)
    text = re.sub(r"ee$", "i", text)
    text = re.sub(r"chh$", "ch", text)
    return text


# --- AI pass ---------------------------------------------------------------

class _Pair(BaseModel):
    hindi: str
    roman: str


class _Pairs(BaseModel):
    pairs: List[_Pair]


PROMPT = """Transliterate each Hindi word below into Roman Hinglish: the spelling Indians
use when they type Hindi on Instagram or WhatsApp.

Rules:
- Common spellings, lowercase: नहीं -> nahi, है -> hai, क्या -> kya, मैं -> main,
  कुछ -> kuch, क्यों -> kyun, बहुत -> bahut, ज़िंदगी -> zindagi.
- English words written in Devanagari get their English spelling: फोकस -> focus,
  फोन -> phone, कॉलेज -> college, सक्सेस -> success.
- Names keep their usual spelling with a capital letter.
- Never translate. Never add or drop words. One answer per input word.

Return JSON: {{"pairs": [{{"hindi": "<word as given>", "roman": "<roman>"}}, ...]}}

Words:
{words}
"""


def ai_map(words: List[str], generate=None) -> Dict[str, str]:
    """{devanagari word: roman} from the AI chain; {} when no AI answers."""
    if not words:
        return {}
    if generate is None:
        import llm_chain
        generate = lambda prompt: llm_chain.generate_json(prompt, _Pairs, label="hinglish")
    chunks = [words[i:i + BATCH] for i in range(0, len(words), BATCH)]

    def one(chunk):
        try:
            parsed, _cost = generate(PROMPT.format(words="\n".join(chunk)))
        except Exception as e:
            print(f"⚠️ [hinglish] AI romanizing failed ({type(e).__name__}: {str(e)[:120]}); "
                  f"using the built-in rules for {len(chunk)} words", flush=True)
            return {}
        wanted, got = set(chunk), {}
        for pair in (parsed or {}).get("pairs") or []:
            hindi = str(pair.get("hindi", "")).strip()
            roman = str(pair.get("roman", "")).strip()
            # One plain word back for one word in; anything else is not trusted.
            if hindi in wanted and roman and not DEVANAGARI.search(roman) \
                    and len(roman.split()) <= 2 and len(roman) <= 4 * len(hindi) + 4:
                got[hindi] = roman
        return got

    out = {}
    if len(chunks) == 1:
        out.update(one(chunks[0]))
        return out
    # The batches are independent: sent together, the whole pass takes as
    # long as one call instead of one call per batch (it sits between the
    # transcript and the moment picker, so every job waits for it).
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=min(PARALLEL, len(chunks))) as pool:
        for got in pool.map(one, chunks):
            out.update(got)
    return out


# --- transcript ------------------------------------------------------------

def _replace_runs(text: str, mapping: Dict[str, str]) -> str:
    def sub(m):
        run = m.group(0)
        return mapping.get(run) or romanize_word(run)
    return _RUN.sub(sub, text).replace("।", ".").replace("॥", ".")


def devanagari_words(transcript) -> List[str]:
    seen, out = set(), []
    for seg in transcript.get("segments") or []:
        texts: Iterable[str] = [w.get("word", "") for w in seg.get("words") or []] or [seg.get("text", "")]
        for text in texts:
            for run in _RUN.findall(str(text)):
                if run not in seen:
                    seen.add(run)
                    out.append(run)
    return out


def romanize_transcript(transcript, generate=None):
    """The transcript with every Devanagari word in Roman Hinglish (timings
    untouched), marked ``script: "latin"``. Fails open: rules alone when the
    AI is not reachable."""
    if not transcript:
        return transcript
    words = devanagari_words(transcript)
    mapping = ai_map(words, generate) if words else {}
    by_ai = sum(1 for w in words if w in mapping)
    for seg in transcript.get("segments") or []:
        for w in seg.get("words") or []:
            w["word"] = _replace_runs(str(w.get("word", "")), mapping)
        seg["text"] = _replace_runs(str(seg.get("text", "")), mapping)
    if "text" in transcript:
        transcript["text"] = _replace_runs(str(transcript["text"]), mapping)
    transcript["script"] = "latin"
    if words:
        print(f"🔤 [hinglish] {len(words)} Hindi words in Roman letters "
              f"({by_ai} by AI, {len(words) - by_ai} by rule)", flush=True)
    return transcript
