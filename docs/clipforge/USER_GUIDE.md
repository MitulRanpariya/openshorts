# ClipForge Studio — User Guide

ClipForge is your self-hosted podcast clipping studio, built on OpenShorts. It:

1. reads the **whole** episode: transcript, a summary, topic segments and question/answer spans;
2. picks the strongest **self-contained** moments, cut on whole sentences, each with a score you can understand;
3. renders finished **1080×1920** Shorts: face-aware framing, captions, a hook, cleaned-up speech audio at −14 LUFS;
4. checks every file automatically (PASS / WARN / FAIL);
5. lets you add **your own value**: an intro or context card, your voiceover, your logo, a source credit and an outro;
6. uploads to **your YouTube channel**, by hand or automatically, private by default;
7. shows how your uploaded clips perform, using only real metrics from YouTube.

> Honest limits: no tool can guarantee views, monetisation or freedom from Content ID claims. The
> parts that genuinely help a channel are picking strong moments and adding your own commentary
> or context. ClipForge makes both fast; the editorial judgement stays yours.

> **Windows 11 + NVIDIA GPU?** Follow [WINDOWS_SETUP.md](WINDOWS_SETUP.md) instead of
> section 1: one script installs and runs everything (WSL2 + CUDA).

---

## 1. First-time setup (once)

