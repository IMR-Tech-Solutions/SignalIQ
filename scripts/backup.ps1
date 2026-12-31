<#
Backs up the signaliq database and deletes this script's own dumps older than -KeepDays.
Keep a private copy of .env as well: stored provider keys cannot be read without it.
Restore: pg_restore -h 127.0.0.1 -U postgres -d <empty database> <file.dump>
#>
param(
    [string]$PgRoot = 'C:\Program Files\PostgreSQL\17',
    [string]$Destination = (Join-Path (Split-Path $PSScriptRoot -Parent) 'backups'),
    [int]$KeepDays = 14
)
$ErrorActionPreference = 'Stop'
$values = @{}
foreach ($line in [IO.File]::ReadAllLines((Join-Path (Split-Path $PSScriptRoot -Parent) '.env'))) {
    if ($line -match '^([A-Z_]+)=(.*)$') { $values[$Matches[1]] = $Matches[2] }
}
New-Item -ItemType Directory -Force $Destination | Out-Null
$file = Join-Path $Destination ("signaliq-{0:yyyyMMdd-HHmmss}.dump" -f (Get-Date))
$env:PGPASSWORD = $values['OWNER_PASSWORD']
try {
    & "$PgRoot\bin\pg_dump.exe" -h 127.0.0.1 -p $values['DB_PORT'] -U signaliq_owner -d signaliq -Fc -f $file
    if ($LASTEXITCODE) { Remove-Item $file -ErrorAction SilentlyContinue; throw 'Backup failed.' }
}
finally { Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue }
Get-ChildItem $Destination -Filter 'signaliq-*.dump' |
    Where-Object LastWriteTime -lt (Get-Date).AddDays(-$KeepDays) | Remove-Item
Write-Host "Backup saved: $file"
