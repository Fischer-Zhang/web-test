# 預設值參數主控台（網頁版）

把既有「預設值參數主控台」Excel/VBA 系統（管理鋼種、公差、退火條件等製程參數）重建成 Vue + FastAPI 網頁系統。資料庫沿用原本的 MySQL `param_store`，和 Excel 並行一段時間後再逐步停用 Excel。

- **業務規則參考**：[`db/business-rules.md`](db/business-rules.md)，欄位規則、驗證規則、並發控制、`change_log` 格式都在這裡，寫程式前先看這份。網頁不以「和 Excel 一樣」為標準，刻意不同的地方列在第 17 節。
- **資料庫結構參考**：[`db/schema_reference.sql`](db/schema_reference.sql)，唯讀參考，同時也是本機開發用 MySQL 容器的建表腳本。
- **完整設計方案**：見方案文件（架構、技術選型、分階段計畫）。

## 目前狀態

功能已完成，目前只部署了 demo 環境。正式環境的安裝步驟寫在 [`deploy/nssm-setup.md`](deploy/nssm-setup.md)，還沒有執行。

### 頁面

| 選單 | 頁面 | 用途 |
|---|---|---|
| 主控台 | 主控台 | 統計數字、列管預設值的完成度、最近修改 |
| 查詢 | 預設值查詢 | 輸入形狀、尺寸（長方形、異形分開填寬、高）、鋼種、客戶、退次，列出實際適用的公差、R角、型體和退火條件；沒有設定的也會寫出來 |
| 查詢 | 總覽 | 一次搜尋公差、鋼種材質、客製退火，點一列就到那筆資料 |
| 查詢 | 修改紀錄 | Excel 和網頁的修改都在這裡，可依類別、動作、日期、修改者、關鍵字篩選 |
| 管理項目 | 管理項目 | 每個性質項目的預設值建好了沒，點一下就到對應的頁面 |
| 管理項目 | 性質項目維護 | 以樹狀維護性質項目，可新增子項目或同層項目 |
| 材質 | 鋼種清單 | 鋼種的基本資料、化學成分、標準退火條件 |
| 材質 | 退火客製 | 個別客戶、產品的退火條件 |
| 材質 | 併爐分組 | 依溫度、時數的容許範圍，把可以同爐的退火條件分在一組 |
| 材質 | 退火規範 | 標準和客製退火條件並列的報表，可列印（A4 橫向） |
| 型體與尺寸 | 公差清單 | 各尺寸段在三種製程狀態下的公差；可插入分段點、合併、刪除 |
| 型體與尺寸 | R角大小、直棒型體、盤線型體 | 依尺寸範圍設定的預設值；可改範圍、插入分段點 |
| 其他預設值 | 包裝方式、金相局部表面 | 之後在 `console_grids` 新增的表也會自動出現在這裡 |
| 使用者管理 | 使用者管理 | 建立帳號、設定角色、重設密碼、強制登出；只有管理員看得到 |

角色有三種：「檢視」只能看，「編輯」可以改資料，「管理員」還可以管理帳號。每個人都能從右上角的選單改自己的密碼。

### 編輯頁面的共通行為

- 改過的格子標橘色，新增的列標綠色，被擋下的格子標紅色。儲存按鈕直接寫出這次會存什麼，例如「修改 3 格、新增 1 筆」。
- 存檔是整批的：只要有一筆不合規則、和別人的修改衝突、或尺寸範圍重疊，整批都不寫入，並指出是哪一格。
- 有未存的修改時，放棄修改、換頁、關閉分頁前都會先問。編輯中登入過期不會丟資料：開新分頁登入，回來再按一次儲存即可。
- 點「最後修改時間」可以看那一筆的修改紀錄。

### 後端 API

後端在本機啟動後，完整規格在 http://localhost:8000/docs 。

| 端點 | 用途 | 規則（`business-rules.md`） |
|---|---|---|
| `/api/auth/*` | 登入、更新憑證、登出、改密碼 | 第 16 節 |
| `/api/dashboard`、`/api/overview`、`/api/change-log` | 主控台、總覽、修改紀錄 | 第 4、5 節 |
| `/api/resolve` | 預設值查詢 | 第 17.3 節 |
| `/api/prop-catalog` | 管理項目 | 第 17.2 節 |
| `/api/grids/*` | 7 個通用表格：欄位設定、讀取、批次存檔 | 第 10 節 |
| `/api/steel-grades/*` | 鋼種清單、新增、修改 | 第 8、12 節 |
| `/api/tolerances` | 公差讀取、批次存檔 | 第 9、13 節 |
| `/api/furnace-groups`、`/api/anneal-report` | 併爐分組、退火規範 | 第 7、14 節 |
| `/api/admin/users/*` | 使用者管理 | 第 15 節 |
| `/api/lookups/{name}` | 下拉選單 | 第 2 節 |

## 專案結構

```
backend/
  app/api/routes/   每組端點一個檔案，只負責收發；規則都在 services
  app/services/     業務規則。grid_engine/ 是 7 個通用表格共用的引擎
  app/models/       app_ 表用 SQLAlchemy ORM；既有 Excel 資料表用 LegacyBase，
                    Alembic 永遠不會碰到後者
frontend/src/
  pages/            每個頁面一個檔案
  utils/            頁面背後的規則（什麼算修改、要送出什麼），純函式，可單元測試
  composables/      載入、未存保護、網址篩選等共用行為
  components/       共用元件
db/                 業務規則文件、資料庫結構參考、種子資料、要用 root 執行的 SQL
deploy/             Windows 主機佈署用的 Caddyfile、deploy.ps1、安裝步驟
.github/            CI（lint + typecheck + test，兩邊都有）
docker-compose.dev.yml   本機開發用 MySQL 容器，不連正式 param_store
```

