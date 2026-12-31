<#
    deploy.ps1 -- manual, operator-triggered deploy of this repo to the
    Windows host that already runs MySQL (param_store). Run this ON that
    host, from a PowerShell window opened with "Run as administrator"
    (restarting a Windows service needs it), after `git clone`-ing the repo
    there once and completing the one-time setup in deploy/nssm-setup.md
    (production) and/or deploy/demo-setup.md (demo).

    This is intentionally NOT wired to any webhook/CI auto-trigger: this is
    a production parameter system, so *when* a new version goes live should
    stay a deliberate human action (RDP in, run this script), not something
    that fires on every `git push`. See the plan's deployment section for
    the reasoning and the optional self-hosted-runner path if that's ever
    wanted later.

    Usage:
      PS> .\deploy\deploy.ps1                         deploy
      PS> .\deploy\deploy.ps1 -DryRun                 show what it would do, change nothing
      PS> .\deploy\deploy.ps1 -DiscardLocalChanges    deploy even though tracked files were
                                                      edited on this host (the edits are lost)

    Which environments this host has is detected from the installed Windows
    services: "webapp-backend" (production: uvicorn on port 8000, reads
    backend\.env) and/or "webapp-backend-demo" (demo: port 8001, reads
    backend\.env.demo). Every one that exists is restarted, so the same
    script works on a demo-only host, a production-only host, or both.

    It stops at the first step that fails and puts this host back on the
    version it had before. All functions of the site run in one backend, so a
    single one that can't be loaded would otherwise take down every page. The
    exit code of every external command is checked on purpose:
    $ErrorActionPreference = "Stop" does NOT catch a failing
    git/pip/npm/nssm/caddy (the script would just carry on and print "done"),
    so reaching the final "done" really means every step worked. The steps, in
    order:
      0. pre-flight: running as administrator; git/npm/nssm/caddy on PATH; at
         least one backend service installed, and its settings file is there;
         no local edits to tracked files
      1. git fetch + git reset --hard origin/main
      2. pip install -r backend\requirements.txt
      3. load the new backend once with the settings of every installed
         service, to see whether it can start; the old one is still running
      4. alembic upgrade head -- production only, see below
      5. frontend: npm ci + npm run build
      6. restart each installed backend service, then wait for /api/health
      7. caddy reload (picks up the new frontend\dist and any Caddyfile change)
    Every step is safe to repeat, so after a failure fix the cause and re-run.

    Going back returns the code, the Python packages and frontend\dist to the
    last version that was deployed completely, and restarts the services that
    this run had restarted. Before step 6 there are none, so the site never
    stopped. The git tag "deployed" on this host marks that version; as long
    as there is none, it is the code that is on the disk. A migration that
    went through (step 4) stays in the database. If the migration itself
    fails, the new code stays in place instead, because the way out is to run
    that migration by hand from it (see "Alembic" below). Ctrl+C puts nothing
    back; run the script again after it.

    Local edits: `git reset --hard` throws away any edit to a git-tracked file
    without a word -- that is how a hand-added demo site block once vanished
    from deploy\Caddyfile. So the script refuses to run while tracked files
    are modified, unless -DiscardLocalChanges is given. Host-specific settings
    belong in git-ignored files (backend\.env, backend\.env.demo), which the
    reset never touches, not in tracked ones.

    Alembic: it runs as webapp_svc, which has no DDL rights on purpose
    (db/business-rules.md section 11) but does need to READ the alembic_version
    table (the GRANT is in nssm-setup.md step 6). With the schema already at
    head this step is a no-op. If a FUTURE migration adds a table or column it
    fails with a MySQL permissions error -- that is not this script's bug: an
    operator runs that one migration by hand with root once (same technique as
    nssm-setup.md step 5), grants webapp_svc DML on whatever it created, then
    re-runs this script. The demo schema is never migrated by this script
    (see demo-setup.md).

    Prerequisites (one-time, see the two setup docs):
      - Python 3.11+, Node.js, git, Caddy, NSSM all installed
      - backend\.env (production) and/or backend\.env.demo (demo) already
        created on this host (NOT from git -- copy backend\.env.example and
        fill in the real passwords / JWT secret once; they are git-ignored, so
        `git reset --hard` never touches them)
      - backend\.venv already created (python -m venv backend\.venv)
      - the NSSM service(s) already installed (nssm-setup.md step 8 /
        demo-setup.md step 4)
#>
param(
    [switch]$DryRun,
    [switch]$DiscardLocalChanges
)

$ErrorActionPreference = "Stop"
# Windows PowerShell 5.1 draws a progress bar for Invoke-WebRequest that makes
# it dramatically slower.
$ProgressPreference = "SilentlyContinue"

$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

# Windows service name -> the local port its uvicorn listens on (used for the
# health check after a restart) and the settings file it reads, in backend\.
# Edit here if a host uses others.
$BackendServices = [ordered]@{
    "webapp-backend"      = @{ Port = 8000; EnvFile = ".env" }
    "webapp-backend-demo" = @{ Port = 8001; EnvFile = ".env.demo" }
}

