<#
ClipForge on Windows 11 with an NVIDIA GPU.

The app runs inside WSL2 (Ubuntu 24.04, Linux inside Windows) - the same
system it is built and tested on - and uses your NVIDIA card through the
Windows driver. You use it from your normal Windows browser.

  First time (and to repair):  ClipForge-Windows.ps1 setup
  Every day:                   ClipForge-Windows.ps1 start     (or the Desktop icon)
  Other commands:              stop | restart | status | logs | update | verify | output | shell | help

Run with:
  powershell -NoProfile -ExecutionPolicy Bypass -File .\ClipForge-Windows.ps1 setup

Full guide: docs/clipforge/WINDOWS_SETUP.md in the repository.
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet('setup', 'start', 'stop', 'restart', 'status', 'logs', 'update',
                 'verify', 'output', 'shell', 'help')]
    [string]$Command = 'help',
    [string]$Branch = 'feat/clipforge-studio',
    [string]$Distro = 'Ubuntu-24.04',
    [switch]$AllowCpu
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2

$RepoUrl = 'https://github.com/MitulRanpariya/openshorts.git'
$MinDriverMajor = 580          # CUDA 13 (the PyTorch build the app pins) needs R580+
$MinFreeGB = 40
$ScriptPath = $MyInvocation.MyCommand.Path

# wsl.exe prints UTF-16 unless told otherwise; Linux output is UTF-8.
$env:WSL_UTF8 = '1'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
$OutputEncoding = New-Object System.Text.UTF8Encoding $false

# --- output helpers ----------------------------------------------------------

function Write-Step([string]$Text) { Write-Host ''; Write-Host "==> $Text" -ForegroundColor Cyan }
function Write-Ok([string]$Text) { Write-Host "    ok: $Text" -ForegroundColor Green }
function Write-Note([string]$Text) { Write-Host "    $Text" -ForegroundColor Yellow }
function Stop-WithError([string]$Text) {
    Write-Host ''
    Write-Host "ERROR: $Text" -ForegroundColor Red
    Write-Host 'Fix the above and run the same command again (every step is safe to repeat).'
    exit 1
}

# --- WSL helpers -------------------------------------------------------------

function Test-Admin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal $id
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Test-WslInstalled {
    $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try { & wsl.exe --status *> $null; return ($LASTEXITCODE -eq 0) }
    catch { return $false }
    finally { $ErrorActionPreference = $old }
}

function Get-Distros {
    $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try {
        $raw = & wsl.exe -l -q 2>$null
        if (-not $raw) { return @() }
        return @($raw | ForEach-Object { ($_ -replace "`0", '').Trim() } | Where-Object { $_ })
    }
    finally { $ErrorActionPreference = $old }
}

function Test-Distro { return ((Get-Distros) -contains $Distro) }

# Run a bash command in the distro with its output going straight to this
# window (live progress, interactive prompts). It returns nothing: the exit
# code is left in $script:WslCode. Always call it as a plain statement - never
# assign or pipe it, or Windows PowerShell captures the output instead.
# -e runs bash directly (no second shell expanding $ signs first). Commands are
# written in single quotes and never contain a double quote.
$script:WslCode = 0
function Invoke-Wsl([string]$Bash, [switch]$Root, [switch]$AllowFail) {
    $wslArgs = @('-d', $Distro)
    if ($Root) { $wslArgs += @('-u', 'root') }
    $wslArgs += @('-e', 'bash', '-lc', $Bash)
    $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try { & wsl.exe @wslArgs; $script:WslCode = $LASTEXITCODE }
    finally { $ErrorActionPreference = $old }
    if ($script:WslCode -ne 0 -and -not $AllowFail) {
        Stop-WithError "this step failed inside Ubuntu (exit code $($script:WslCode)). See the messages above."
    }
}

