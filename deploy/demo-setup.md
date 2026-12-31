# Demo 環境設置（獨立 schema，不影響正式 `param_store`）

目的：在同一台正式主機上另外跑一份網頁 demo，給同事/主管用瀏覽器看，資料是正式資料的去識別化快照，跟正式的 `param_store`、正式的登入帳號完全分開——demo 上做任何操作都不會碰到正式資料。

前提：**不需要**先把正式環境（`webapp_svc` 帳號、正式 `.env`、正式的 `webapp-backend` 服務、正式的 Caddy 443 站台）整個架好——demo 跟正式環境除了共用「這台主機」「這份 repo 的程式碼」「這台主機上的 MySQL server」之外，其餘全部獨立，可以先只做 demo，正式環境晚點再說。真正需要先做的只有三件事（跟 `deploy/nssm-setup.md` 的第 1–2 步一樣）：

1. 這台主機裝好 Git、Python 3.11+、Node.js、[NSSM](https://nssm.cc/download)、[Caddy](https://caddyserver.com/download)。
2. `git clone <repo-url> C:\apps\web-test`（如果還沒 clone 過）。
3. 這台主機上本來就在跑的 MySQL server 要連得到、有一個能讀 `param_store` 並建資料庫/帳號的帳號（例如 root）——這本來就存在，Excel 現在也是連這個。

以下步驟全部只處理 demo 要額外做的事，不會動到（也不需要）正式環境的任何一塊。

---

## 1. 後端 venv + 前端 build（第一次做一次）

```powershell
cd C:\apps\web-test\backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt

cd ..\frontend
npm ci
npm run build
```

這兩個是正式環境之後也會共用的東西（demo 跟正式環境本來就是同一份 repo、同一份 `frontend\dist`），先做起來，之後架正式環境時這步就不用重做。

## 2. 建立 demo schema + 去識別化資料 + demo 專用 DB 帳號

先打開 `db/demo_setup.sql`，把 `CREATE USER ... IDENTIFIED BY '<...>'` 那行的密碼換成你自己訂的一組新密碼（跟正式 `webapp_svc` 的密碼不要一樣）。

然後在主機上開「命令提示字元」（cmd，**不是 PowerShell**：PowerShell 不支援 `<`），用有權限讀 `param_store` 並建立資料庫/帳號的帳號（例如 root）執行：

```bat
cd /d C:\apps\web-test
set PATH=%PATH%;C:\Program Files\MySQL\MySQL Server 8.0\bin
mysql --default-character-set=utf8mb4 -u root -p < db\demo_setup.sql
mysql --default-character-set=utf8mb4 -u root -p param_store_demo < db\link_corner_radius.sql
```

`set PATH` 那行讓 cmd 找得到 `mysql`（MySQL 安裝時不會自動加），只對這個視窗有效。MySQL 裝在別的資料夾就換成你的路徑。

`demo_setup.sql` 會做的事（細節見檔案內註解）：
- 建立全新的 `param_store_demo` schema。
- 把 17 張正式表的結構+資料複製過去（`test` 表本來就不在範圍內，不會複製）。
- 對 `param_store_demo`（絕對不會碰 `param_store`）做幾個去識別化處理：客戶/產品名稱一對一換成「示範客戶-01」「示範客戶-02」…；`updated_by`/`created_by` 換成 `demo-user`；`change_log` 的異動人、備註清空，退火客製那張表的歷史 record_key 文字換成通用佔位字串。
- 建立 `webapp_demo`@`127.0.0.1` 帳號，權限範圍只到 `param_store_demo`，對正式 `param_store` **沒有任何權限**。

執行完，腳本最後會印出三個表的列數，跟正式庫核對一下筆數有沒有對上（客戶名稱換了，但筆數應該完全一致）。

`link_corner_radius.sql` 把「R角大小」連到管理項目，沒有執行的話，管理項目頁的兩個 R角項目會一直顯示「未建置」。最後應該列出偶正形類、長方形類各一筆。

> **demo 已經架好、只是更新到有「管理項目」頁的版本**：這一節只需要補跑 `link_corner_radius.sql` 那一行。它可以重複執行，已經連好的不會再多一筆。

## 3. 後端設定檔（指向 demo schema）

在主機上複製一份範本（這裡還沒有正式的 `backend\.env`，所以直接從 `.env.example` 複製，不是從 `.env`）：

```powershell
cd C:\apps\web-test\backend
Copy-Item .env.example .env.demo
```

編輯 `backend\.env.demo`：

```ini
DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=webapp_demo
DB_PASSWORD=<步驟 2 設的那組密碼>
DB_NAME=param_store_demo
JWT_SECRET=<另外重新產生一組，不要跟正式共用——這樣 demo 簽出來的 token 對正式後端無效，反之亦然>
# （JWT_SECRET 至少 32 個位元組，產生方式：python -c "import secrets; print(secrets.token_urlsafe(48))"。
#  COOKIE_SECURE=true 時，若還是範本預設值或太短，後端會拒絕啟動。）
COOKIE_SECURE=true
```

`app/core/config.py` 的設定讀取支援 `ENV_FILE` 這個環境變數覆蓋預設的 `.env` 路徑（專門為了這種「同一份程式碼、兩份設定」的場景），所以只要在跑 migration 的這個 shell session 裡先設一下：

```powershell
cd backend
$env:ENV_FILE = ".env.demo"
```

**⚠️ 這裡不能直接跑 `alembic upgrade head`**：`.env.demo` 裡的 `DB_USER=webapp_demo` 跟正式的 `webapp_svc` 一樣，故意沒有任何 DDL 權限，建表會被 MySQL 拒絕（`CREATE command denied`）。這一步要暫時用 `root` 蓋過去：

```powershell
$env:DB_USER = "root"
$env:DB_PASSWORD = "<root 密碼>"
.venv\Scripts\python.exe -m alembic upgrade head
Remove-Item Env:\DB_USER
Remove-Item Env:\DB_PASSWORD
```

（這兩個環境變數的優先權比 `.env.demo` 檔案裡的設定高，跑完就清掉，`$env:ENV_FILE` 不用動，後面的指令一樣讀 `.env.demo`、一樣是 `webapp_demo`。）這樣 migration 就會對著 `param_store_demo` 建出全新、空的 `app_users`/`app_refresh_tokens`（demo 登入帳號從頭開始，不會混到正式帳號）。

migration 跑完後，回到 MySQL 補上 demo 帳號對這兩張新表的權限（`demo_setup.sql` 執行當下這兩張表還不存在，所以沒辦法先授權）：

```sql
GRANT SELECT, INSERT, UPDATE, DELETE ON param_store_demo.app_users           TO 'webapp_demo'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE ON param_store_demo.app_refresh_tokens  TO 'webapp_demo'@'127.0.0.1';
FLUSH PRIVILEGES;
```

建立一個 demo 專用的管理員帳號（跟正式帳號密碼不要共用）：

同一個 shell session（`$env:ENV_FILE` 還在，`DB_USER`/`DB_PASSWORD` 已經清掉、所以這步是用 `webapp_demo` 執行，補完權限後沒問題）接著跑：

```powershell
.venv\Scripts\python.exe scripts\create_user.py --username demo --password "<自訂密碼>" --display-name "Demo" --role admin
```

登入後，請從入口頁進「使用者管理」，替每個人建立自己的帳號，不要共用 `demo`。每個登入的人都能改自己帳號的密碼，共用帳號被改掉，其他人就進不來；有人連續輸錯 5 次密碼，所有人也會一起被鎖 15 分鐘。

## 4. 把後端包成一個 Windows 服務

```powershell
nssm install webapp-backend-demo "C:\apps\web-test\backend\.venv\Scripts\python.exe" "-m uvicorn app.main:app --host 127.0.0.1 --port 8001"
nssm set webapp-backend-demo AppDirectory "C:\apps\web-test\backend"
nssm set webapp-backend-demo AppEnvironmentExtra "ENV_FILE=C:\apps\web-test\backend\.env.demo"
nssm start webapp-backend-demo
```

（之後如果也要架正式環境，正式的 `webapp-backend` 服務作法一樣，只是 port 用 `8000`、指到正式的 `.env`。）

## 5. Caddy：開一個 port 給 demo 用，直接重用剛剛 build 好的前端

不用切路徑前綴（會牽扯到 Vite base path 設定），用一個 port 最簡單，前端程式碼完全不用動。這個 `8444` 站台**已經寫在 repo 的 `deploy/Caddyfile` 裡**（跟正式站台同一個檔案，同一個檔案裡可以有多個 site block），`git clone`／`git pull` 之後就有了，**不用在主機上手動加**。它的內容大致是：

```caddyfile
localhost:8444, 127.0.0.1:8444, 192.168.0.67:8444 {
	tls internal

	handle /api/* {
		reverse_proxy 127.0.0.1:8001
	}

	handle {
		root * C:/apps/web-test/frontend/dist
		try_files {path} /index.html
		encode gzip
		file_server
	}
}
```

> ⚠️ **站台位址一定要把「你用來連線的每個名稱」都列出來，包含這台主機的區網 IP。** Caddy 只會替它知道的名稱發憑證；用 IP 連線時瀏覽器不會送伺服器名稱，所以如果位址只寫 `:8444`（沒有任何名稱），`https://<主機IP>:8444` 的 TLS 握手會失敗（Chrome 顯示 `ERR_SSL_PROTOCOL_ERROR`，Windows 的 curl 顯示 `SEC_E_INTERNAL_ERROR`），只有 `https://localhost:8444` 打得開。上面範例裡的 `192.168.0.67` 是目前這台主機的區網 IP：換主機、或 IP 變了，就改 repo 裡這一行再部署（最好把這個 IP 設成固定）。想用主機名稱連的話，也要把那個名稱加進清單。
>
> ⚠️ **不要在主機上直接改 `deploy\Caddyfile`（或任何被 git 追蹤的檔案）。** `deploy\deploy.ps1` 一開始會 `git reset --hard`，主機上對追蹤檔案的修改會被靜靜丟掉。這份文件以前的作法是叫人在主機上把 `:8444` 區塊加進這個檔案，結果下一次部署之後區塊消失、demo 站台就打不開了。現在要改 Caddy 設定就改 repo 裡的檔案再部署；`deploy.ps1` 也會在偵測到主機上有這種修改時拒絕執行（要丟掉它們才加 `-DiscardLocalChanges`）。
>
> 如果你的主機是照舊版文件做的、`deploy\Caddyfile` 裡已經有手動加的 `:8444` 區塊，`deploy.ps1` 會因為偵測到這個本機修改而拒絕執行。這種情況加 `-DiscardLocalChanges` 重跑即可：repo 版本裡的 `:8444` 區塊內容一樣，丟掉手動加的那份沒有影響。

這台主機如果還沒跑過 Caddy，第一次用這個指令啟動（前景執行，方便先確認沒有錯誤訊息）：

```powershell
cd C:\apps\web-test\deploy
caddy run --config Caddyfile
```

第一次連線瀏覽器會警告「不受信任的憑證」（`tls internal` 的自簽憑證），照 Caddy 的提示把它的本機 CA 加入信任即可。確認 `https://<主機IP>:8444` 能連上、能用 `demo`/`<自訂密碼>` 登入之後，把它也用 NSSM 包成服務（開機自動啟動），做法同第 4 步：

```powershell
nssm install caddy "C:\path\to\caddy.exe" "run --config C:\apps\web-test\deploy\Caddyfile"
nssm set caddy AppDirectory "C:\apps\web-test\deploy"
nssm start caddy
```

如果主機上已經有 Caddy 服務在跑（例如之前就架了正式環境），改成 `caddy reload --config deploy\Caddyfile` 讓它讀到 `:8444` 站台即可，不用重裝服務（之後每次跑 `deploy.ps1` 也會自動 reload）。

demo 網址是 `https://<主機IP>:8444`（這個 IP 必須在上面的站台位址清單裡），在主機本機也可以用 `https://localhost:8444`。正式網址（443，如果之後也架的話）完全不受影響，兩邊是兩個獨立的後端行程、兩個獨立的資料庫 schema。

## 6. 以後 demo 要更新

- 想要讓 demo 的程式碼（功能、畫面）跟上最新開發：在「以系統管理員身分執行」的 PowerShell 跑 `deploy\deploy.ps1` 即可。腳本會偵測這台裝了哪些後端服務，有 `webapp-backend-demo` 就自動重啟它並等它回應 `/api/health`，新版不能啟動時會自動退回舊版（見 `deploy/nssm-setup.md` 的「之後每次更新」）；只有 demo、沒有正式環境的主機也能跑（會略過 alembic，那一步是對正式庫用的）。兩個後端共用同一份 repo 程式碼、同一份 `frontend/dist`，差別只在各自的 `.env*`。
- demo 的 schema（之後如果有新 migration）腳本**不會**幫你跑：照第 3 步的作法，用 `root` 暫時覆蓋 `DB_USER`／`DB_PASSWORD`、設好 `ENV_FILE` 後手動執行一次，再補 `webapp_demo` 對新表的權限。
- 想要讓 demo 的「資料」重新對齊正式最新資料：要先刪掉整個 `param_store_demo` 再重建（表已經存在的話，`db/demo_setup.sql` 會報錯）。**登入帳號也存在這個資料庫裡，所以要先備份、重建後再放回去。** 用「以系統管理員身分執行」的 cmd 一行一行執行，上一行成功才跑下一行：

  ```bat
  cd /d C:\apps\web-test
  set PATH=%PATH%;C:\Program Files\MySQL\MySQL Server 8.0\bin
  nssm stop webapp-backend-demo
  mysqldump --default-character-set=utf8mb4 -u root -p param_store_demo app_users app_refresh_tokens alembic_version > %TEMP%\demo_accounts.sql
  mysql -u root -p -e "DROP DATABASE param_store_demo"
  mysql --default-character-set=utf8mb4 -u root -p < db\demo_setup.sql
  mysql --default-character-set=utf8mb4 -u root -p param_store_demo < db\link_corner_radius.sql
  mysql --default-character-set=utf8mb4 -u root -p param_store_demo < %TEMP%\demo_accounts.sql
  del %TEMP%\demo_accounts.sql
  nssm start webapp-backend-demo
  ```

  ⚠️ `DROP DATABASE` 那行執行前，確認寫的是 `param_store_demo`，不是正式的 `param_store`。`webapp_demo` 帳號和它的權限不會被刪掉，所以 `demo_setup.sql` 裡的密碼不用再改，第 3 步也不用重做。在 demo 上改過的資料會全部換掉，修改紀錄也是。

## 安全提醒

- `webapp_demo` 帳號對正式 `param_store` 沒有任何 GRANT，就算 demo 網頁被破解也碰不到正式資料。
- demo 的 JWT 密鑰、DB 密碼都跟正式環境不同，demo 外洩不影響正式環境的登入安全。
- `param_store_demo` 仍然是這台正式主機上的資料庫，備份/防火牆等主機層級的防護跟正式庫是共用的——這個方案解決的是「資料跟帳號隔離」，不是「主機層級隔離」（那是本文件一開始評估時提到的方案 C，成本高很多，目前沒有採用）。