$Dist = "$RepoRoot\frontend\dist"
$DistCopy = "$RepoRoot\frontend\dist.previous"

# What Restore-PreviousVersion needs to know. The commit is noted just before
# the first step that changes this host (the git reset): while it is empty, a
# failure means that nothing was touched.
$PreviousCommit = ""
$DistSaved = $false
$Restarted = @()

# True while the migration runs: the one step after which the new code stays.
$KeepNewCode = $false

function Invoke-Step {
    param(
        [Parameter(Mandatory = $true)][string]$Description,
        [Parameter(Mandatory = $true)][scriptblock]$Command,
        [string]$WorkingDirectory = $RepoRoot
    )
    Write-Host "==> $Description"
    if ($DryRun) {
        Write-Host "    (dry run: not executed)"
        return
    }
    Push-Location $WorkingDirectory
    try {
        $global:LASTEXITCODE = 0
        & $Command
        if ($LASTEXITCODE -ne 0) {
            throw "Step failed with exit code ${LASTEXITCODE}: $Description"
        }
    }
    finally {
        Pop-Location
    }
}

function Test-Administrator {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Wait-ForHealth {
    param(
        [string]$ServiceName,
        [int]$Port
    )
    $url = "http://127.0.0.1:$Port/api/health"
    # By the clock, not by the number of tries: one try on a port that nobody
    # listens on takes Windows two seconds, and the site is down meanwhile.
    $deadline = (Get-Date).AddSeconds(30)
    while ((Get-Date) -lt $deadline) {
        try {
            $response = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 3
            if ($response.StatusCode -eq 200) {
                Write-Host "    $ServiceName answers $url"
                return
            }
        }
        catch {
            # Not up yet (connection refused while uvicorn starts): wait, retry.
        }
        Start-Sleep -Seconds 1
    }
    throw "$ServiceName did not answer $url within 30 seconds after the restart. Look at the service itself (nssm edit $ServiceName) and at what else uses port $Port."
}

function Install-BackendDependencies {
    Invoke-Step -Description "backend: install/update dependencies" -Command {
        & "$RepoRoot\backend\.venv\Scripts\pip.exe" install -r "$RepoRoot\backend\requirements.txt"
    }
}

function Restart-Backend {
    param([string]$ServiceName)
    # Not `nssm restart`: when the backend takes more than about three seconds
    # to stop, nssm 2.24 gives up and never starts it again. `nssm stop` gives
    # up as well, so it is the wait after it that counts.
    Invoke-Step -Description "restart service $ServiceName" -Command {
        nssm stop $ServiceName
        (Get-Service -Name $ServiceName).WaitForStatus("Stopped", "00:00:30")
        nssm start $ServiceName
    }
    if (-not $DryRun) {
        $status = (Get-Service -Name $ServiceName).Status
        if ($status -ne "Running") {
            throw "Service $ServiceName is '$status' after the restart (expected 'Running')."
        }
        Wait-ForHealth -ServiceName $ServiceName -Port $BackendServices[$ServiceName].Port
    }
}

function Restore-PreviousVersion {
    # Every step is tried, even when one before it failed: each of them brings
    # this host closer to a site that works.
    $problems = @()
    try { Invoke-Step -Description "git reset --hard $PreviousCommit" -Command { git reset --hard $PreviousCommit } }
    catch { $problems += $_.Exception.Message }
    try { Install-BackendDependencies }
    catch { $problems += $_.Exception.Message }
    if ($DistSaved) {
        # Over the new build, without deleting it first: Caddy may be reading
        # one of its files. What is left of it is not used by any page, and
        # the next build clears the folder.
        try { Invoke-Step -Description "frontend: put the previous build back" -Command { Copy-Item "$DistCopy\*" $Dist -Recurse -Force } }
        catch { $problems += $_.Exception.Message }
    }
    foreach ($name in $Restarted) {
        try { Restart-Backend -ServiceName $name }
        catch { $problems += $_.Exception.Message }
    }
    if ($problems.Count -gt 0) {
        throw ($problems -join "`n    ")
    }
}

try {
    Write-Host "==> pre-flight checks"

    if (-not (Test-Administrator)) {
        if ($DryRun) {
            Write-Host "    note: not running as administrator -- fine for a dry run, a real deploy needs it"
        }
        else {
            throw "This script restarts Windows services, so it must be run from a PowerShell window opened with 'Run as administrator'."
        }
    }

    foreach ($tool in "git", "npm", "nssm", "caddy") {
        if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
            throw "'$tool' was not found on PATH."
        }
    }

    $installed = @($BackendServices.Keys | Where-Object { Get-Service -Name $_ -ErrorAction SilentlyContinue })
    if ($installed.Count -eq 0) {
        throw "Neither backend service is installed (looked for: $($BackendServices.Keys -join ', ')). Set one up first: deploy\nssm-setup.md step 8 (production) or deploy\demo-setup.md step 4 (demo)."
    }
    Write-Host "    backend service(s) on this host: $($installed -join ', ')"
    foreach ($name in $installed) {
        $settings = "backend\$($BackendServices[$name].EnvFile)"
        if (-not (Test-Path "$RepoRoot\$settings")) {
            throw "$settings was not found, and $name reads its settings from it."
        }
    }

    if (-not $DiscardLocalChanges) {
        $edited = @(git status --porcelain --untracked-files=no)
        if ($LASTEXITCODE -ne 0) {
            throw "git status failed with exit code ${LASTEXITCODE}."
        }
        if ($edited.Count -gt 0) {
            throw ("Tracked files were edited on this host, and the reset to origin/main below would silently throw those edits away:`n    " +
                ($edited -join "`n    ") +
                "`nKeep them (commit them, or move the setting into a git-ignored file) or re-run with -DiscardLocalChanges.")
        }
    }

    Invoke-Step -Description "git fetch origin" -Command { git fetch origin }
    if (-not $DryRun) {
        # Not simply the code on the disk: for a migration that is run by hand,
        # the new version is put there before this script.
        $deployed = git rev-parse --verify --quiet refs/tags/deployed
        if (-not $deployed) {
            $deployed = git rev-parse HEAD
            if ($LASTEXITCODE -ne 0) {
                throw "git rev-parse HEAD failed with exit code ${LASTEXITCODE}."
            }
        }
        $PreviousCommit = $deployed
    }
    Invoke-Step -Description "git reset --hard origin/main" -Command { git reset --hard origin/main }

    Install-BackendDependencies

    # The same import uvicorn starts with: it loads every function of the site
    # and refuses unsafe settings.
    foreach ($name in $installed) {
        $envFile = $BackendServices[$name].EnvFile
        Invoke-Step -Description "backend: check that the new version can start ($name, backend\$envFile)" -WorkingDirectory "$RepoRoot\backend" -Command {
            $before = $env:ENV_FILE
            $env:ENV_FILE = $envFile
            try { & ".\.venv\Scripts\python.exe" -c "import app.main" }
            finally { $env:ENV_FILE = $before }
        }
    }

    if ($installed -contains "webapp-backend") {
        $KeepNewCode = $true
        Invoke-Step -Description "backend: alembic upgrade head (production database from backend\.env; only ever touches app_ tables -- see db/business-rules.md)" -WorkingDirectory "$RepoRoot\backend" -Command {
            & ".\.venv\Scripts\python.exe" -m alembic upgrade head
        }
        $KeepNewCode = $false
    }
    else {
        Write-Host "==> backend: skipping alembic (no production service on this host; the demo schema is migrated by hand, see deploy\demo-setup.md)"
    }

    Invoke-Step -Description "frontend: npm ci" -WorkingDirectory "$RepoRoot\frontend" -Command { npm ci }
    Invoke-Step -Description "frontend: keep a copy of the current build" -Command {
        if (Test-Path $DistCopy) { Remove-Item $DistCopy -Recurse -Force }
        if (Test-Path $Dist) { Copy-Item $Dist $DistCopy -Recurse }
    }
    if (-not $DryRun) { $DistSaved = Test-Path $DistCopy }
    Invoke-Step -Description "frontend: production build" -WorkingDirectory "$RepoRoot\frontend" -Command { npm run build }

    foreach ($name in $installed) {
        if (-not $DryRun) { $Restarted += $name }
        Restart-Backend -ServiceName $name
    }

    $Caddyfile = "$RepoRoot\deploy\Caddyfile"
    Invoke-Step -Description "reload Caddy (picks up the new frontend\dist build and any Caddyfile change)" -Command {
        caddy reload --config $Caddyfile
    }

    Write-Host ""
    if ($DryRun) {
        Write-Host "==> dry run finished -- nothing was changed."
    }
    else {
        git tag --force deployed | Out-Null
        Write-Host "==> done: every step succeeded."
        foreach ($name in $installed) {
            Write-Host ("    {0,-20} http://127.0.0.1:{1}/api/health" -f $name, $BackendServices[$name].Port)
        }
        Write-Host "    Open the site and hard-refresh the browser (Ctrl+F5) to pick up the new frontend build."
    }
}
catch {
    Write-Host ""
    Write-Host "DEPLOY FAILED: $($_.Exception.Message)" -ForegroundColor Red
    if (-not $PreviousCommit) {
        Write-Host "Nothing on this host was changed. Fix the cause and run the script again." -ForegroundColor Red
        exit 1
    }
    if ($KeepNewCode) {
        Write-Host "The site keeps running the old version. The new code stays in place, because its migration may have to be run from it by hand (see 'Alembic' at the top of this script). Then run the script again." -ForegroundColor Red
        exit 1
    }
    Write-Host "Going back to the version this host had before." -ForegroundColor Red
    try {
        Restore-PreviousVersion
    }
    catch {
        Write-Host ""
        Write-Host "GOING BACK FAILED TOO:`n    $($_.Exception.Message)" -ForegroundColor Red
        Write-Host "The site may be down or only partly updated, so look at this host now." -ForegroundColor Red
        exit 1
    }
    Write-Host ""
    Write-Host "This host is back on the version it had before ($($PreviousCommit.Substring(0, 7))), and the site works as before. Fix the cause, then run the script again." -ForegroundColor Yellow
    exit 1
}
