param([ValidateSet('Start','Stop','Restart','Install','Status','Disable')][string]$Action='Start')
$ErrorActionPreference='Stop'
$ProjectRoot=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $ProjectRoot
$Name='CreditCardKeeper'
$Exe=Join-Path $ProjectRoot '.runtime\Scripts\pythonw.exe'
$Main=Join-Path $ProjectRoot 'main.py'
$Entry=Get-ScheduledTask -TaskName $Name -ErrorAction SilentlyContinue
if ($Entry -and $Entry.Actions.Arguments -notlike "*$Main*"){throw 'Another task uses this name.'}
if ($Action -eq 'Install') {
    if (-not (Test-Path -LiteralPath $Exe) -or -not (Test-Path -LiteralPath 'dist\index.html')) {throw 'Run setup first.'}
    if (!$Entry) {
        $user=[System.Security.Principal.WindowsIdentity]::GetCurrent().Name
        $launch=New-ScheduledTaskAction -Execute $Exe -Argument ('"'+$Main+'"') -WorkingDirectory $ProjectRoot
        $trigger=New-ScheduledTaskTrigger -AtLogOn -User $user
        $options=New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([timespan]::Zero) -MultipleInstances IgnoreNew -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
        $principal=New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
        Register-ScheduledTask -TaskName $Name -Action $launch -Trigger $trigger -Settings $options -Principal $principal | Out-Null
    } else { Enable-ScheduledTask -TaskName $Name | Out-Null }
    $Action='Start'
}
if ($Action -in @('Stop','Restart','Disable')){
    Stop-ScheduledTask -TaskName $Name
    Start-Sleep -Seconds 2
}
if ($Action -eq 'Disable'){ Disable-ScheduledTask -TaskName $Name | Out-Null }
if ($Action -in @('Start','Restart')){ Start-ScheduledTask -TaskName $Name }
Get-ScheduledTask -TaskName $Name | Select-Object TaskName,State
