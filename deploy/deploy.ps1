<#
    deploy.ps1 -- manual, operator-triggered deploy of this repo to the
    Windows host that already runs MySQL (param_store). Run this ON that
    host, after `git clone`-ing the repo there once and completing the
    one-time setup in deploy/nssm-setup.md.

    This is intentionally NOT wired to any webhook/CI auto-trigger: this is
    a production parameter system, so *when* a new version goes live should
    stay a deliberate human action (RDP in, run this script), not something
    that fires on every `git push`. See the plan's deployment section for
    the reasoning and the optional self-hosted-runner path if that's ever
    wanted later.

    Prerequisites (one-time, see deploy/nssm-setup.md):
      - Python 3.11+, Node.js, git, Caddy, NSSM all installed
      - backend\.env already created on this host (NOT from git -- copy
        backend\.env.example and fill in the real webapp_svc password / JWT
        secret once; .env is git-ignored so `git reset --hard` never touches it)
      - backend\.venv already created (python -m venv backend\.venv)
      - NSSM service "webapp-backend" already installed, pointed at
        backend\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
#>

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

Write-Host "==> git fetch + reset to origin/main"
git fetch origin
git reset --hard origin/main

Write-Host "==> backend: install/update dependencies"
& "$RepoRoot\backend\.venv\Scripts\pip.exe" install -r "$RepoRoot\backend\requirements.txt"

Write-Host "==> backend: alembic upgrade head (only ever touches app_ tables -- see db/business-rules.md)"
Push-Location "$RepoRoot\backend"
& ".\.venv\Scripts\python.exe" -m alembic upgrade head
Pop-Location

Write-Host "==> frontend: npm ci + production build"
Push-Location "$RepoRoot\frontend"
npm ci
npm run build
Pop-Location

Write-Host "==> restarting backend service"
nssm restart webapp-backend

Write-Host "==> reloading Caddy (picks up the new frontend\dist build)"
caddy reload --config "$RepoRoot\deploy\Caddyfile"

Write-Host "==> done. Check: https://localhost/api/health and the site itself."
