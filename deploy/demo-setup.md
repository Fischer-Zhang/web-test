# Demo 環境設置（獨立 schema，不影響正式 `param_store`）

目的：在同一台正式主機上另外跑一份網頁 demo，給同事/主管用瀏覽器看，資料是正式資料的去識別化快照，跟正式的 `param_store`、正式的登入帳號完全分開——demo 上做任何操作都不會碰到正式資料。

前提：已經照 `deploy/nssm-setup.md` 把正式環境（`param_store` + `webapp_svc` + `webapp-backend` 服務 + Caddy）架好。這份文件只處理「多一份 demo」要額外做的事，前面的步驟不重做。

---

## 1. 建立 demo schema + 去識別化資料 + demo 專用 DB 帳號

在主機上，用有權限讀 `param_store` 並建立資料庫/帳號的帳號（例如 root）執行：

```powershell
mysql -u root -p < db\demo_setup.sql
```

這個腳本會做的事（細節見檔案內註解）：
- 建立全新的 `param_store_demo` schema。
- 把 17 張正式表的結構+資料複製過去（`test` 表本來就不在範圍內，不會複製）。
- 對 `param_store_demo`（絕對不會碰 `param_store`）做幾個去識別化處理：客戶/產品名稱一對一換成「示範客戶-01」「示範客戶-02」…；`updated_by`/`created_by` 換成 `demo-user`；`change_log` 的異動人、備註清空，退火客製那張表的歷史 record_key 文字換成通用佔位字串。
- 建立 `webapp_demo`@`127.0.0.1` 帳號，權限範圍只到 `param_store_demo`，對正式 `param_store` **沒有任何權限**。

執行前先打開 `db/demo_setup.sql`，把 `CREATE USER ... IDENTIFIED BY '<...>'` 那行的密碼换成你自己訂的一組新密碼（跟正式 `webapp_svc` 的密碼不要一樣）。

執行完，腳本最後會印出三個表的列數，跟正式庫核對一下筆數有沒有對上（客戶名稱換了，但筆數應該完全一致）。

## 2. 第二份後端設定（指向 demo schema）

在主機上複製一份 `.env`（**不要**覆蓋正式用的那份）：

```powershell
Copy-Item backend\.env backend\.env.demo
```

編輯 `backend\.env.demo`：

```ini
DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=webapp_demo
DB_PASSWORD=<步驟 1 設的那組密碼>
DB_NAME=param_store_demo
JWT_SECRET=<另外重新產生一組，不要跟正式共用——這樣 demo 簽出來的 token 對正式後端無效，反之亦然>
COOKIE_SECURE=true
```

`app/core/config.py` 的設定讀取支援 `ENV_FILE` 這個環境變數覆蓋預設的 `.env` 路徑（專門為了這種「同一份程式碼、兩份設定」的場景），所以只要在跑 migration 的這個 shell session 裡先設一下：

```powershell
cd backend
$env:ENV_FILE = ".env.demo"
.venv\Scripts\python.exe -m alembic upgrade head
```

這樣 migration 就會對著 `param_store_demo` 建出全新、空的 `app_users`/`app_refresh_tokens`（demo 登入帳號從頭開始，不會混到正式帳號）。

migration 跑完後，回到 MySQL 補上 demo 帳號對這兩張新表的權限（`demo_setup.sql` 執行當下這兩張表還不存在，所以沒辦法先授權）：

```sql
GRANT SELECT, INSERT, UPDATE, DELETE ON param_store_demo.app_users           TO 'webapp_demo'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE ON param_store_demo.app_refresh_tokens  TO 'webapp_demo'@'127.0.0.1';
FLUSH PRIVILEGES;
```

建立一個 demo 專用的管理員帳號（跟正式帳號密碼不要共用）：

同一個 shell session（`$env:ENV_FILE` 還在）接著跑：

```powershell
.venv\Scripts\python.exe scripts\create_user.py --username demo --password "<自訂密碼>" --display-name "Demo" --role admin
```

## 3. 把第二份後端包成另一個 Windows 服務

```powershell
nssm install webapp-backend-demo "C:\apps\web-test\backend\.venv\Scripts\python.exe" "-m uvicorn app.main:app --host 127.0.0.1 --port 8001"
nssm set webapp-backend-demo AppDirectory "C:\apps\web-test\backend"
nssm set webapp-backend-demo AppEnvironmentExtra "ENV_FILE=C:\apps\web-test\backend\.env.demo"
nssm start webapp-backend-demo
```

（跟正式的 `webapp-backend` 服務一樣的做法，只是 port 換成 `8001`、指到 `.env.demo`。）

## 4. Caddy：另開一個 port，直接重用現成的前端 build

不用另外切路徑前綴（會牽扯到 Vite base path 設定），直接在 `deploy/Caddyfile` 多加一個監聽別的 port 的 site block最簡單，前端程式碼完全不用動：

```caddyfile
:8444 {
    tls internal

    handle /api/* {
        reverse_proxy 127.0.0.1:8001
    }

    handle {
        root * C:/apps/web-test/frontend/dist
        file_server
        try_files {path} /index.html
    }
}
```

`caddy reload --config deploy\Caddyfile` 後，demo 網址就是 `https://<主機IP>:8444`，用上面建立的 `demo`/`<自訂密碼>` 登入即可。正式網址（443）完全不受影響，兩邊是兩個獨立的後端行程、兩個獨立的資料庫 schema。

## 5. 以後 demo 要更新

- 想要讓 demo 的程式碼（功能、畫面）跟上最新開發：正常跑 `deploy/deploy.ps1` 更新正式環境後，額外重啟一下 `webapp-backend-demo` 服務（`nssm restart webapp-backend-demo`）即可——因為兩個後端共用同一份 repo 程式碼、同一份 `frontend/dist`，差別只在各自的 `.env*`。
- 想要讓 demo 的「資料」重新對齊正式最新資料：重跑一次本文件的步驟 1（`db/demo_setup.sql` 裡的 `CREATE DATABASE IF NOT EXISTS`/`CREATE TABLE`會在表已存在時報錯，所以重跑前先手動 `DROP DATABASE param_store_demo;`，再整個跑一次）。

## 安全提醒

- `webapp_demo` 帳號對正式 `param_store` 沒有任何 GRANT，就算 demo 網頁被破解也碰不到正式資料。
- demo 的 JWT 密鑰、DB 密碼都跟正式環境不同，demo 外洩不影響正式環境的登入安全。
- `param_store_demo` 仍然是這台正式主機上的資料庫，備份/防火牆等主機層級的防護跟正式庫是共用的——這個方案解決的是「資料跟帳號隔離」，不是「主機層級隔離」（那是本文件一開始評估時提到的方案 C，成本高很多，目前沒有採用）。