# Run a bash command and return its output as one trimmed string.
function Get-WslText([string]$Bash, [switch]$Root) {
    $wslArgs = @('-d', $Distro)
    if ($Root) { $wslArgs += @('-u', 'root') }
    $wslArgs += @('-e', 'bash', '-lc', $Bash)
    $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try { $out = & wsl.exe @wslArgs 2>$null }
    finally { $ErrorActionPreference = $old }
    if ($null -eq $out) { return '' }
    return (($out | ForEach-Object { "$_" }) -join "`n").Trim()
}

function Get-LinuxUser {
    $u = Get-WslText 'getent passwd 1000 | cut -d: -f1' -Root
    return $u
}

function Get-UncRepo {
    $user = Get-LinuxUser
    foreach ($prefix in @('\\wsl.localhost', '\\wsl$')) {
        $p = "$prefix\$Distro\home\$user\openshorts"
        if (Test-Path -LiteralPath $p) { return $p }
    }
    return $null
}

# --- setup steps -------------------------------------------------------------

function Test-Windows {
    Write-Step 'Windows'
    $build = [Environment]::OSVersion.Version.Build
    if ($build -lt 19041) { Stop-WithError "Windows build $build is too old for WSL2 with GPU. Update Windows." }
    Write-Ok "Windows build $build"
    $drive = Get-PSDrive -Name $env:SystemDrive.TrimEnd(':')
    $freeGB = [math]::Round($drive.Free / 1GB)
    if ($freeGB -lt $MinFreeGB) {
        Stop-WithError "only $freeGB GB free on $($env:SystemDrive). Free at least $MinFreeGB GB (the AI libraries, models and videos need it)."
    }
    Write-Ok "$freeGB GB free on $($env:SystemDrive)"
}

function Test-NvidiaDriver {
    Write-Step 'NVIDIA graphics driver'
    $smi = Get-Command nvidia-smi.exe -ErrorAction SilentlyContinue
    $path = $null
    if ($smi) { $path = $smi.Source }
    elseif (Test-Path "$env:SystemRoot\System32\nvidia-smi.exe") { $path = "$env:SystemRoot\System32\nvidia-smi.exe" }
    if (-not $path) {
        if ($AllowCpu) { Write-Note 'No NVIDIA driver found: continuing in CPU mode (slow).'; return }
        Start-Process 'https://www.nvidia.com/en-us/drivers/'
        Stop-WithError ('No NVIDIA driver found. Install the latest GeForce/Studio driver for your RTX card ' +
            '(the page just opened), restart Windows, then run setup again.')
    }
    $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try { $line = (& $path '--query-gpu=name,memory.total,driver_version' '--format=csv,noheader' 2>$null | Select-Object -First 1) }
    finally { $ErrorActionPreference = $old }
    if (-not $line) { Stop-WithError 'nvidia-smi did not answer. Reinstall the NVIDIA driver and restart Windows.' }
    $parts = @($line -split ',' | ForEach-Object { $_.Trim() })
    $driver = $parts[2]
    $major = [int]($driver.Split('.')[0])
    Write-Ok "$($parts[0]), $($parts[1]), driver $driver"
    if ($major -lt $MinDriverMajor) {
        if ($AllowCpu) { Write-Note "Driver $driver is older than $($MinDriverMajor), so the GPU will not be used."; return }
        Start-Process 'https://www.nvidia.com/en-us/drivers/'
        Stop-WithError ("NVIDIA driver $driver is too old: version $MinDriverMajor or newer is needed for the GPU. " +
            'Install the latest driver (the page just opened), restart Windows, then run setup again.')
    }
}

