# Maakt de Windows-taak "Videomaker dagelijks": elke dag om 10:05, maakt de pc wakker.
# Draai: powershell -ExecutionPolicy Bypass -File installeer_taak.ps1
$python = (Get-Command python).Source
$actie = New-ScheduledTaskAction -Execute $python -Argument "dagelijks.py" -WorkingDirectory $PSScriptRoot
$wanneer = New-ScheduledTaskTrigger -Daily -At 10:05
$instellingen = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 4)
Register-ScheduledTask -TaskName "Videomaker dagelijks" -Action $actie -Trigger $wanneer `
    -Settings $instellingen -Force | Out-Null
Write-Host "Taak staat klaar: elke dag om 10:05. Testen kan met: Start-ScheduledTask 'Videomaker dagelijks'"
