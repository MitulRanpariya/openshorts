# ClipForge on Windows 11 with an NVIDIA GPU

ClipForge runs inside **WSL2**: a real Ubuntu Linux that Windows runs for you. It's the same system ClipForge is built and tested on, and it uses your NVIDIA card through the normal Windows driver. You use ClipForge from your usual Windows browser. One PowerShell script does everything: `windows/ClipForge-Windows.ps1`.

What the GPU speeds up:
- **Whisper transcription:** large-v3-turbo on CUDA.
- **Voice focus:** Demucs on CUDA.
- **Object and face tracking:** YOLO on CUDA.
- **Video encoding:** NVENC.

Everything else works exactly as on Linux.

---

## 0. What you need

| | |
|---|---|
| Windows | Windows 11 (or Windows 10 22H2), updated |
| GPU | NVIDIA RTX with driver **580 or newer** (tested target: RTX 3050 Laptop, 4 GB) |
| Disk | **40 GB free** on `C:` (AI libraries about 8 GB, models, plus your videos) |
| Internet | about 7 GB of downloads the first time |
| Key | your Gemini API key (https://aistudio.google.com/app/apikey) |

---

## 1. Update the NVIDIA driver (5 minutes)

1. Open the **NVIDIA App** (or GeForce Experience) and go to **Drivers**, then install the latest **Game Ready** or **Studio** driver. Without the app, use https://www.nvidia.com/en-us/drivers/ and pick your GPU (e.g. *GeForce RTX 3050 Laptop GPU*).
2. Restart Windows.
3. Check it: open **PowerShell** and run
   ```powershell
   nvidia-smi
   ```
   The top line must show `Driver Version: 580.xx` or higher.

## 2. Check that virtualization is on (1 minute)

Open **Task Manager** (Ctrl+Shift+Esc), go to **Performance**, then **CPU**. You should see **Virtualization: Enabled**.

If it says *Disabled*, turn it on in the laptop BIOS:
1. Restart, and press **F2** while the Lenovo logo shows.
2. Go to **Configuration** and set **Intel Virtual Technology** (or **AMD SVM**) to **Enabled**.
3. Press **F10** to save and exit.

## 3. Download the setup script (1 minute)

Open **PowerShell** (Start menu, type `PowerShell`, Enter) and paste:

```powershell
New-Item -ItemType Directory -Force "$HOME\ClipForge" | Out-Null
Set-Location "$HOME\ClipForge"
Invoke-WebRequest "https://raw.githubusercontent.com/MitulRanpariya/openshorts/feat/clipforge-studio/windows/ClipForge-Windows.ps1" -OutFile ClipForge-Windows.ps1
```

## 4. Run setup (first time 20–40 minutes, mostly downloads)

The **first** run needs administrator rights, because it installs WSL:

1. Start menu: type `PowerShell`, right-click **Windows PowerShell**, then **Run as administrator**.
2. Paste:
   ```powershell
   Set-Location "$HOME\ClipForge"
   powershell -NoProfile -ExecutionPolicy Bypass -File .\ClipForge-Windows.ps1 setup
   ```

What happens:

| Step | What you do |
|---|---|
| Checks Windows, free disk, NVIDIA driver | nothing (it stops with a clear message if something is missing) |
| Installs WSL2 | if it says **RESTART WINDOWS NOW**: restart, open PowerShell again (administrator not needed any more), run the **same two lines** again |
| Installs Ubuntu 24.04 | Ubuntu asks for a **username** (lowercase) and a **password** (typing is invisible, that's normal). At the line ending in `$`, type `exit` and press Enter |
| Downloads ClipForge into Ubuntu (`~/openshorts`) | nothing |
| System packages, ffmpeg 8 with NVENC, Node.js 22, fonts | nothing |
| Asks for your **Gemini API key** | paste it and press Enter (input is hidden) |
| Python + CUDA AI stack, dashboard (biggest step) | wait 10–25 minutes |
| Tunes the config for your GPU (see section 8) | nothing |
| **Full check**: GPU, CUDA, Whisper on GPU, NVENC, Gemini key, a test caption render | every line should be `ok` or `info`; a `FAIL` line says what to fix |
| Creates desktop icons and opens ClipForge in your browser | start clipping |

Setup is **safe to run again** at any time. It checks every step and only redoes what's missing or broken. Use it to repair an install too.

## 5. Every day

- Double-click the **ClipForge** desktop icon. A window opens, the dashboard opens in your browser (`http://localhost:5175/#app`, or the next free port), and the window shows the live log.
- **Keep that window open** while you use ClipForge. Close it, or press **Ctrl+C** in it, to stop.
- **ClipForge Clips Folder** icon: your clips in Explorer (`\\wsl.localhost\Ubuntu-24.04\home\<you>\openshorts\output`). The finished clips are the `subtitled_…` files. You can drag them anywhere.

All commands (run in the `ClipForge` folder):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\ClipForge-Windows.ps1 <command>
```

| Command | What it does |
|---|---|
| `setup` | first install, or repair |
| `start` | start and open the browser (the desktop icon does this) |
| `stop` / `restart` | stop or restart ClipForge |
| `status` | running or not, ports, version |
| `logs` | follow the backend log (useful when reporting a problem) |
| `update` | get the latest version, install what changed, run the full check (the **ClipForge Update** icon) |
| `verify` | the full check again |
| `output` | open the clips folder |
| `shell` | a Linux terminal in the ClipForge folder |

## 6. Getting fixes (update)

When a fix is pushed to the repository, double-click **ClipForge Update**, or run the `update` command. It:
1. stops ClipForge;
2. pulls the new code;
3. reinstalls only what changed;
4. runs the full check;
5. updates the PowerShell script itself.

Then start ClipForge again with the desktop icon. Your config, your Gemini key and your clips are kept.

## 7. Reporting a problem

Paste these into the chat:
1. what you did, and what you expected;
2. the error shown in the dashboard (or a screenshot);
3. the output of the `verify` command;
4. the last part of the log: run `logs`, reproduce the problem, copy the last ~50 lines (Ctrl+C to stop following).

## 8. Settings

The config file lives inside Ubuntu. Open it in Notepad from Explorer:
`\\wsl.localhost\Ubuntu-24.04\home\<you>\openshorts\clipforge.config.yaml`
Restart ClipForge after editing it (the `restart` command).

Setup writes these GPU values for you:

| Key | Value | Why |
|---|---|---|
| `transcription.whisper_device` | `cuda` | Whisper on the GPU |
| `transcription.whisper_model` | `large-v3-turbo` | best captions (Hindi/Hinglish too), fast on GPU |
| `transcription.whisper_compute` | `int8_float16` | keeps Whisper near 1 GB of VRAM (fits 4 GB cards) |
| `processing.ffmpeg_encoder` | `auto` | NVENC when it works, x264 otherwise |
| `processing.max_concurrent_jobs` | `1` | one video at a time on a 4 GB card |
| `processing.clip_workers` | `2` (`3` on 8 GB+ cards) | clips rendered in parallel |

If you ever see `CUDA out of memory`, set `processing.clip_workers: 1` and restart.

YouTube sometimes asks "Sign in to confirm you're not a bot". In that case, export your YouTube cookies (a *cookies.txt* browser extension, Netscape format). Save the file next to the config in the Ubuntu folder, and set `youtube.download_cookies_file: cookies.txt`.

## 9. Troubleshooting

| Problem | Fix |
|---|---|
| `NVIDIA driver ... is too old` | Section 1, then run `setup` again |
| `WSL could not be installed` / virtualization error | Section 2 (BIOS), then `setup` again |
| `verify`: `PyTorch CUDA FAIL` or no GPU in WSL | update the NVIDIA driver; in PowerShell run `wsl --update` then `wsl --shutdown`; run `setup` again |
| `verify`: `NVENC hardware encoding` warn | clips still work, encoded on the CPU (a little slower). Usually fixed by a newer NVIDIA driver plus `wsl --update` |
| `verify`: `Gemini API FAIL` | check the key (section 8 file, `llm.gemini.api_key`). "503 high demand" is Google being busy: ClipForge retries and switches to backup models by itself |
| Browser shows nothing at the address | wait 10 s and refresh; check the ClipForge window for errors; `restart` |
| A job fails right after "Downloading" | YouTube bot check: cookies (section 8), or upload the video file instead |
| Disk filling up | delete old jobs in `output`; Ubuntu's disk file shrinks only after `wsl --shutdown` plus a compact (ask in chat) |
| Anything else | section 7 |

Uninstall: in PowerShell, run `wsl --unregister Ubuntu-24.04`. This deletes Ubuntu, ClipForge and all clips inside it. Then delete the `ClipForge` folder and the desktop icons.