Requirements:
- Linux or macOS
- Python via [`uv`](https://docs.astral.sh/uv/)
- `ffmpeg` (with libass)
- Node.js 20+
- about 6 GB of disk space

```bash
cd /home/mitul/clipper/openshorts
./clipforge.sh setup
```

`setup` does the following:
- creates `.venv` with Python 3.11;
- installs the CPU builds of the ML stack (Whisper, YOLO, MediaPipe, TransNetV2);
- installs `deno`, which yt-dlp needs for YouTube;
- installs the dashboard packages;
- creates `clipforge.config.yaml` from the example.

## 2. The one config file: `clipforge.config.yaml`

Every key and setting lives in this file.
- It is git-ignored and only you can read it (permissions 600). Never commit it.
- `clipforge.config.example.yaml` documents every key.
- A real environment variable or `.env` with the same meaning overrides the file.

The minimum you need:

```yaml
llm:
  gemini:
    api_key: "your-gemini-key"     # https://aistudio.google.com/app/apikey
```

The most useful settings:

| Section | Key | What it does |
|---|---|---|
| `llm.openai_compatible` | `base_url`, `model`, `api_key` | Use OpenAI, OpenRouter or a local Ollama for clip picking instead of Gemini (layout and vision still use Gemini) |
| `render` | `quality_preset: hd` | Fixed 1080×1920, high-quality encode, 48 kHz audio. `legacy` gives the original OpenShorts output |
| `render` | `speech_cleanup`, `loudness_normalize` | Rumble filter, light denoise, gentle compression, −14 LUFS |
| `render` | `quality_checks` | Automatic QC report for every clip |
| `clips` | `min_seconds`, `max_seconds` | Clip length band (default 15–60 s; Shorts allow up to 180) |
| `clips` | `source_map`, `sentence_boundaries` | Whole-episode context and sentence-exact cuts (both on) |
| `branding` | `logo_path`, `outro_text`, `credit_text`, `accent_color` | Defaults for the "finish short" packaging |
| `branding` | `auto_package`, `auto_intro_card` | Package every clip automatically |
| `processing` | `max_concurrent_jobs: 1`, `clip_workers: 2` | Right for a CPU-only laptop |
| `processing` | `job_retention_seconds` | How long jobs stay on disk (30 days is set) |
| `youtube` | see §7 | Direct upload and auto-upload |
| `rights` | `default_category` | Your standing declaration for sources (see §6) |
| `elevenlabs`, `fal`, `upload_post` | `api_key` | Optional: dubbing, AI Shorts, posting through Upload-Post |

Restart after editing: `./clipforge.sh restart`.

## 3. Start, stop, status

```bash
./clipforge.sh start      # prints the URL; open  http://127.0.0.1:<port>/#app
./clipforge.sh status     # ports, PIDs, YouTube connection
./clipforge.sh logs       # follow the backend log
./clipforge.sh stop       # stops only what the script started
```

The default ports are 8000 (backend) and 5175 (dashboard). If a port is busy (another project), the
next free one is used; nothing else is touched. To choose ports yourself:
`BACKEND_PORT=18765 FRONTEND_PORT=15195 ./clipforge.sh start`.

## 4. Making clips

1. Open the dashboard at the `#app` URL and go to **Clip Generator**.
2. Paste a YouTube link (or upload a file).
3. Under the link, pick the **content category**, the **caption style**, its **size** and its **position** (see 4.1). Optionally open **advanced options** for clip count, length, hook style and layout. Then start.
4. Processing time on this laptop (CPU): about 20–25 minutes for a 30-minute podcast (download, transcription, picking, rendering), plus about 1 minute per clip when voice focus separates a music bed. Progress shows live.

### 4.1 Category, caption style, size, position (before generating)

**Content category.** One tile tunes the whole job for a genre:

| Category | Clip length | What the AI hunts for | Ends on | Audio | Captions ★ | Hook |
|---|---|---|---|---|---|---|
| Podcast / Interview | 20–60 s | hot takes, stories with a turn, confessions | complete thought | voice focus | Hormozi | match captions |
| Business / Finance | 30–60 s | numbers, frameworks, money mistakes | complete thought | voice focus | Hormozi | match captions |
| Motivation | 15–45 s | quotable lines, emotional peaks | the payoff line | voice focus | Karaoke fill | match captions |
| Education | 30–60 s | aha facts, myth-busts, one how-to step | the full answer | voice focus | Ali Abdaal | match captions |
| Spiritual | 25–60 s | teaching climaxes, scripture, stories with a lesson | the full lesson | voice focus | Karaoke fill | match captions |
| Comedy / Stand-up | 20–50 s | self-contained bits, crowd work | 2–4 s after the laugh | keeps laughter | MrBeast | match captions |
| Gaming / Streamer | 15–40 s | clutches, fails, rage, reactions | the play + reaction | keeps game sound | Neon (85 %) | match captions |
| IRL / Just Chatting | 15–40 s | chat moments, confrontations | the reaction | keeps ambience | MrBeast | match captions |
| Sports | 10–35 s | big plays, calls, celebrations | play + celebration | keeps crowd | MrBeast (85 %) | match captions |
| Tech / AI | 20–50 s | demos, capabilities, hot takes | the demo result | voice focus | Ali Abdaal | match captions |
| News / Commentary | 20–60 s | heated exchanges, rebuttals | a full sentence | voice focus | TikTok box | match captions |
| Reaction | 15–35 s | the reactor's peak moment | the reaction | keeps ambience | MrBeast | match captions |
| Vlog / Lifestyle | 20–45 s | story beats, reveals, travel moments | the reveal | keeps ambience | Gadzhi | match captions |
| Music / Performance | 15–35 s | drops, vocal runs, the chorus | a phrase boundary | untouched mix | Karaoke fill | match captions |

For the chosen category:
- the AI prompts get a brief for that genre: what goes viral, how to open, where to end, what to avoid;
- the six score dimensions are weighted for it (a gaming clip ranks on hook and payoff, an explainer on value);
- action categories (gaming, IRL, sports, reaction, music) cut on word boundaries instead of sentence ends;
- talking categories get a small **punch-in zoom** on emphasis beats.

**Auto** changes nothing. Anything you set yourself wins over the category: length, hook style (anything other than "Category default"), caption style, size and a layout other than Auto. API and MCP jobs that send no category use `clips.category` from the config.

**Caption style.** The gallery shows the 10 most copied short-form looks first: Bold Pop (default), Hormozi, MrBeast, Karaoke fill, Box highlight, TikTok box, Ali Abdaal, Gadzhi, Neon gaming and One word. **All 13 styles** adds Lime box, Clean and Cine. The style recommended for the category is marked ★ and selected automatically until you pick one yourself. The dashboard remembers your choices.

**Keyword colours.** For each clip the AI names 1–4 punch words (a number, a name, the key word). Those words are coloured in the captions, e.g. green for Bold Pop, Hormozi and MrBeast, yellow for the box styles and pink for Neon. Clean, Cine, Gadzhi and One word stay single-colour. Turn this off with `render.polish: false`.

**Caption size.** 30–160 % of the style's designed size (shortcuts: tiny 45 %, small 70 %, as designed, big 125 %). Bigger text puts fewer words on a line.

**Caption height.** A slider from 4 % (top edge) to 96 % (bottom edge): where the middle of the caption line sits, measured from the top. Shortcuts: top 14 %, middle 50 %, **safe lower 66 %** (the default: above the TikTok/Reels/Shorts buttons), bottom 80 %, very bottom 90 %.

**Hook title.** Each clip gets the AI's hook line for its first 5 seconds (untick **hook on every clip** to turn it off):
- **Style.** **Match captions** (the default) copies the caption style you picked: its font, colours, outline and case, with no box. Two sentences ("It's easy to win now. Here's why.") go on two lines, the second in the caption's highlight colour. Other box-less looks: Bold, MrBeast, Neon, Clean, Yellow, Outline, Outline+. The boxed ones (Pills, White/Dark/Yellow/Red card) are still there.
- **Size.** 50–160 %.
- **Height.** The same kind of slider (4–92 %, default **16 %** = top). **auto (off faces)** puts it wherever it covers no face and no caption.

The preview next to the sliders shows the hook and the captions where they will land. Every hook can be changed later from the clip's **hook** button (text, style, font, height, size, duration).

**Spoken language.** Under the style picker:
- **Auto-detect** (the default): Whisper guesses from the first 30 seconds.
- **Hinglish (Roman):** for Hindi/Hinglish videos. The speech is transcribed as Hindi, then every Hindi word is written in Roman letters the way people type it ("kuch bhi nahi ho raha"); English words keep their English spelling. Titles and hooks come back in Hinglish too.
- **Hindi (देवनागरी)** and **English** force that language.

Pick the language for mixed Hindi/English videos: left on auto, Whisper may decide "English" and translate the Hindi parts instead of writing what was said.

You can still restyle any finished clip from its **subtitles** button. The same styles are there, and a hook edit or recut keeps the look the job was made with.

**Perfect story finder (switch, off by default).** Above the language choice. Off, clips are picked the standard way: the transcript is cut into ~90-second windows and the best 15-60 s moment inside each good window becomes a clip. The sentences are complete, but a clip can be a slice of a longer discussion. On, each clip is one whole story, cut the way an editor does it by hand:
- it starts where the subject starts (the question, the claim, the first line of the story) and ends right after the payoff;
- it stays on that one subject;
- it aims for 25-45 seconds and is never over your maximum (60 s unless you set another in advanced options);
- a story that is longer is tightened with jump cuts: the side remarks and repeats are cut out, the setup and the payoff stay. The clip editor shows those pieces, and you can change them there.

Every answer is checked before a clip is made: a story that is too long, too short or cut too much is sent back once to be tightened, and dropped if it still does not fit. When fewer stories pass than the video needs (3 for a 10-minute video), the standard picker adds its best clips that do not overlap them; when no AI answers the story step, the job runs as if the switch were off.

Model: Gemini 3.6 Flash is asked first, then 3.8 Flash (same price, ~$0.02 per 15 minutes of video). When both are busy it waits 20 s and asks once more, then uses your usual AI keys (`LLM_1_...`, Flash-Lite). Change it with `clips.story_model` in the config (`default` = your usual keys only), and make the switch start on with `clips.story_finder: true`.

### 4.2 Voice focus (music under the speaker)
Many podcasts and talks are published with background music mixed into the voice track. On a phone, the music then sounds fine and the voice sounds quiet.

When **voice focus** is on (`render.voice_focus: auto`, the default), each clip's audio goes through these steps before anything else:
1. An AI model (Demucs) separates the voice from everything else.
2. If a music bed sits within 20 dB of the voice, it is turned down by `render.music_duck_db` (12 dB by default).
3. The usual speech clean-up and loudness pass run on the voice-forward mix.

A clean recording is left as it is.

On the test podcast, the music sat 12.5 dB under the voice in the source and 10.8 dB in the old clips. Voice focus brings it to about 25 dB under.

Settings and cost:
- Gaming, sports, comedy, IRL, reaction and music turn voice focus off, so game sound, crowd and laughter stay.
- It costs about 1 minute of CPU per 45-second clip.
- `on` forces it for every clip; `off` disables it.
- The clip's metadata records what happened (`voice_focus`: levels before and after, seconds taken).

### 4.3 Finishing polish
Every clip's cut gets a subtle grade: slightly more contrast and colour, plus a light sharpen. It is applied once, on the file every later step reads, so hooks, captions and re-burns never stack it. Turn it off with `render.polish: false`.

How the clips are chosen:
1. One extra AI call builds a **source map** of the whole episode: summary, participants, topics and Q&A.
2. Every 90-second window is **scored**, and the best ones are shortlisted across the whole episode.
3. The **detail pass** sees timed sentences and picks exact clips. It rates each clip 0–10 on six things: hook, stands alone, payoff, value, emotion and ending.
4. **Deterministic clean-up** (no AI involved):
   - edges move to whole sentences;
   - a question is kept together with its answer;
   - a clip that opens on "and / so / he…" gets its setup sentence;
   - repeated stories and overlaps are removed;
   - whatever still looks wrong is flagged.

### Where your clips are
- **In the dashboard:** the clip cards appear under the job in **Clip Generator** as each clip finishes. Earlier jobs are listed in the job history on the same page; open one to see its clips again. Each card plays the clip and has **download** (the clip) and **final short** (the packaged version, once you made one).
- **On disk:** `output/<job_id>/` inside the project folder. The clips are the `.mp4` files there:
  - `…_clip_1.mp4`, `…_clip_2.mp4`: the clean vertical clips;
  - files with a prefix before that name (hook and caption versions): what the card plays and downloads;
  - `final_….mp4`: packaged shorts from **finish short**.
- Jobs stay for `processing.job_retention_seconds` (30 days as configured), then they are deleted. Download or upload what you want to keep.

### Hindi and Hinglish podcasts
Pick **Hinglish (Roman)** under *spoken language* to get captions, titles and hooks in Roman letters ("kuch bhi nahi"), the usual style for Indian Shorts and Reels (section 4.1). With **Hindi**, the speech is transcribed in Devanagari. Sentences end on `।` as well as `. ! ?`, captions and cards use a Devanagari font installed on the system (e.g. Noto Sans Devanagari), and titles are written in the language of the episode. The "starts mid-thought" word check is English-only; the sentence and pause checks apply to every language.

## 5. Reviewing and finishing a clip (the clip card)

Each card shows:
- **viral NN/100**: the model's estimate blended with the six score dimensions (the breakdown is shown under the title);
- **orange flags** such as "ends mid-sentence" or "may start mid-thought": check these before publishing;
- **qc PASS / WARN / FAIL**: hover to see the reasons. A FAIL clip is never auto-uploaded;
- **keep / reject / pin**: your decision, saved with the job;
- **edit clip, reframing, subtitles, edit hook, pro mode, dub voice**: the existing OpenShorts editor tools.

**Finish short**, which is where your own value goes in:
- an intro or context card (title plus a context line) over a blurred frame;
- your voiceover, placed one of three ways:
  - **Intro**: plays over the card;
  - **Over clip**: starts at a set second, with the podcast audio ducked under your voice;
  - **Outro**: plays at the end;
- your logo in a corner;
- a source credit line;
- an outro / call-to-action card.

Finish short creates a separate `final_…mp4` file with its own QC report. The original clip stays editable.
Use **download** for the plain clip, or **final short** for the packaged one.

## 6. Source rights (needed before public uploads)

In the YouTube dialog, set **source rights** once per video. This is your own declaration; nothing is checked automatically.

| Category | Meaning | Public / scheduled upload |
|---|---|---|
| I own it | your own podcast or recording | allowed |
| Licensed / permission | written permission from the rights holder | allowed |
| Creative Commons | give the licence (e.g. "CC BY 4.0") and the attribution text | allowed (NC/ND refused for monetised use; attribution required) |
| Public domain | | allowed |
| Not sure | | private / unlisted only |

`rights.default_category` in the config sets a standing default for jobs without a record. For example, `own` if you only ever clip your own show.
The attribution text is added to every description automatically.

Know these limits:
- Permission does **not** prevent a Content ID claim.
- For third-party Shorts **over 60 s**, a claim blocks the Short worldwide. The dialog warns you.
- Reused-content monetisation rules still apply. Your intro, commentary and voiceover are what make an edit your own.

## 7. YouTube upload

### 7.1 Create your OAuth client (once, about 10 minutes)
1. Go to <https://console.cloud.google.com/> and create a project, e.g. "ClipForge".
2. In **APIs & Services → Library**, enable **YouTube Data API v3** and **YouTube Analytics API**.
3. Under **Google Auth Platform → Branding**, set the app name and your e-mail. Under **Audience**, choose **External**, then add your own Google account under **Test users**.
4. Under **Clients → Create client → Desktop app**, click **Download JSON**.
5. Save the file as `/home/mitul/clipper/openshorts/.clipforge/youtube_client.json`. The `.clipforge/` folder is git-ignored.
6. In `clipforge.config.yaml`:
   ```yaml
   youtube:
     oauth_client_file: .clipforge/youtube_client.json
   ```
7. Connect:
   ```bash
   ./clipforge.sh youtube-auth
   ```
   A browser opens. Sign in with the account that owns the channel. You may see "Google hasn't verified this app": choose **Advanced → Go to ClipForge**. Then allow access.
   The token is stored in `.clipforge/youtube_token.json` (mode 600) and is never sent to the browser.

Two Google rules to know before you rely on uploads:
- **Testing-mode tokens expire after 7 days.** While the app's publishing status is "Testing", the connection lasts 7 days and you rerun `youtube-auth`. Switch **Audience → Publish app** to "In production". An unverified personal app is fine for your own account, and then the token keeps working.
- **New API projects upload as private only, until audited.** YouTube locks videos uploaded by an API project that hasn't been audited to private, however you set them. To publish publicly from ClipForge, request the free **YouTube API Services audit** (Google's "YouTube API Services – Audit and Quota Extension" form) for your project. Until then:
  - upload as private and switch to public in YouTube Studio; or
  - use the Upload-Post route (`upload_post.api_key`), which the original OpenShorts already supports.

