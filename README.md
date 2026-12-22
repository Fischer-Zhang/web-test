# 預設值參數主控台（網頁版）

把既有「預設值參數主控台」Excel/VBA 系統（管理鋼種、公差、退火條件等製程參數）重建成 Vue + FastAPI 網頁系統，資料庫沿用原本的 MySQL `param_store`，與 Excel 並行一段時間後再逐步停用。

- **完整設計方案**：見方案文件（架構、技術選型、三種樂觀並發控制模式、分階段計畫）。
- **業務規則參考**：[`db/business-rules.md`](db/business-rules.md) — 從 VBA 反推、已對照正式資料庫核對過的欄位規則、驗證規則、`change_log` 格式等，寫程式前先看這份。
- **資料庫結構參考**：[`db/schema_reference.sql`](db/schema_reference.sql) — 唯讀參考，同時也是本機開發用 MySQL 容器的建表腳本。

## 目前狀態

**Phase 1（認證）+ Phase 2（唯讀頁面）+ Phase 3（通用表格引擎）+ Phase 4（鋼種清單／編輯）+ Phase 5（公差清單）+ Phase 6（併爐分組、退火規範報表）+ Phase 7（使用者管理頁）已完成並驗證**：
- repo 骨架、CI、本機 docker-compose MySQL、`db/dev_seed.sql`／`db/console_config_seed.sql`（本機開發用的假資料／真實 console_fields 設定）
- 後端 FastAPI：認證（登入／refresh／登出，httpOnly cookie、CSRF 標頭檢查、Argon2 密碼雜湊、JWT）；`GET /api/dashboard`、`GET /api/overview`、`GET /api/change-log`；`/api/grids` 系列（通用表格引擎：schema／讀取／批次存檔，含完整驗證規則與樂觀並發控制，見 `db/business-rules.md` 第 10 節）；`/api/steel-grades` 系列（鋼種清單／新增／編輯，含化學成分、退火條件巢狀表單，SQLAlchemy 原生 `version_id_col` 樂觀鎖，見第 12 節）；`/api/tolerances`（公差清單，段級鎖＋全批次 all-or-nothing 的批次存檔，另有同組尺寸段不可重疊的檢查，見第 13 節）；`/api/furnace-groups`、`/api/anneal-report`（併爐分組演算法、標準+客製退火條件並列報表，唯讀，見第 14 節）；`/api/admin/users` 系列（使用者管理，admin 專屬，含防鎖死規則與真正的並發鎖，見第 15 節）；`/api/lookups/{name}`（國籍規格／類別／退火型式／製程狀態等下拉清單，見第 2 節）
- 前端 Vue 3 + Vite + Element Plus：登入頁、共用版面（`AppLayout.vue`）、主控台、總覽、修改紀錄、通用表格清單頁 + 一個共用的 `DynamicGridView.vue`（同一元件撐起全部 7 個通用表格頁面）、鋼種清單／編輯頁、公差清單頁（批次編輯表格，另有「插入分段點」：輸入一個數值就把包含它的那一段切成兩段，見第 13.1 節）、併爐分組頁、退火規範報表頁（可列印）、使用者管理頁（僅 admin 可見，導覽列也只有 admin 看得到這個連結）

全部端點都用真實 HTTP 呼叫（含透過 Vite dev proxy 的完整路徑：登入→存檔→驗證錯誤→衝突偵測→重新讀取）驗證過，鋼種編輯頁、公差清單頁、併爐分組頁、退火規範報表頁、使用者管理頁另外用 Playwright 跑過真實瀏覽器操作，不只是看程式邏輯；pytest（74 個）／vitest／ruff／mypy／eslint／vue-tsc／build 全部通過。寫公差清單時發現並修掉一個影響 Phase 4／5 兩邊並發鎖的真實 bug（同一人連續存檔兩次會讓版本鎖悄悄失效，見第 13 節），已補上回歸測試鎖住；Phase 5、6、7 都另外跑過一輪對抗性程式碼審查（`code-review` skill，high），Phase 7 那輪抓到一個真正的 race condition（兩個管理員幾乎同時互相停用對方，會讓系統變成沒有任何管理員能登入），修正後額外寫了真正多執行緒的測試證明鎖確實擋得住。後續是 Phase 8：部署到正式主機，文件已就緒（`deploy/nssm-setup.md`／`deploy/demo-setup.md`），實際執行待你自己在那台主機上操作。

## 專案結構

```
backend/     FastAPI（見 backend/app/，ORM 混合策略：app_ 表用 SQLAlchemy ORM，
             既有 Excel 資料表用 LegacyBase，Alembic 永遠不會碰到後者）
frontend/    Vue 3 + Vite + TypeScript + Element Plus + Pinia
db/          業務規則文件、資料庫結構參考
deploy/      Windows 主機佈署用的 Caddyfile、deploy.ps1、一次性安裝步驟
.github/     CI（lint + typecheck + test，兩邊都有）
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

CI（`.github/workflows/ci.yml`）在每次 push / PR 都會自動跑這些（後端的部分含一個 MySQL service container）。

## 佈署

正式環境是另一台跑 MySQL 的 Windows 主機。第一次佈署前的手動安裝步驟見 [`deploy/nssm-setup.md`](deploy/nssm-setup.md)；裝好之後，之後每次更新只要在那台主機上跑：
```powershell
cd C:\apps\web-test
.\deploy\deploy.ps1
```
部署時機刻意不自動化（不接 CI/CD webhook）——這是工廠在用的正式參數系統，何時換版要人為決定。

## 安全性提醒

- 後端連線不用 Excel 現在用的 `root`，另外建一個權限收斂過的 `webapp_svc` 帳號（授權清單見 `db/business-rules.md`）。
- `backend/.env`、正式環境的任何密碼/JWT 密鑰都不進版控。
- `預設值參數主控台.xlsm`（含真實生產資料）**不要**加進這個 repo。
- 登入有節流：同一帳號連續輸錯 5 次鎖 15 分鐘（含正確密碼也拒絕）；登出與管理員「強制登出」會讓已發出的 access token 立刻失效。後端在 `COOKIE_SECURE=true` 時若 `JWT_SECRET` 是範本預設值或不到 32 位元組會拒絕啟動；Caddy 會送安全回應標頭（CSP 先 Report-Only，改強制的步驟在 `deploy/Caddyfile` 註解）。取捨、上線順序（要先跑 migration）與主機更新步驟見 `db/business-rules.md` 第 16 節。
