# Starts the Urdu voice server (server/serve.py) at every logon, hidden, so BOL's
# piper TTS provider can always reach it at http://localhost:8030.
# It also starts the OmniVoice server (server/serve_omnivoice.py, Bol-Esha-Voice, GPU)
# on 8031 and adds its voices to 8030 through --upstream; -NoOmniVoice leaves it out.
#
#   powershell -ExecutionPolicy Bypass -File server\install_server_autostart.ps1
#   powershell -ExecutionPolicy Bypass -File server\install_server_autostart.ps1 -NoOmniVoice
#   powershell -ExecutionPolicy Bypass -File server\install_server_autostart.ps1 -Remove
param(
    [string]$Distro = "Ubuntu-24.04",
    [string]$ProjectDir = "~/urdu-tts",
    [int]$Port = 8030,
    [int]$OmniVoicePort = 8031,
    [string]$OmniVoiceVenv = "~/omnivoice/.venv",
    [switch]$NoOmniVoice,
    [switch]$Remove
)

$TaskName = "UrduTTS-Server"

if ($Remove) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "Removed scheduled task $TaskName."
    exit
}

$command = "cd $ProjectDir && source piper1-gpl/.venv/bin/activate && exec python server/serve.py --voices export --port $Port >> server.log 2>&1"
if (-not $NoOmniVoice) {
    # OmniVoice runs in the background in its own venv, unless one already answers (a task restart after
    # serve.py crashed). HF_HUB_OFFLINE stops a Hub rate limit from failing its start.
    $omni = "(curl -sf http://127.0.0.1:$OmniVoicePort/health >/dev/null || (HF_HUB_OFFLINE=1 nohup $OmniVoiceVenv/bin/python server/serve_omnivoice.py --port $OmniVoicePort >> omnivoice-server.log 2>&1 &))"
    $command = "cd $ProjectDir && $omni; source piper1-gpl/.venv/bin/activate && exec python server/serve.py --voices export --port $Port --upstream http://127.0.0.1:$OmniVoicePort >> server.log 2>&1"
}
# conhost --headless: no console window to close by accident (closing it would stop the server).
$action = New-ScheduledTaskAction -Execute "conhost.exe" -Argument "--headless wsl.exe -d $Distro -- bash -lc `"$command`""
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
Write-Host "Registered $TaskName. The voice server starts at every logon on http://localhost:$Port."
Write-Host "Start it now:  Start-ScheduledTask -TaskName $TaskName"