### 7.2 Uploading by hand
On a clip card, click **youtube**. In the dialog:
1. The dialog drafts 4 title options, a description (with your credit) and hashtags from the clip's own transcript. Edit them as you like.
2. Choose privacy (default private), or pick a date and time to schedule.
3. Click **upload**.

Retrying never creates a duplicate: each file has a publish record. A broken upload resumes where it stopped.

### 7.3 Auto-upload
```yaml
youtube:
  auto_upload: true
  privacy: private              # or unlisted / public (public needs rights, see §6)
  schedule_times: ["18:00"]     # optional: one slot per clip, day by day
  timezone: Asia/Kolkata
  max_per_job: 3                # best N clips per video
  min_score: 60
  require_keep: false           # true = only clips you mark keep/pin, uploaded when you click
  use_final: true               # prefer the packaged final short
  max_per_day: 6                # quota guard: an upload costs ~1,600 of 10,000 daily API units
```

When a job finishes, the best clips are uploaded:
- rejected clips and QC FAILs are skipped;
- pinned clips go first.

Scheduled or public publishing only happens when the job's rights allow it; otherwise clips go up private. The result appears in the job log and on the clip card.

## 8. Performance

**Frame rate.** Talking categories (podcast, business, motivation, education, spiritual, comedy, IRL, tech, news, reaction, vlog, and Auto) render at **30 fps**: the same look on a phone, about half the decode and encode work per clip. Gaming, sports and music keep the source's rate (60 fps). `render.max_fps` in the config overrides it (`30`, `60`, or `0` = always the source's rate). The download keeps the best resolution either way.