function Install-Wsl {
    Write-Step 'WSL2 (Linux inside Windows)'
    if (-not (Test-WslInstalled)) {
        if (-not (Test-Admin)) {
            Stop-WithError ('WSL is not installed yet and that needs administrator rights. ' +
                'Open the Start menu, type PowerShell, right-click it, choose "Run as administrator", ' +
                'go to this folder and run the same command again.')
        }
        Write-Note 'Installing WSL2 (Windows may ask to restart afterwards).'
        $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
        try { & wsl.exe --install --no-distribution; $code = $LASTEXITCODE }
        finally { $ErrorActionPreference = $old }
        if ($code -ne 0) {
            Stop-WithError ('WSL could not be installed. If the message mentions virtualization, turn on ' +
                '"Intel VT-x / AMD SVM (Virtualization)" in the laptop BIOS, then try again.')
        }
        Write-Host ''
        Write-Host 'WSL2 is installed. RESTART WINDOWS NOW, then run the same command again.' -ForegroundColor Yellow
        exit 0
    }
    $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try { & wsl.exe --set-default-version 2 *> $null }
    finally { $ErrorActionPreference = $old }
    Write-Ok 'WSL2 installed'
}

function Install-Distro {
    Write-Step "Ubuntu ($Distro)"
    if (-not (Test-Distro)) {
        Write-Host ''
        Write-Host '    Ubuntu will now install and ask you to create a Linux user:' -ForegroundColor Yellow
        Write-Host '      1. type a username (lowercase, e.g. your first name) and press Enter' -ForegroundColor Yellow
        Write-Host '      2. type a password twice (nothing shows while typing - that is normal)' -ForegroundColor Yellow
        Write-Host '      3. when you see a line ending in  $  type  exit  and press Enter' -ForegroundColor Yellow
        Write-Host ''
        $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
        try { & wsl.exe --install -d $Distro }
        finally { $ErrorActionPreference = $old }
        if (-not (Test-Distro)) {
            Stop-WithError "Ubuntu did not finish installing. Run: wsl --install -d $Distro  then run setup again."
        }
    }
    $user = Get-LinuxUser
    if (-not $user) {
        Write-Note 'Ubuntu has no user yet. Finish the first-time setup in the window that opens.'
        $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
        try { & wsl.exe -d $Distro }
        finally { $ErrorActionPreference = $old }
        $user = Get-LinuxUser
        if (-not $user) { Stop-WithError 'No Linux user was created. Run setup again and create one when asked.' }
    }
    Write-Ok "Ubuntu ready, Linux user: $user"
}

function Sync-Repo {
    Write-Step "ClipForge code (branch $Branch)"
    $bash = ('set -e; if [ -d ~/openshorts/.git ]; then cd ~/openshorts; ' +
        "git fetch -q origin; git checkout -q $Branch; git pull -q --ff-only origin $Branch; " +
        "else git clone -q -b $Branch $RepoUrl ~/openshorts; fi")
    Invoke-Wsl $bash
    $head = Get-WslText 'cd ~/openshorts && git log -1 --format=%h'
    Write-Ok "~/openshorts at $head"
}

