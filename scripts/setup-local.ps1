<#
One-time setup: connects SignalIQ to the PostgreSQL 17 installed on this computer.
Administrator rights are not needed. Safe to run again: existing secrets and data are kept.
The postgres password is requested once, used for this run, and never saved.
#>
param(
    [string]$PgRoot = 'C:\Program Files\PostgreSQL\17',
    [int]$Port = 5432
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$envFile = Join-Path $root '.env'
$psql = Join-Path $PgRoot 'bin\psql.exe'
if (-not (Test-Path $psql)) { throw "psql not found in $PgRoot" }

# 1. Secrets: add only what is missing
function New-Secret {
    $bytes = New-Object byte[] 32
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($bytes); $rng.Dispose()
    -join ($bytes | ForEach-Object { $_.ToString('x2') })
}
$values = [ordered]@{}
if (Test-Path $envFile) {
    foreach ($line in [IO.File]::ReadAllLines($envFile)) {
        if ($line -match '^([A-Z_]+)=(.*)$') { $values[$Matches[1]] = $Matches[2] }
    }
}
$missing = @()
foreach ($key in 'PROVIDER_ENCRYPTION_KEY', 'POSTGRES_PASSWORD', 'OWNER_PASSWORD', 'APP_PASSWORD', 'REDIS_PASSWORD') {
    if (-not $values[$key]) { $values[$key] = New-Secret; $missing += "$key=$($values[$key])" }
}
$defaults = [ordered]@{
    COMPOSE_PATH_SEPARATOR = ';'
    COMPOSE_FILE           = 'compose.yaml;compose.hostdb.yaml'
    DB_PORT                = "$Port"
    PORT                   = '3000'
    SECURE_COOKIE          = 'true'
}
foreach ($key in $defaults.Keys) {
    if (-not $values.Contains($key)) { $missing += "$key=$($defaults[$key])" }
}
if ($missing) {
    [IO.File]::AppendAllText($envFile, "`n" + ($missing -join "`n") + "`n")
    & icacls $envFile /inheritance:r /grant:r "$([Security.Principal.WindowsIdentity]::GetCurrent().Name):F" 'SYSTEM:F' 'Administrators:F' | Out-Null
    Write-Host '.env updated. Back it up privately.'
}

# 2. Database, owner role and extensions
$OutputEncoding = [Text.Encoding]::ASCII
$owner = $values['OWNER_PASSWORD']
$app = $values['APP_PASSWORD']
if ("$owner$app" -notmatch '^[0-9A-Za-z_-]+$') { throw 'Database passwords in .env may contain only letters, digits, _ and -.' }
if (-not $env:PGPASSWORD) {
    $secure = Read-Host 'PostgreSQL password for user "postgres"' -AsSecureString
    $env:PGPASSWORD = (New-Object Net.NetworkCredential('', $secure)).Password
}
$connect = @('-X', '-q', '-v', 'ON_ERROR_STOP=1', '-h', '127.0.0.1', '-p', $Port, '-U', 'postgres')
try {
    # Keep a full copy before touching a database that already exists.
    $exists = & $psql @connect -d postgres -At -c "SELECT 1 FROM pg_database WHERE datname='signaliq'"
    if ($LASTEXITCODE) { throw 'Could not connect. Check the postgres password.' }
    if ($exists) {
        $folder = Join-Path $root 'backups'
        New-Item -ItemType Directory -Force $folder | Out-Null
        $dump = Join-Path $folder ("before-setup-{0:yyyyMMdd-HHmmss}.dump" -f (Get-Date))
        & (Join-Path $PgRoot 'bin\pg_dump.exe') -h 127.0.0.1 -p $Port -U postgres -d signaliq -Fc -f $dump
        if ($LASTEXITCODE) { throw 'Backup of the existing database failed. Nothing was changed.' }
        Write-Host "Existing database backed up: $dump"
    }
    # BYPASSRLS lets migrations seed tables that force row-level security. The app role never has it.
    @"
SELECT 'CREATE ROLE signaliq_owner' WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname='signaliq_owner') \gexec
ALTER ROLE signaliq_owner LOGIN NOSUPERUSER CREATEROLE BYPASSRLS PASSWORD '$owner';
SELECT 'CREATE ROLE signaliq_app' WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname='signaliq_app') \gexec
ALTER ROLE signaliq_app LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEROLE NOCREATEDB PASSWORD '$app';
GRANT signaliq_app TO signaliq_owner WITH ADMIN OPTION;
SELECT 'CREATE DATABASE signaliq OWNER signaliq_owner ENCODING ''UTF8'' TEMPLATE template0' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname='signaliq') \gexec
"@ | & $psql @connect -d postgres
    if ($LASTEXITCODE) { throw 'Could not prepare the database. Check the postgres password.' }
    @"
SET client_min_messages=warning;
SELECT 'CREATE EXTENSION IF NOT EXISTS vector' WHERE EXISTS (SELECT FROM pg_available_extensions WHERE name='vector')
 AND to_regtype('public.vector') IS NULL \gexec
CREATE EXTENSION IF NOT EXISTS pgcrypto;
REVOKE CONNECT ON DATABASE signaliq FROM PUBLIC;
GRANT CONNECT ON DATABASE signaliq TO signaliq_app;
-- Adopt a database created by another role: hand SignalIQ's own objects to signaliq_owner.
ALTER DATABASE signaliq OWNER TO signaliq_owner;
DO `$`$
DECLARE r record;
BEGIN
 FOR r IN SELECT nspname FROM pg_namespace WHERE nspname IN ('tenant','platform') LOOP
  EXECUTE format('ALTER SCHEMA %I OWNER TO signaliq_owner',r.nspname);
 END LOOP;
 FOR r IN SELECT c.oid::regclass AS name FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
  WHERE c.relkind IN ('r','p','v','m') AND (n.nspname IN ('tenant','platform') OR c.oid=to_regclass('public.migration')) LOOP
  EXECUTE format('ALTER TABLE %s OWNER TO signaliq_owner',r.name);
 END LOOP;
 FOR r IN SELECT p.oid::regprocedure AS name FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
  WHERE n.nspname IN ('tenant','platform') LOOP
  EXECUTE format('ALTER ROUTINE %s OWNER TO signaliq_owner',r.name);
 END LOOP;
 -- The app needs vector(1024). The cast fails, changing nothing, if a stored array has another size.
 IF EXISTS (SELECT FROM pg_extension WHERE extname='vector') THEN
  FOR r IN SELECT attrelid::regclass AS name FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid
   JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('tenant','platform')
   AND c.relkind='r' AND a.attname='embedding' AND a.atttypid='real[]'::regtype LOOP
   EXECUTE format('ALTER TABLE %s ALTER COLUMN embedding TYPE public.vector(1024) USING embedding::public.vector(1024)',r.name);
  END LOOP;
 END IF;
END `$`$;
"@ | & $psql @connect -d signaliq --single-transaction
    if ($LASTEXITCODE) { throw 'Could not prepare the signaliq database. It was left as it was.' }
}
finally { Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue }
Write-Host 'Database "signaliq" is ready.'
Write-Host 'Next: docker compose up -d --build'