**Transcription on a GPU** decodes 8 segments at once (`transcription.batch_size`, about 2–4x faster than one at a time; `0` turns it off).

### More AI keys, tried in order (failover)

When Gemini is busy ("503 high demand") or a key's free quota runs out, ClipForge can move to another key or provider on its own. Add numbered keys to the `.env` file next to the config (on Windows: `\\wsl.localhost\Ubuntu-24.04\home\<you>\openshorts\.env`, in Notepad), then restart:

```
LLM_1_API_KEY=AIza...            # Gemini key (the provider is found from the key)
LLM_2_API_KEY=AIza...            # a second Gemini key, another Google account
LLM_3_API_KEY=gsk_...            # Groq (free tier)
LLM_3_MODEL=llama-3.3-70b-versatile
LLM_4_PROVIDER=openrouter
LLM_4_API_KEY=sk-or-...
LLM_4_MODEL=google/gemini-2.5-flash
LLM_5_BASE_URL=http://localhost:11434/v1   # any OpenAI-compatible server (Ollama ...)
LLM_5_MODEL=qwen2.5:14b
```

- They are tried **in number order**. A busy, out-of-quota, refused or retired one hands the same request to the next at once; a bad key is not asked again during that request. When all of them are busy, the list is tried again after a minute (up to 4 rounds).
- Per slot: `_API_KEY`, `_MODEL` (required except for Gemini, which uses `llm.gemini.model`), `_PROVIDER` (gemini, openai, openrouter, groq, deepseek, mistral, together, cerebras, xai, ollama; found from the key when left out) and `_BASE_URL` (any OpenAI-compatible server).
- **Which steps can use which keys:** picking the moments and Hinglish romanizing use every slot. Steps that send video or frames to the AI (layout picker, silent-video pass, burned-subtitle check) need Gemini, so they move between your Gemini keys only.
- Without numbered keys nothing changes: `llm.gemini.api_key` works as before. A Gemini key in the config that is not in the list is tried last.
- The job log names the slot that answered (e.g. `✅ clip selection: answered by LLM_3 groq/llama-3.3-70b-versatile`), never the key.

