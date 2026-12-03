# ssh-links.ps1 - make ssh:// links (from ForgeRange) open PuTTY.
#
# Run it once per Windows user: right-click, Run with PowerShell.
# No admin needed: it only writes to your own user's settings.
#   Undo:  powershell -ExecutionPolicy Bypass -File ssh-links.ps1 -Remove
#
# What it does:
#   1. Saves a small helper, open-ssh.ps1, in %LOCALAPPDATA%\ForgeRange.
#   2. Tells Windows that ssh:// links go to that helper.
# The helper accepts only a plain ssh://[user@]address[:port] link and
# starts PuTTY with it. Anything else in a link is refused, so a web page
# cannot use the link to run other commands. If PuTTY is not installed,
# it opens Windows' own ssh in a terminal instead.
#
# ForgeRange, Dire Wolf Security. GPL-3.0.

param([switch]$Remove)

$folder = Join-Path $env:LOCALAPPDATA "ForgeRange"
$helper = Join-Path $folder "open-ssh.ps1"
$key = "HKCU:\Software\Classes\ssh"

if ($Remove) {
    Remove-Item -Path $key -Recurse -ErrorAction SilentlyContinue
    Remove-Item -Path $helper -ErrorAction SilentlyContinue
    Write-Host "ssh:// links no longer open PuTTY."
    Read-Host "Press Enter to close"
    exit 0
}

$helperCode = @'
# open-ssh.ps1 - opens one ssh:// link in PuTTY. Written by ssh-links.ps1.
param([string]$Url)

# Only ssh://[user@]address[:port] with plain characters. Nothing else.
$pattern = '^ssh://(?:([A-Za-z0-9._-]{1,32})@)?([A-Za-z0-9.-]{1,253})(?::([0-9]{1,5}))?/?$'
if ($Url -notmatch $pattern) { exit 1 }
$user = $Matches[1]
$target = $Matches[2]
$port = $Matches[3]
if ($user) { $login = "$user@$target" } else { $login = $target }

$putty = $null
$found = Get-Command putty.exe -ErrorAction SilentlyContinue
if ($found) { $putty = $found.Source }
foreach ($dir in @($env:ProgramFiles, ${env:ProgramFiles(x86)})) {
    if (-not $putty -and $dir) {
        $candidate = Join-Path $dir "PuTTY\putty.exe"
        if (Test-Path $candidate) { $putty = $candidate }
    }
}

if ($putty) {
    $puttyArgs = @("-ssh", $login)
    if ($port) { $puttyArgs += @("-P", $port) }
    Start-Process -FilePath $putty -ArgumentList $puttyArgs
} else {
    $sshArgs = @($login)
    if ($port) { $sshArgs += @("-p", $port) }
    Start-Process -FilePath "ssh.exe" -ArgumentList $sshArgs
}
'@

New-Item -ItemType Directory -Path $folder -Force | Out-Null
Set-Content -Path $helper -Value $helperCode -Encoding UTF8

$command = 'powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + $helper + '" "%1"'
New-Item -Path $key -Force | Out-Null
Set-ItemProperty -Path $key -Name "(default)" -Value "URL:SSH Protocol"
Set-ItemProperty -Path $key -Name "URL Protocol" -Value ""
New-Item -Path "$key\shell\open\command" -Force | Out-Null
Set-ItemProperty -Path "$key\shell\open\command" -Name "(default)" -Value $command

if (-not (Get-Command putty.exe -ErrorAction SilentlyContinue) -and
    -not (Test-Path (Join-Path $env:ProgramFiles "PuTTY\putty.exe"))) {
    Write-Host "Note: PuTTY was not found, so links will open Windows' own ssh until you install PuTTY."
}
Write-Host "Done. ssh:// links now open PuTTY. The browser asks once whether to open them: tick 'Always allow'."
Read-Host "Press Enter to close"
