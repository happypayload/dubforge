# DubForge launcher: guided "video -> pack" flow with file pickers.
# Started by "DubForge Start.bat". Every question can also be answered with a
# parameter, e.g.:
#   DubForge.ps1 -Video C:\clip.mp4 -Lang de -Speakers 4 -Title "My Pack" -NoEdit -Yes
param(
    [string]$Video,
    [string]$Project,
    [string]$Subs,
    [string]$Lang,
    [int]$Speakers = -1,
    [string]$Title,
    [double]$Minutes = -1,
    [string]$Out,
    [switch]$NoEdit,
    [switch]$Yes
)

$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$script = Join-Path $here 'dubforge.py'
Add-Type -AssemblyName System.Windows.Forms | Out-Null

function Find-Game {
    $cands = @($env:DUBTOGETHER_DIR, (Split-Path -Parent $here),
               'C:\Program Files (x86)\Steam\steamapps\common\Dub Together',
               'C:\Program Files\Steam\steamapps\common\Dub Together')
    $vdf = 'C:\Program Files (x86)\Steam\steamapps\libraryfolders.vdf'
    if (Test-Path $vdf) {
        foreach ($m in [regex]::Matches((Get-Content $vdf -Raw), '"path"\s+"([^"]+)"')) {
            $cands += (Join-Path ($m.Groups[1].Value -replace '\\\\', '\') 'steamapps\common\Dub Together')
        }
    }
    foreach ($c in $cands) {
        if ($c -and (Test-Path (Join-Path $c 'bin\python\python.exe'))) { return $c }
    }
    return $null
}

function Ask([string]$question, [string]$default = '') {
    if ($Yes) { return $default }
    $suffix = if ($default) { " [$default]" } else { '' }
    $a = Read-Host "$question$suffix"
    if ([string]::IsNullOrWhiteSpace($a)) { return $default }
    return $a.Trim()
}

function AskYes([string]$question, [bool]$default = $true) {
    if ($Yes) { return $default }
    $hint = if ($default) { 'Y/n' } else { 'y/N' }
    $a = Read-Host "$question ($hint)"
    if ([string]::IsNullOrWhiteSpace($a)) { return $default }
    return $a.Trim().ToLower().StartsWith('y') -or $a.Trim().ToLower().StartsWith('j')
}

function Pick-File([string]$title, [string]$filter) {
    $d = New-Object System.Windows.Forms.OpenFileDialog
    $d.Title = $title
    $d.Filter = $filter
    if ($d.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) { return $d.FileName }
    return $null
}

function Run-DubForge([string[]]$arguments) {
    & $python -X utf8 $script @arguments | Out-Host
    return $LASTEXITCODE
}

function Pause-End([int]$code = 0) {
    if (-not $Yes) { Read-Host 'Press Enter to close' | Out-Null }
    exit $code
}

$game = Find-Game
if (-not $game) {
    Write-Host 'Dub Together was not found. Set DUBTOGETHER_DIR to the game folder.' -ForegroundColor Red
    Pause-End 1
}
$python = Join-Path $game 'bin\python\python.exe'
$packs = if ($Out) { $Out } else { Join-Path $game 'packs' }

Write-Host ''
Write-Host '  DubForge - video to Dub Together pack' -ForegroundColor Cyan
Write-Host "  game: $game"
Write-Host ''

# --- what to do -------------------------------------------------------------
if (-not $Video -and -not $Project) {
    Write-Host '  1  New pack from a video'
    Write-Host '  2  Build a pack from an edited project (.dubforge folder)'
    Write-Host ''
    $choice = Ask 'Choose' '1'
    if ($choice -eq '2') {
        $tsv = Pick-File 'Pick the script.tsv of your project' 'DubForge script (script.tsv)|script.tsv|All files|*.*'
        if (-not $tsv) { exit 0 }
        $Project = Split-Path -Parent $tsv
    } else {
        $Video = Pick-File 'Pick a video' 'Videos|*.mp4;*.mkv;*.webm;*.mov;*.avi;*.m4v;*.ogv;*.ts;*.wmv|All files|*.*'
        if (-not $Video) { exit 0 }
    }
}

# --- prep ---------------------------------------------------------------------
if ($Video) {
    $Project = [IO.Path]::Combine((Split-Path -Parent $Video),
                                  [IO.Path]::GetFileNameWithoutExtension($Video) + '.dubforge')
    if (-not $Title) { $Title = Ask 'Pack title' ([IO.Path]::GetFileNameWithoutExtension($Video)) }
    if (-not $Subs -and -not $Yes -and (AskYes 'Do you have a subtitle file (.srt/.vtt) for it?' $false)) {
        $Subs = Pick-File 'Pick the subtitle file' 'Subtitles|*.srt;*.vtt|All files|*.*'
    }
    if (-not $Lang) {
        $Lang = Ask 'Spoken language as code: de, en, fr, es, ... (Enter = detect)' ''
        while ($Subs -and -not $Lang) { $Lang = Ask 'With subtitles the language is needed (de, en, ...)' '' }
    }
    if ($Speakers -lt 0) { $Speakers = [int](Ask 'How many characters talk? (0 = no guessing)' '4') }
    $range = ''
    if (-not $Yes) { $range = Ask 'Only use part of the video? e.g. 2:30-14:05 (Enter = all)' '' }

    $a = @('prep', $Video, '--title', $Title, '--speakers', "$Speakers")
    if ($Lang) { $a += @('--lang', $Lang) }
    if ($Subs) { $a += @('--subs', $Subs) }
    if ($range) { $a += @('--range', $range) }
    $tsvPath = Join-Path $Project 'script.tsv'
    if ((Test-Path $tsvPath) -and (AskYes 'This video already has an edited script.tsv. Start over and replace it?' $false)) {
        $a += '--force'
    }
    Write-Host ''
    if ((Run-DubForge $a) -ne 0) { Write-Host 'Preparing failed, see above.' -ForegroundColor Red; Pause-End 1 }
    $new = Join-Path $Project 'script.new.tsv'
    if (Test-Path $new) {
        Write-Host 'Your earlier script.tsv was kept, the new suggestion is script.new.tsv.' -ForegroundColor Yellow
    }

    if (-not $NoEdit -and -not $Yes) {
        Write-Host ''
        Write-Host 'Notepad opens the script now:' -ForegroundColor Cyan
        Write-Host '  - Ctrl+H: replace S1, S2 ... with the real character names'
        Write-Host '  - delete lines you do not want, fix captions'
        Write-Host '  - save (Ctrl+S) and close Notepad to continue'
        Start-Process notepad.exe -ArgumentList "`"$tsvPath`"" -Wait
    }
}

# --- build --------------------------------------------------------------------
if (-not (Test-Path (Join-Path $Project 'project.json'))) {
    Write-Host "No DubForge project in $Project" -ForegroundColor Red
    Pause-End 1
}
if (-not (AskYes 'Build the pack now?' $true)) {
    Write-Host "Later: double-click 'DubForge Start.bat', choose 2 and pick $Project\script.tsv"
    Pause-End 0
}
if ($Minutes -lt 0) { $Minutes = [double](Ask 'Minutes of video per pack (long videos become several packs, 0 = one pack)' '12') }

$b = @('build', $Project, '--split-minutes', "$Minutes")
if ($Title) { $b += @('--title', $Title) }
if ($Out) { $b += @('--out', $Out) }
$meta = Get-Content (Join-Path $Project 'project.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$name = if ($Title) { $Title } elseif ($meta.title) { $meta.title } else { [IO.Path]::GetFileNameWithoutExtension($meta.video) }
$exists = (Test-Path (Join-Path $packs $name)) -or (Test-Path (Join-Path $packs "$name - Part 1"))
if ($exists) {
    if (AskYes "A pack called '$name' already exists. Replace it?" $false) { $b += '--force' }
    else { Write-Host 'Nothing built.'; Pause-End 0 }
}
Write-Host ''
if ((Run-DubForge $b) -ne 0) { Write-Host 'Building failed, see above.' -ForegroundColor Red; Pause-End 1 }

Write-Host ''
Write-Host 'Done! Start Dub Together, your pack is in the pack list.' -ForegroundColor Green
if (-not $Yes) { Start-Process explorer.exe -ArgumentList "`"$packs`"" }
Pause-End 0
