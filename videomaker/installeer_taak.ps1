# Maakt 2 Windows-taken:
#  - "Videomaker dagelijks": elke dag 10:05 de Shorts van vandaag maken en inplannen (maakt de pc wakker)
#  - "Videomaker reacties":  elke dag 12:20, 17:20 en 20:20 reactie plaatsen onder wat net publiek werd
# Draai: powershell -ExecutionPolicy Bypass -File installeer_taak.ps1
$python = (Get-Command python).Source
$instellingen = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 4)

$actie = New-ScheduledTaskAction -Execute $python -Argument "dagelijks.py" -WorkingDirectory $PSScriptRoot
Register-ScheduledTask -TaskName "Videomaker dagelijks" -Action $actie `
    -Trigger (New-ScheduledTaskTrigger -Daily -At 10:05) -Settings $instellingen -Force | Out-Null

$actie2 = New-ScheduledTaskAction -Execute $python -Argument "dagelijks.py --reacties" -WorkingDirectory $PSScriptRoot
Register-ScheduledTask -TaskName "Videomaker reacties" -Action $actie2 `
    -Trigger @((New-ScheduledTaskTrigger -Daily -At 12:20), (New-ScheduledTaskTrigger -Daily -At 17:20), (New-ScheduledTaskTrigger -Daily -At 20:20)) -Settings $instellingen -Force | Out-Null

Write-Host "Taken staan klaar: 10:05 Shorts maken, 12:20, 17:20 en 20:20 reacties plaatsen."