function Read-GeminiKey {
    $state = Get-WslText 'cd ~/openshorts && [ -f clipforge.config.yaml ] && python3 tools/config_set.py --get llm.gemini.api_key'
    if ($state -eq '(set)') { Write-Ok 'Gemini API key already in the config'; return $false }
    Write-Step 'Gemini API key'
    Write-Host '    Paste your Gemini API key (from https://aistudio.google.com/app/apikey).'
    Write-Host '    It is stored only in ~/openshorts/clipforge.config.yaml inside Ubuntu.'
    $secure = Read-Host '    Gemini API key (input hidden)' -AsSecureString
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try { $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
    if (-not $plain -or $plain.Trim().Length -lt 20) {
        Write-Note 'No key entered: add it later with  ClipForge-Windows.ps1 setup  (jobs need it).'
        return $false
    }
    $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try { $plain.Trim() | & wsl.exe -d $Distro -e bash -c 'umask 077; cat > ~/.clipforge_gemini_key' }
    finally { $ErrorActionPreference = $old; $plain = $null }
    return $true
}

function Install-ClipForge {
    Write-Step 'System packages, ffmpeg, Node.js, fonts (Ubuntu, as root)'
    $user = Get-LinuxUser
    Invoke-Wsl "bash /home/$user/openshorts/windows/wsl_setup.sh system" -Root

    $haveKey = Read-GeminiKey

    Write-Step 'Python AI stack + dashboard (first time: 10-20 minutes, ~6 GB download)'
    $bash = 'cd ~/openshorts && '
    if ($haveKey) { $bash += 'CLIPFORGE_GEMINI_KEY_FILE=$HOME/.clipforge_gemini_key ' }
    $bash += 'bash windows/wsl_setup.sh user; code=$?; rm -f ~/.clipforge_gemini_key; exit $code'
    Invoke-Wsl $bash
}

function Invoke-Verify {
    Write-Step 'Checking the installation (GPU, ffmpeg, Whisper, Gemini, captions)'
    Invoke-Wsl 'cd ~/openshorts && ./clipforge.sh verify --deep' -AllowFail
    if ($script:WslCode -ne 0) {
        Stop-WithError 'the check found problems (the FAIL lines above). Fix them and run: ClipForge-Windows.ps1 verify'
    }
}

function New-Shortcuts {
    Write-Step 'Desktop shortcuts'
    if (-not $ScriptPath) { Write-Note 'run from a saved .ps1 file to get shortcuts'; return }
    $shell = New-Object -ComObject WScript.Shell
    $desktop = [Environment]::GetFolderPath('Desktop')
    $ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $items = @(
        @{ Name = 'ClipForge'; Cmd = 'start'; Desc = 'Start ClipForge and open it in the browser' },
        @{ Name = 'ClipForge Update'; Cmd = 'update'; Desc = 'Get the latest ClipForge version' },
        @{ Name = 'ClipForge Clips Folder'; Cmd = 'output'; Desc = 'Open the folder with your clips' }
    )
    foreach ($item in $items) {
        $lnk = $shell.CreateShortcut((Join-Path $desktop ($item.Name + '.lnk')))
        $lnk.TargetPath = $ps
        $lnk.Arguments = '-NoProfile -ExecutionPolicy Bypass -File "' + $ScriptPath + '" ' + $item.Cmd
        $lnk.WorkingDirectory = Split-Path -Parent $ScriptPath
        $lnk.Description = $item.Desc
        $lnk.Save()
    }
    Write-Ok 'ClipForge, ClipForge Update, ClipForge Clips Folder'
}

function Update-Self {
    $unc = Get-UncRepo
    if (-not $unc -or -not $ScriptPath) { return }
    $fresh = Join-Path $unc 'windows\ClipForge-Windows.ps1'
    if (-not (Test-Path -LiteralPath $fresh)) { return }
    $a = Get-FileHash -LiteralPath $fresh
    $b = Get-FileHash -LiteralPath $ScriptPath
    if ($a.Hash -ne $b.Hash) {
        Copy-Item -LiteralPath $fresh -Destination $ScriptPath -Force
        Write-Ok 'this script was updated to the latest version'
    }
}

# --- commands ----------------------------------------------------------------

function Invoke-Setup {
    Write-Host 'ClipForge setup for Windows 11 + NVIDIA (safe to run again at any time)' -ForegroundColor Cyan
    Test-Windows
    Test-NvidiaDriver
    Install-Wsl
    Install-Distro
    Sync-Repo
    Install-ClipForge
    Invoke-Verify
    Update-Self
    New-Shortcuts
    Write-Host ''
    Write-Host 'Setup complete. Starting ClipForge...' -ForegroundColor Green
    Invoke-Start
}

function Assert-Installed {
    if (-not (Test-WslInstalled) -or -not (Test-Distro)) {
        Stop-WithError 'ClipForge is not set up yet. Run: ClipForge-Windows.ps1 setup'
    }
    $has = Get-WslText 'test -x ~/openshorts/.venv/bin/python && echo yes'
    if ($has -ne 'yes') { Stop-WithError 'ClipForge is not set up yet. Run: ClipForge-Windows.ps1 setup' }
}

function Invoke-Start {
    Assert-Installed
    Invoke-Wsl 'cd ~/openshorts && ./clipforge.sh start'
    $port = Get-WslText 'cat ~/openshorts/.clipforge/run/frontend.port'
    if ($port -notmatch '^\d+$') { Stop-WithError 'the dashboard did not start (see the messages above).' }
    $url = "http://localhost:$port/#app"
    Start-Process $url
    Write-Host ''
    Write-Host "ClipForge is running:  $url" -ForegroundColor Green
    Write-Host 'Keep this window open while you use it. Press Ctrl+C here to stop ClipForge.'
    Write-Host 'Live log below:'
    Write-Host ''
    try {
        $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
        & wsl.exe -d $Distro -e bash -lc 'tail -n 15 -F ~/openshorts/.clipforge/run/backend.log'
    }
    finally {
        $ErrorActionPreference = 'Continue'
        Write-Host ''
        Write-Host 'Stopping ClipForge...'
        & wsl.exe -d $Distro -e bash -lc 'cd ~/openshorts && ./clipforge.sh stop'
    }
}

function Show-Help {
    Write-Host @'
ClipForge for Windows (runs inside WSL2 Ubuntu, uses your NVIDIA GPU)

  setup     first-time install, or repair (safe to run again)
  start     start ClipForge and open it in the browser (keep the window open)
  stop      stop ClipForge
  restart   stop, then start
  status    is it running, on which ports
  logs      follow the backend log
  update    download the latest version, reinstall what changed, check it
  verify    full check: GPU, ffmpeg, Whisper, Gemini key, caption rendering
  output    open the folder with your clips in Explorer
  shell     open a Linux terminal in the ClipForge folder

Example:
  powershell -NoProfile -ExecutionPolicy Bypass -File .\ClipForge-Windows.ps1 start
'@
}

switch ($Command) {
    'setup' { Invoke-Setup }
    'start' { Invoke-Start }
    'stop' { Assert-Installed; Invoke-Wsl 'cd ~/openshorts && ./clipforge.sh stop' }
    'restart' {
        Assert-Installed
        Invoke-Wsl 'cd ~/openshorts && ./clipforge.sh stop' -AllowFail
        Invoke-Start
    }
    'status' {
        Assert-Installed
        Invoke-Wsl 'cd ~/openshorts && ./clipforge.sh status; git log -1 --format=%h' -AllowFail
    }
    'logs' { Assert-Installed; Invoke-Wsl 'tail -n 100 -F ~/openshorts/.clipforge/run/backend.log' -AllowFail }
    'update' {
        Assert-Installed
        Write-Step 'Updating ClipForge'
        Invoke-Wsl 'cd ~/openshorts && ./clipforge.sh stop' -AllowFail
        Sync-Repo
        Install-ClipForge
        Invoke-Verify
        Update-Self
        Write-Host ''
        Write-Host 'Update complete. Start it with the ClipForge desktop icon (or: ClipForge-Windows.ps1 start).' -ForegroundColor Green
    }
    'verify' { Assert-Installed; Invoke-Verify; Write-Host 'All checks passed.' -ForegroundColor Green }
    'output' {
        Assert-Installed
        Invoke-Wsl 'mkdir -p ~/openshorts/output'
        $unc = Get-UncRepo
        if (-not $unc) { Stop-WithError 'could not reach the Ubuntu files from Windows (try: wsl --shutdown, then again).' }
        Start-Process explorer.exe (Join-Path $unc 'output')
    }
    'shell' {
        Assert-Installed
        & wsl.exe -d $Distro -e bash -lc 'cd ~/openshorts && exec bash -l'
    }
    default { Show-Help }
}