**Settings → YouTube · ClipForge** shows:
- the connection state and today's upload count;
- a **refresh metrics** button.

Metrics come only from the official APIs: views, likes, comments, average view duration, average % viewed and subscribers gained. A metric YouTube does not return is shown as **unavailable**.

The groups (duration band, strongest score dimension, packaged or plain, flagged or clean) are averages over your own uploads, with sample sizes. They describe your channel; they don't prove why a clip did well.
Analytics normally arrive 1–2 days after upload.

## 9. Testing without API keys

```bash
.venv/bin/python tools/stub_llm_server.py --port 18766 &
CLIPFORGE_CONFIG=/nonexistent LLM_BASE_URL=http://127.0.0.1:18766/v1 LLM_MODEL=stub \
RENDER_PRESET=hd AUTO_HOOK=1 .venv/bin/python -u main.py -i some_video.mp4 -o /tmp/out
./clipforge.sh test          # backend tests + dashboard lint + build
```

## 10. Troubleshooting

| Problem | Fix |
|---|---|
| "Gemini API Key Missing" banner | `llm.gemini.api_key` in the config, then `./clipforge.sh restart` |
| YouTube link download fails | `deno --version` must work; for age-restricted or members-only videos, add `youtube.download_cookies_file` (only for content you may use) |
| Very slow | CPU-only is slow: ~1–2 min per clip plus transcription. Keep `max_concurrent_jobs: 1`. An NVIDIA GPU (README §5) is ~8× faster |
| QC WARN "loudness" | A quiet or very dynamic source: check the clip; `speech_cleanup` is on by default |
| QC FAIL | The file is broken (wrong size, black, silent, decode errors): re-render the clip (reframing → save, or subtitles → apply) |
| YouTube "not connected" after a week | The consent screen is still in Testing: publish it (§7.1) and run `youtube-auth` again |
| Uploads always private | The API project isn't audited yet (§7.1) |
| Port already in use | Nothing to do: `start` picks the next free port and prints it |

Where things are:
- Jobs: `output/<job_id>/`. Each holds `<title>_metadata.json` (clips, scores, source map, rights, review, uploads), the clips, `final_*` files and `*.qc.json` reports.
- Logs: `.clipforge/run/backend.log`.