## 本機開發

### 需求
- Python 3.10 或 3.11+、Node.js 20+、Docker

### 1. 啟動本機開發用 MySQL
```bash
docker compose -f docker-compose.dev.yml up -d
```
這會起一個空的 MySQL 容器，結構跟正式 `param_store` 一致（`db/schema_reference.sql`），**不含任何正式資料**。`down -v` 可以整個重置。

接著載入開發用的種子資料（全是虛構的）。**不載的話**通用表格頁面是空的（欄位設定存在資料庫裡），`pytest` 也會有一批測試失敗：
```bash
# 第一次啟動要幾十秒初始化，這行會等到資料庫真的可以連（-h127.0.0.1 不能省：初始化中的暫時伺服器不開網路）
docker compose -f docker-compose.dev.yml exec -T mysql mysqladmin ping -h127.0.0.1 -uroot -pdevroot --wait=60
docker compose -f docker-compose.dev.yml exec -T mysql mysql --default-character-set=utf8mb4 -uroot -pdevroot param_store < db/console_config_seed.sql
docker compose -f docker-compose.dev.yml exec -T mysql mysql --default-character-set=utf8mb4 -uroot -pdevroot param_store < db/dev_seed.sql
```
只需要載一次（資料留在容器的資料卷裡），`down -v` 重置後要重載；不小心重複載入會停在 `Duplicate entry`，不會多出資料。PowerShell 不支援 `<`，Windows 上請用 cmd 或 Git Bash 執行。

拉到新版而 `db/` 的結構檔或種子檔有變動時，要用 `down -v` 重置再重載，否則一部分測試會失敗。`down -v` 會刪掉本機資料庫裡的所有資料，包括你自己建的帳號。

### 2. 後端
```bash
cd backend
python -m venv .venv          # 若系統沒有 ensurepip，改用 `pip install --user virtualenv && python -m virtualenv .venv`
source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env          # 預設值就能接本機的 docker MySQL，不用改
python -m alembic upgrade head
python scripts/create_user.py --username admin --password "一組密碼" --display-name "你的名字" --role admin
uvicorn app.main:app --reload --port 8000
```

### 3. 前端（另開一個終端機）
```bash
cd frontend
npm install
npm run dev
```
打開 http://localhost:5173，用剛剛建立的帳號登入。Vite dev server 會把 `/api/*` 轉給 `127.0.0.1:8000`，瀏覽器只會看到單一來源，跟正式環境（Caddy 同源代理）行為一致。

## 測試

```bash
# 後端（pytest 需要上面第 1 步的 MySQL 容器和種子資料）
cd backend && source .venv/bin/activate
python -m ruff check app scripts alembic
python -m mypy app
python -m pytest -q

# 前端
cd frontend
npm run lint
npm run typecheck
npm test
npm run build
```

`pytest` 會清空本機資料庫的登入帳號（`app_users`），跑完要用 `create_user.py` 重建一個才能登入。

CI（`.github/workflows/ci.yml`）在每次 push / PR 都會自動跑這些（後端的部分含一個 MySQL service container）。

## 佈署

佈署目標是另一台跑 MySQL 的 Windows 主機，正式環境和 demo 可以並存。第一次佈署前的手動安裝步驟：正式環境見 [`deploy/nssm-setup.md`](deploy/nssm-setup.md)，demo 見 [`deploy/demo-setup.md`](deploy/demo-setup.md)。裝好之後，每次更新只要在那台主機上跑：
```powershell
cd C:\apps\web-test
.\deploy\deploy.ps1
```
`deploy.ps1` 只會部署 `origin/main` 的內容。

更新後不用清瀏覽器快取：瀏覽器每次開啟都會先確認有沒有新版（`deploy/Caddyfile` 的 `always_current`）。更新當下已經開著的分頁，點到別的頁面時會提示重新載入。

另外有一支只需要執行一次的 SQL：[`db/link_corner_radius.sql`](db/link_corner_radius.sql) 把「R角大小」連到管理項目。網站帳號沒有權限改這項設定，要用 root 執行，用法寫在檔頭。

部署時機刻意不自動化（不接 CI/CD webhook）——這是工廠在用的正式參數系統，何時換版要人為決定。

## 安全性提醒

- 後端連線不用 Excel 現在用的 `root`，另外建一個權限收斂過的 `webapp_svc` 帳號（授權清單見 `db/business-rules.md`）。
- `backend/.env`、正式環境的任何密碼/JWT 密鑰都不進版控。
- `預設值參數主控台.xlsm`（含真實生產資料）**不要**加進這個 repo。
- 登入有節流：同一帳號連續輸錯 5 次鎖 15 分鐘（含正確密碼也拒絕），改密碼時輸錯目前的密碼也算在內；登出與管理員「強制登出」會讓已發出的 access token 立刻失效。後端在 `COOKIE_SECURE=true` 時若 `JWT_SECRET` 是範本預設值或不到 32 位元組會拒絕啟動；Caddy 會送安全回應標頭（CSP 先 Report-Only，改強制的步驟在 `deploy/Caddyfile` 註解）。取捨、上線順序（要先跑 migration）與主機更新步驟見 `db/business-rules.md` 第 16 節。
