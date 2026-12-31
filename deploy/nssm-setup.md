# Windows 主機一次性安裝步驟

這份文件是「在正式主機上，第一次佈署前」要手動做一次的事；之後每次更新都只要跑 `deploy\deploy.ps1`。

## 1. 安裝基礎工具
- Git for Windows
- Python 3.11+（確認已加入 PATH）
- Node.js（LTS 版即可）
- [NSSM](https://nssm.cc/download)（把任意執行檔包成 Windows 服務的工具）
- [Caddy for Windows](https://caddyserver.com/download)

## 2. Clone 這個 repo
```powershell
git clone <repo-url> C:\apps\web-test
cd C:\apps\web-test
```
`deploy\Caddyfile` 裡 `root *` 那行的路徑要跟這裡一致（預設就是 `C:/apps/web-test/frontend/dist`，如果 clone 到別的路徑記得改）。

## 3. 後端：建立 venv、裝套件、填 `.env`
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
copy .env.example .env
notepad .env
```
`.env.example` 複製過來的內容，這四行一定要改，不是只改密碼：
- `DB_PORT=3307` → **改成 `3306`**（這是本機開發用容器的 port，正式 MySQL 是標準的 `3306`；漏改這行會在下一步 migration 連線失敗，錯誤訊息長得像網路/防火牆問題，其實是連錯 port，第一次正式部署就踩到這個坑）
- `DB_PASSWORD=devpass` → 改成真正的 `webapp_svc` 密碼（下一步才會建這個帳號，先想好、記下來）
- `JWT_SECRET=change-me-in-.env` → 改成一組隨機字串（至少 32 個位元組，例如 `python -c "import secrets; print(secrets.token_urlsafe(48))"`；`COOKIE_SECURE=true` 時，若還是範本預設值或太短，後端會拒絕啟動）
- `COOKIE_SECURE=false` → 改成 `true`

`.env` 不在版控裡（`.gitignore` 排除），`git reset --hard`（deploy.ps1 會做）不會動到它。

## 4. 資料庫：建立 `webapp_svc` 帳號
在 MySQL 上（這台主機本身）執行一次，完整授權清單見 `db/business-rules.md` 的「`webapp_svc` 建議授權清單」一節。**不要**給 `test` 表權限、不要給任何 DDL 權限。

這時候先執行該節**第一批** `CREATE USER`／`GRANT`（涵蓋既有的 Excel 資料表）就好；`app_users`／`app_refresh_tokens` 的授權要等第 5 步建出表之後才能下（MySQL 不能對不存在的表下 GRANT），見第 6 步。

## 5. 執行一次 migration（建立 `app_users`／`app_refresh_tokens`）
**這一步不能用 `webapp_svc`**——它故意沒有任何 DDL 權限，建表要用 `root`（或另一個有 DDL 權限的帳號）。`.env` 裡填的是 `webapp_svc`，所以這裡用環境變數暫時覆蓋，不用真的去改 `.env` 檔：

```powershell
$env:DB_USER = "root"
$env:DB_PASSWORD = "<root 密碼>"
.\.venv\Scripts\python.exe -m alembic upgrade head
Remove-Item Env:\DB_USER
Remove-Item Env:\DB_PASSWORD
```

跑完之後這兩個環境變數就清掉，之後的指令（含下面的建管理員帳號、之後常駐的服務）都還是用 `.env` 裡的 `webapp_svc`。

## 6. 補 `webapp_svc` 對 `app_users`／`app_refresh_tokens`／`alembic_version` 的授權
第 5 步建出表之後，回 MySQL 補上 `db/business-rules.md`「`webapp_svc` 建議授權清單」一節**第二批**的三個 GRANT：前兩個是登入、使用者管理頁要用到的；第三個是 `alembic_version` 的 `SELECT`——之後每次更新，`deploy\deploy.ps1` 的 alembic 步驟是用 `webapp_svc` 跑的，就算沒有任何 migration 要執行，也得先讀得到這張版本表，沒有這行會在 `SELECT command denied ... alembic_version` 那步被擋下來。

## 7. 建立第一個管理員帳號
```powershell
.\.venv\Scripts\python.exe scripts\create_user.py --username <帳號> --password "<密碼>" --display-name "<顯示名稱>" --role admin
```

## 8. 用 NSSM 把後端包成 Windows 服務
```powershell
nssm install webapp-backend "C:\apps\web-test\backend\.venv\Scripts\uvicorn.exe" "app.main:app --host 127.0.0.1 --port 8000"
nssm set webapp-backend AppDirectory "C:\apps\web-test\backend"
nssm set webapp-backend Start SERVICE_AUTO_START
nssm start webapp-backend
```
確認：`curl http://127.0.0.1:8000/api/health` 回 `{"status":"ok"}`。

## 9. 前端：第一次 build
```powershell
cd ..\frontend
npm ci
npm run build
```

## 10. 啟動 Caddy
```powershell
cd ..\deploy
caddy run --config Caddyfile
```
第一次連線時瀏覽器會警告「不受信任的憑證」（`tls internal` 簽的自簽憑證），照 Caddy 的指示把它的本機 CA 加入信任即可，公司內網用這個就夠；之後如果有正式網域要換成真的憑證。

把 Caddy 也用 NSSM 包成服務（開機自動啟動），作法同第 8 步。

## 之後每次更新
在這台主機上，用「**以系統管理員身分執行**」開 PowerShell（重啟 Windows 服務需要），然後：
```powershell
cd C:\apps\web-test
.\deploy\deploy.ps1
```
腳本會自動偵測這台裝了哪些後端服務——`webapp-backend`（正式）和／或 `webapp-backend-demo`（demo，見 `deploy/demo-setup.md`）——然後依序：`git fetch` + `git reset --hard origin/main` → pip 更新套件 → 試載入新版後端，確認它能啟動 → alembic（只有裝了正式服務才跑）→ `npm ci` + build → 重啟每個偵測到的服務並等它回應 `/api/health` → `caddy reload`。

- **任何一步失敗就停下來**並印出原因，不會再一路跑到最後還印 done；最後印出 `done: every step succeeded` 才代表每一步都成功。每一步重跑都是安全的，修好原因後直接再跑一次。
- **失敗時自動退回上一次部署成功的版本**（程式、Python 套件、前端），再印出 `back on the version it had before`。新版後端不能載入時（例如程式寫錯、少了套件或設定），在重啟服務之前就會發現，網站不會中斷；重啟後才沒有回應的，會退回舊版再重啟一次，這段時間網站打不開。印出 `GOING BACK FAILED TOO` 時表示退回也失敗，要馬上到主機上看。已經成功的 migration 不會還原。上一次成功的版本記在主機的 git 標籤 `deployed`，不要刪掉它。
- **想先看會做什麼、不要動任何東西**：`.\deploy\deploy.ps1 -DryRun`。
- **主機上改過被 git 追蹤的檔案時，腳本會拒絕執行**，因為 `git reset --hard` 會把那些修改靜靜丟掉。主機專屬的設定請放在 git 忽略的檔案裡（`backend\.env`、`backend\.env.demo`）。確定要丟掉那些修改再加 `-DiscardLocalChanges`。
- **只有「新增的 migration 要建新表／改欄位」時 alembic 那步才會報權限錯誤**（`webapp_svc` 沒有 DDL 權限，是故意的）：先照第 5 步的作法手動用 `root` 跑一次那個新 migration、補上對新表的權限，再重跑腳本。只有這一步失敗時不會退回舊版，因為要用新的程式手動跑那個 migration；網站仍然跑著舊版。沒有新 migration 時，這一步只是讀版本表、什麼都不做（所以第 6 步要補 `alembic_version` 的 `SELECT`）。細節見 `deploy/deploy.ps1` 檔頭的註解。
