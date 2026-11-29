"""Windows installer pieces: the config editor, the install check and the
rules the PowerShell/bash scripts must keep (they cannot run in CI)."""
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import config_set  # noqa: E402

PS1 = (ROOT / "windows" / "ClipForge-Windows.ps1").read_text(encoding="utf-8")
WSL = (ROOT / "windows" / "wsl_setup.sh").read_text(encoding="utf-8")
LAUNCHER = (ROOT / "clipforge.sh").read_text(encoding="utf-8")


# --- tools/config_set.py ------------------------------------------------------

@pytest.fixture
def cfg(tmp_path):
    path = tmp_path / "c.yaml"
    shutil.copy(ROOT / "clipforge.config.example.yaml", path)
    return path


def test_set_keeps_comments_and_parses(cfg):
    import yaml
    before = cfg.read_text().count("#")
    for key, value in (("transcription.whisper_device", "cuda"),
                       ("transcription.whisper_compute", "int8_float16"),
                       ("transcription.whisper_model", "large-v3-turbo"),
                       ("processing.ffmpeg_encoder", "auto"),
                       ("processing.max_concurrent_jobs", "1"),
                       ("processing.clip_workers", "2")):
        assert config_set.main([key, value, "--file", str(cfg)]) == 0
    assert cfg.read_text().count("#") == before
    data = yaml.safe_load(cfg.read_text())
    assert data["transcription"] == {**data["transcription"], "whisper_device": "cuda",
                                     "whisper_compute": "int8_float16",
                                     "whisper_model": "large-v3-turbo"}
    assert data["processing"]["clip_workers"] == 2
    assert data["processing"]["ffmpeg_encoder"] == "auto"


def test_secret_from_stdin_is_never_printed(cfg, monkeypatch, capsys):
    import io
    import yaml
    secret = 'AIzaSy-abc"#def\\x'
    monkeypatch.setattr(sys, "stdin", io.StringIO(secret + "\r\n"))
    assert config_set.main(["llm.gemini.api_key", "--stdin", "--file", str(cfg)]) == 0
    assert config_set.main(["--get", "llm.gemini.api_key", "--file", str(cfg)]) == 0
    out = capsys.readouterr().out
    assert secret not in out and "(hidden)" in out and "(set)" in out
    assert yaml.safe_load(cfg.read_text())["llm"]["gemini"]["api_key"] == secret
    # the same key name elsewhere in the file is untouched
    assert not yaml.safe_load(cfg.read_text())["elevenlabs"]["api_key"]


def test_unknown_key_fails_without_writing(cfg):
    before = cfg.read_text()
    assert config_set.main(["processing.clip_worker", "3", "--file", str(cfg)]) == 1
    assert cfg.read_text() == before


def test_runs_on_the_system_python_without_the_venv(cfg):
    # The Windows installer reads the key state before the venv exists.
    r = subprocess.run(["python3", "-I", str(ROOT / "tools" / "config_set.py"), "--get",
                        "render.voice_focus", "--file", str(cfg)],
                       capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.strip() == "auto"


# --- tools/verify_install.py ---------------------------------------------------

def test_verify_quick_runs_and_reports(capsys):
    import verify_install
    verify_install.RESULTS.clear()
    verify_install.check_python()
    verify_install.check_fonts()
    names = {name for _, name, _ in verify_install.RESULTS}
    assert {"python", "caption fonts"} <= names
    assert ("PASS", "caption fonts") in {(s, n) for s, n, _ in verify_install.RESULTS}


# --- script rules ----------------------------------------------------------------

def test_powershell_script_is_plain_ascii():
    # Windows PowerShell 5.1 reads a BOM-less file as ANSI: anything else breaks.
    assert PS1.isascii()


def test_powershell_never_runs_wsl_through_a_second_shell():
    # "wsl -- cmd" hands the line to the Linux login shell first, which expands
    # $? and $code before bash -lc sees them; -e passes argv as is.
    assert "'--', 'bash'" not in PS1 and "-- bash" not in PS1
    assert "'-e', 'bash'" in PS1


def test_powershell_never_captures_invoke_wsl_output():
    # Assigning or piping it would hide live progress and break the Ubuntu
    # first-run prompts; the exit code travels in $script:WslCode.
    assert not re.search(r"=\s*Invoke-Wsl\b", PS1)
    assert not re.search(r"Invoke-Wsl[^\n]*\|", PS1)


def test_powershell_commands_have_no_double_quotes_inside_bash():
    # Windows PowerShell 5.1 does not escape embedded double quotes for native
    # programs: every bash command is a single-quoted string without any.
    for m in re.finditer(r"Invoke-Wsl '([^']*)'", PS1):
        assert '"' not in m.group(1), m.group(0)


def test_powershell_variables_before_a_colon_are_delimited():
    for line in PS1.splitlines():
        for s in re.findall(r'"[^"]*"', line):
            for v in re.findall(r"\$([A-Za-z_]\w*):", s):
                assert v.lower() in ("env", "script"), line


@pytest.mark.parametrize("text", [WSL, LAUNCHER], ids=["wsl_setup", "clipforge"])
def test_bash_never_pipes_into_grep_q(text):
    code = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))
    assert not re.search(r"\|\s*grep -q", code)


@pytest.mark.parametrize("script", ["windows/wsl_setup.sh", "clipforge.sh"])
def test_bash_scripts_parse(script):
    assert subprocess.run(["bash", "-n", str(ROOT / script)]).returncode == 0


def test_wsl_setup_tunes_the_gpu_config_with_known_keys(cfg):
    keys = set(re.findall(r'"\$\{cfg\[@\]\}" ([a-z_.]+)', WSL))
    assert {"transcription.whisper_device", "processing.ffmpeg_encoder",
            "processing.clip_workers", "llm.gemini.api_key"} <= keys
    text = cfg.read_text()
    for key in keys:
        config_set.get_value(text, key)   # raises when the key is not in the file


def test_launcher_offers_verify_and_update():
    for cmd in ("verify)", "update)", "want_gpu", "gpu_lib_path", "requirements-gpu.lock"):
        assert cmd in LAUNCHER


def test_started_services_survive_the_callers_session_ending(tmp_path):
    # WSL ends every process left in a wsl.exe call's session when the call
    # returns: "start" must leave the app in sessions of its own, with PID
    # files that name the services themselves.
    spawn = re.search(r"^spawn\(\) \{.*?^\}", LAUNCHER, re.S | re.M).group(0)
    lib = tmp_path / "spawn.sh"
    lib.write_text(f'RUN="{tmp_path}"\n{spawn}\n')
    sidfile = tmp_path / "sid"
    subprocess.run(["setsid", "bash", "-c",
                    f'echo $$ >"{sidfile}"; source "{lib}"; spawn svc "{tmp_path}" sleep 60'],
                   check=True, timeout=20)
    subprocess.run(["pkill", "-TERM", "-s", sidfile.read_text().strip()])
    pid = int((tmp_path / "svc.pid").read_text())
    try:
        import time
        time.sleep(0.5)
        assert Path(f"/proc/{pid}").exists(), "the service died with the caller's session"
        assert Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")[0] == b"sleep"
        assert int(Path(f"/proc/{pid}/stat").read_text().split(")")[1].split()[3]) == pid  # own session
    finally:
        subprocess.run(["kill", str(pid)])


def test_launcher_starts_both_services_through_spawn():
    code = "\n".join(ln for ln in LAUNCHER.splitlines() if not ln.lstrip().startswith("#"))
    assert "spawn backend " in code and "spawn frontend " in code
    assert not re.search(r"nohup [^\n]*&\s*$", code, re.M)   # no bare background nohup left
