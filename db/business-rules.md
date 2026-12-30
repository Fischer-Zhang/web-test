# `param_store` 業務規則參考

這份文件整理從既有 Excel/VBA 系統（`預設值參數主控台.xlsm`，**本身不進版控**，含真實生產資料）反推、並對照正式資料庫 `information_schema` 查詢結果確認過的業務規則。寫代碼前先看這份，不確定時以資料庫實際結構（`db/schema_reference.sql`，已核對過一輪，兩處例外見檔頭註解）為準。

完整的方案背景、技術選型與理由，見倉庫外的方案文件（`vue-vite-mysql-fastapi` 方案）；這裡只收斂「寫程式會用到的具體規則」。

網頁不以「和 Excel 一樣」為標準。哪些地方刻意不同、為什麼，列在第 17 節。

程式在 `backend/app/features/param_console/` 和 `frontend/src/features/param-console/`，下面的 `services/…`、`utils/…`、`pages/…` 都是從這兩個資料夾算起。寫成 `app/…`、`frontend/src/…` 的是整個網站共用的程式。

## 1. 資料表總覽

| 資料表 | 對應 Excel 分頁 / grid_code | 管理方式 |
|---|---|---|
| `steel_grades`, `steel_compositions`, `steel_annealing` | 鋼種清單／鋼種編輯 | 專屬表單（非通用引擎） |
| `tolerance_segments`, `tolerance_values` | 公差清單 | 專屬表單，段級並發鎖（見第 3 節） |
| `anneal_preset_custom` | 退火客製（`grid_code=anneal_cus`） | 通用表格引擎 |
| `preset_bar_form` | 直棒型體（`grid_code=bar_form`） | 通用表格引擎 |
| `preset_coil_form` | 盤線型體（`grid_code=coil_form`） | 通用表格引擎 |
| `preset_packing_methods` | 包裝方式（`grid_code=packing`） | 通用表格引擎 |
| `preset_basic_values` | 金相局部表面（`grid_code=mls_defaults`） | 通用表格引擎 |
| `corner_radius` | **R角大小**（`grid_code=corner_radius`，Excel 尚無對應分頁，網頁版新增） | 通用表格引擎 |
| `prop_items` | 性質項目維護（`grid_code=prop_items`） | 通用表格引擎 + 樹狀規則（第 10.2 節） |
| `prop_item_links` | 管理項目 | 唯讀給應用程式用，由資料庫管理者維護（第 17.2 節） |
| `console_modules` / `console_grids` / `console_fields` | （無對應分頁，是驅動其他頁面的設定表） | 唯讀給應用程式用 |
| `change_log` | 修改紀錄 | 兩邊都寫 |
| `v_param_overview`（view） | 總覽 | 唯讀 |

**不在範圍內**：`grid_code='anneal_std'` 的 `console_fields` 設定是孤兒資料（引用的欄位在任何資料表都找不到，對照修改紀錄「退火標準（已停用）」判斷是被取代的舊設計），以及 `test` 資料表（疑似資料檢核用暫存表）——兩者網頁系統都不處理。

## 2. 下拉選單與靜態清單（原「清單」工作表）

全部由 `GET /api/param-console/lookups/{name}` 提供（`services/lookups.py`），括號內是 `name`。

- **即時查詢**（對應 VBA `LoadLists`，各自 `SELECT DISTINCT ... ORDER BY`）：
  - 國籍規格（`standards`）← `steel_grades.standard`
  - 類別（`categories`）← `steel_grades.category`
  - 退火型式（`anneal-types`）← `steel_annealing.anneal_type`
- **預設值查詢頁用的**（Excel 沒有）：
  - 形狀（`shapes`）← `tolerance_segments.shape` ＋ 啟用中的 `corner_radius.shape`
  - 鋼種（`steel-names`）← `steel_grades.name` ＋ 啟用中的 `anneal_preset_custom.steel_grade`
  - 客戶-產品（`customers`）← 啟用中的 `anneal_preset_custom.customer_product`
- **靜態清單**（不查資料庫，維護在應用程式常數裡）：
  - 使用狀態（`statuses`）：`使用中`, `停用`
  - 製程狀態（`process-states`）：`冷抽中間品`, `輕冷抽中間品`, `冷抽最終品`
  - 硬度單位（`hardness-units`）：`HRB`, `HRC`
  - 元素（`elements`，鋼種成分表的元素下拉，依原「清單」工作表 E 欄順序）：
    `C, Si, Mn, P, S, Cr, Mo, Ni, V, B, Pb, Cu, W, Nb, Ti, Al, Co, N`

⚠️ **不要用 `UNION` 合併兩張表的文字，也不要直接在 SQL 裡跨表比對文字**：各表建立的時間不同，排序規則（collation）不一定相同，MySQL 遇到不同的會報 `Illegal mix of collations`，而本機的資料庫各表都一樣，測不出來。形狀和鋼種因此是分開查、在程式裡合併。非得在 SQL 裡比的話，要明確寫 `COLLATE`（例：`db/link_corner_radius.sql`）。

## 3. 樂觀並發控制（兩種模式，缺一不可，因為 Excel 還在並行寫入）

> **更正（Phase 3 實作時重新逐行核對 `GridEngine.DoSave` 原始碼才發現）**：原本這裡寫「通用表格逐列判斷、沒衝突的列照樣存檔」是**錯的**。完整讀過 `DoSave` 188 行後確認：修改的衝突/重複檢查**全部跑完**才判斷，只要有任何一列衝突或重複，就 `SafeRollback`、直接 `Exit Sub`——新增、修改、連修改紀錄都**完全沒有寫入**。這跟公差的 all-or-nothing 其實是同一種模式，差別只在「用什麼當鎖」。

1. **`steel_grades`**：`version` 欄位，`UPDATE ... SET ..., version=version+1 WHERE id=? AND version=?`，0 筆受影響＝衝突（409）。
2. **通用表格（`anneal_cus`、`bar_form`、`coil_form`、`packing`、`mls_defaults`、`corner_radius`、`prop_items`）與公差（`tolerance_segments`+`tolerance_values`）共用同一種「舊值比對 + 整批 all-or-nothing」模式**，只是鎖定的對象不同：
   - **通用表格**：沒有 `version` 欄位。前端保留載入時的「快照」，存檔送出「哪些欄位變了、舊值是什麼」；後端對**每一列修改**組 `UPDATE ... SET 改過的欄位=新值 WHERE 識別鍵（is_key）=? AND 改過的欄位=舊值`（舊值比對一律用 MySQL 的 `<=>`，NULL-safe，否則識別欄或被改欄原本是 NULL 時永遠對不上；文字欄的 NULL 和空字串在畫面上看不出差別，視為相同）。**所有修改都跑完後才檢查**：只要有任何一列是 0 筆受影響（衝突）或 >1 筆受影響（重複，代表 `is_key` 沒能唯一識別那一列），就整個 rollback，這次新增、修改、修改紀錄**全部不寫入**；全部沒問題才繼續處理新增、寫修改紀錄、commit。新增的重複偵測交給資料庫真正的 `UNIQUE`/`PRIMARY KEY` 約束：直接 insert，撞到再說明是哪幾欄、和哪一筆相同（見 3.1）。這比 VBA 在記憶體裡湊一份既有 key 清單可靠。
   - **公差**：`tolerance_segments.version` 被當成**整個尺寸段**的鎖，不論段本身欄位有沒有變，只要段底下任何一格公差值被改，就先 `UPDATE tolerance_segments SET updated_by=?, version=version+1 WHERE id=? AND version=?`；鎖定都成功後，才對 `tolerance_values` 做**沒有舊值比對、直接覆蓋**的 `UPDATE`／`INSERT`／`DELETE`（子表不再做 cell 級別衝突偵測，交給父段的 version 鎖把關）。

`console_fields.is_key` 不等於資料庫的 `PRIMARY KEY`：前者是給修改紀錄裡的可讀識別字串用的（例如 `anneal_cus` 把可為 NULL 的 `size_min_mm` 也算進識別字串，但它不在資料庫的複合主鍵裡）。並發控制一定要用資料庫真正的主鍵/唯一鍵，不能拿 `is_key` 湊數。

### 3.1 存檔被拒絕時的回應（鋼種、公差、通用表格共用）

不論哪一種，這次送出的資料都**完全沒有寫入**。後端丟 `app/services/save_errors.py` 的兩種例外，`app/api/errors.py` 轉成 HTTP 回應，內容放在 `detail` 底下；前端也只有一套處理（`frontend/src/utils/apiError.ts`、`frontend/src/components/SaveProblem.vue`）。

| 狀態碼 | 什麼時候 | 內容 |
|---|---|---|
| 422 | 資料本身不合規則 | `errors`：給人看的文字；`issues`：第幾筆、哪些欄位、什麼問題，頁面據此標出那一格 |
| 409，`reason=stale` | 別人先改過或刪掉了 | `conflicts`：是哪幾筆。要重新載入 |
| 409，`reason=duplicate` | 和資料庫裡既有的資料重複 | `duplicates`：和哪一筆撞到，停用中的也會說明 |
| 409，`reason=busy` | 同一批資料正有人在存（等鎖逾時或 deadlock） | 再按一次儲存就好 |
| 503 | 連不上資料庫 | 說明文字 |

寫入資料庫的語句一律包在 `db_errors.refusals_explained()` 裡，MySQL 的錯誤碼（1062、1205、1213、1048、1406、1264…）和 SQLAlchemy 的 `StaleDataError` 都在這裡轉成上面的回應。新增存檔功能時沿用它，不要在各服務裡自己抓 `IntegrityError`（使用者管理的「帳號已存在」是例外，它不走這套回應）。

## 4. 修改紀錄格式

寫入 `change_log` 的五個欄位，Excel 和網頁版要完全一致：這張表兩邊都在寫，格式一致才能一起篩選。

| 欄位 | 內容 |
|---|---|
| `action_type` | `新增` / `修改` / `啟用` / `停用` / `刪除`。`is_active`/`status` 欄位從 0→1 或 1→0 時，記成「啟用」「停用」而不是「修改」。`刪除` 是網頁才有的，用在公差段和整組標準退火條件 |
| `table_name` | 資料實際所在的資料表（`anneal_preset_custom`、`steel_grades`...），不是 grid_code 或中文頁名 |
| `record_key` | 這筆資料的可讀識別字串，見下表 |
| `changed_by` | 操作者顯示名稱。Excel 寫 Windows 帳號或「真實姓名 (帳號)」；網頁版寫 `app_users.display_name`，兩邊的字串不要求能互相解析，只要人看得懂是誰改的就好 |
| `change_note` | 人類可讀的一行說明：`欄位 原值 舊->新`，例如「保溫溫度(℃) 原值 760->780」 |

成分、標準退火條件、公差值各自記在自己的表名下，一個元素、一個欄位、一個公差各一筆：

| 資料 | `table_name` | `record_key` |
|---|---|---|
| 鋼種基本資料 | `steel_grades` | 鋼種名稱 |
| 化學成分 | `steel_compositions` | `S45C\|C` |
| 標準退火條件 | `steel_annealing` | 鋼種名稱 |
| 公差段的代碼、形狀、範圍 | `tolerance_segments` | 段的代碼 |
| 公差值 | `tolerance_values` | `RO-01\|冷抽最終品` |
| 通用表格 | 該表的表名 | 依 `console_grids.key_format` 組成；性質項目是 `item_code` |

- 空值寫 `(空)`，數字去掉多餘的 0（`16`，不是 `16.0` 或 `16.00`），`record_key` 裡的數字也是。總覽檢視的 `item_key` 用同樣的寫法，三邊一致，「看這一筆的修改紀錄」和「從總覽點進去」才對得上。
- 格式化一律用 `services/formatting.py`，不要自己組字串。
- 刪除公差段、移除標準退火條件時，說明裡寫下完整內容，之後可以照著補回。
- 各表的 `updated_by` 有的只有 32 個字，存檔時依欄位長度截斷；`change_log` 保留完整的顯示名稱。

## 5. `v_param_overview` 實際涵蓋範圍

只有 3 大類、4 個 UNION ALL 分支（見 `db/schema_reference.sql` 結尾的完整定義）：

1. **尺寸公差**：`tolerance_segments` + `tolerance_values`
2. **材質 › 化學成分**：`steel_grades` + `steel_compositions`（group by grade，一列顯示整組成分）
3. **材質 › 退火條件** 與 **材質 › 退火後硬度**：`steel_grades` + `steel_annealing`（兩個分支，後者是熱處理的硬度，只在上下限任一不是 NULL 時出現）
4. **退火預設 › 客製退火條件**：`anneal_preset_custom`

網頁版「總覽」頁在這個檢視之外多一種：**材質 › 成型加工硬度**，每個鋼種一列，並把「退火後硬度」顯示成「熱處理硬度」，和鋼種頁同名（2026-12-29 決定）。這兩件事寫在 `services/overview.py` 的 `_ROWS`，不改檢視，因為改檢視要用每個資料庫的 root 帳號。

**不包含**型體（直棒/盤線）、包裝方式、R角大小、性質項目——這些不會出現在總覽搜尋結果裡，要在各自的頁面看，或用「預設值查詢」依尺寸查（第 17.3 節）。其他類別先不要自行加入，等有人明確決定再加。

網頁的總覽預設只列使用中的資料，勾「包含停用」（`include_inactive=true`）才全部列出。`source_table`、`source_id`、`item_key` 用來點一列就跳到那筆資料（`utils/tablePages.ts` 的 `overviewLink()`）。

## 6. 鋼種標準退火條件的衍生欄位

`steel_annealing.heat_hours` / `cool_hours` / `heat_treat_hardness_center` 是 MySQL 的 `STORED GENERATED` 欄位（資料庫自動算，應用程式的 INSERT/UPDATE 絕對不能寫這三欄，寫了會報錯）。公司規範（原「退火規範」分頁，`二、公司退火規範`）：

- 升溫曲線：全部升溫至 550℃ 恆溫 1 小時，再升溫至保溫溫度
- 氮氣規範：550°C 開始用 25~30 MM³/Hr，填滿整爐後改用 5~7 MM³/Hr，持續到關爐
- 木精規範：保溫溫度 ≥ 620°C 時須使用木精；升溫時溫度至 550°C 開始加入；降溫時溫度低於 620°C 結束加入（單位 cc/分）
- 各爐木精量：A爐 30、B爐 30、C爐 12、D爐 28（cc/分）

這四條也印在「退火規範」頁上（`AnnealReportView.vue` 的 `COMPANY_RULES`），修改時兩邊要一起改。**待確認**：氮氣用量的單位「MM³/Hr」照 Excel 原文，看起來像是「M³/Hr」的筆誤。

`db/schema_reference.sql` 裡 `heat_hours`、`cool_hours` 的運算式是**本機開發用的最佳猜測**（依上面的升溫曲線反推：`heat_hours ≈ (hold_temp-550)/heat_rate`、`cool_hours ≈ (hold_temp-cool_to_temp)/cool_rate`），不是從正式資料庫核對過的真正運算式——`information_schema.COLUMNS` 不會回傳 `GENERATION_EXPRESSION`。要改動任何依賴這兩欄精確數值的邏輯前，先對正式資料庫跑 `SHOW CREATE TABLE steel_annealing` 確認真正公式。

### 6.1 硬度：熱處理和成型加工

每個鋼種有兩組硬度，各有自己的單位：

| | 下限 | 上限 | 單位 | 中心值 |
|---|---|---|---|---|
| 熱處理（退火後的目標） | `heat_treat_hardness_min` | `heat_treat_hardness_max` | `heat_treat_hardness_unit` | `heat_treat_hardness_center`（資料庫自動算） |
| 成型加工 | `forming_hardness_min` | `forming_hardness_max` | `forming_hardness_unit` | 沒有 |

- 單位是 `HRB` 或 `HRC`，**每個鋼種不一定相同**，同一個鋼種的兩組也可能不同。顯示或比較硬度時一定要連單位一起看：20 在 HRB 是很軟，在 HRC 就硬多了。
- 熱處理這組原本叫 `hrb_min`、`hrb_max`、`hrb_center`，固定是 HRB；2026-12-29 的版本改成現在的名稱，並加上單位和成型加工（`db/split_steel_hardness.sql`，更新步驟見第 17.5 節）。
- 退火客製（`anneal_preset_custom`）的 `hardness_min` 等三欄沒有單位欄，仍然固定是 HRB。
- 不必點進鋼種就能比較全部鋼種的地方：鋼種清單（兩欄並列）、退火規範（按鈕切換，第 14 節）、總覽（第 5 節）。前兩頁的寫法是「下限~上限」，由 `utils/hardness.ts` 產生。

## 7. 併爐分組演算法（`HeatTreat.Furnace_Build`，實作見第 14 節）

來源資料：使用中鋼種的標準退火條件（`hold_temp`/`hold_hours`） + 啟用中的客製退火條件（`soak_temp`/`soak_hours`），合併後依下列規則分組：

1. **先依時數分群**：由短到長排序，和該群最短時數的差不超過「時數容許範圍」（使用者可調，Excel 預設 0h）。
2. **同一時數群內再依溫度分組**：和該組最低溫的差不超過「溫度容許範圍」（使用者可調，Excel 預設 20℃）。
3. 分組依「最低溫、最短時數」排序後，每組顯示為一欄：`{溫度範圍}℃ × {時數範圍}h ({筆數}筆)`。
4. 分組數不能超過可顯示的欄數上限，超過要請使用者放寬容許範圍（不是靜默截斷）。

## 8. 鋼種編輯表單的驗證規則（`SteelConsole.Grade_Save` ＋ 網頁補上的檢查）

實作在 `services/steel_grades.py` 的 `validate_payload()`。

- 必填：鋼種名稱、國籍規格、類別。所有文字欄都照資料庫欄位的長度檢查。
- 熱處理、成型加工的硬度下限都不可大於上限；填了硬度就一定要選單位。爐冷至溫度必須低於保溫溫度。
- 標準退火條件的數值範圍如下。VBA 只檢查速率大於 0，其餘交給資料庫；這些範圍是為了抓出打錯小數點或填錯格，不代表合理的配方。

  | 欄位 | 範圍 | 小數 | 必填 |
  |---|---|---|---|
  | 保溫溫度、爐冷至溫度 | 0–2000 | 整數 | 是 |
  | 升溫速率、爐冷速率 | 1–2000 | 整數 | 是 |
  | AC1 溫度 | 0–2000 | 整數 | 否 |
  | 保溫時數 | 0–200 | 1 位 | 否 |
  | 熱處理、成型加工的硬度下限和上限 | HRB 0–130、HRC 0–80 | 1 位 | 否 |

- 化學成分：至少要填一個元素；同一元素不可重複；含量介於 0–100、最多 4 位小數，下限不可大於上限，上下限至少填一個；元素必須在清單裡（第 2 節）。例外：這個鋼種原本就有的元素不受清單限制，原本只有文字、沒有數值的也可以維持原樣，因為匯入的資料可能有這兩種情況。
- 沒改過的元素保留原始文字寫法（例如 `≤0.030`），改過的才用「下限-上限」或「≤上限」「≥下限」格式重新產生。
- 名稱重複（`steel_grades.name` 唯一鍵衝突）要轉成好懂的訊息，不要讓資料庫的 `Duplicate entry` 原文穿透給使用者。撞到的是停用中的鋼種時，訊息會說明可以直接把它改回使用中。

## 9. 公差頁的驗證規則（`SteelConsole.Tol_Save` ＋ 網頁補上的檢查）

實作在 `services/tolerances.py` 的 `_field_issues()`、`_code_issues()`、`_overlap_issues()`。

- 公差值必須是數字、介於 0–10 mm、最多小數 3 位。(-) 和 (+) 要成對填，每一段至少要有一個製程狀態。
- 尺寸下界、上界介於 0–99999.99、最多小數 2 位，下界必須小於上界。
- 代碼、形狀、參數不可空白，長度照資料庫欄位。代碼在整張表裡不可重複，不分大小寫。
- 同組（形狀＋參數）的尺寸範圍不可重疊，見第 13.1 節。
- 並發控制見第 3 節「公差」小節。

## 10. 通用表格引擎（`services/grid_engine/`）

7 個通用表格（`anneal_cus`／`bar_form`／`coil_form`／`corner_radius`／`mls_defaults`／`packing`／`prop_items`，`anneal_std` 排除）共用同一套後端（`config.py` 讀設定、`logic.py` 驗證與識別字串、`service.py` 讀取/存檔、`ranges.py` 尺寸範圍、`tree.py` 樹狀規則）與同一個前端元件（`DynamicGridView.vue`，規則在 `utils/gridRows.ts`、`utils/gridTree.ts`），已對照正式 `console_fields` 資料（`db/console_config_seed.sql`，87 筆真實欄位設定）逐一測試過。寫新的通用表格頁不需要新程式碼，只要在 `console_grids`/`console_fields` 多設定一列，選單會自動出現在「其他預設值」。

幾個容易漏掉的細節：

- **`edit_mode` 是否可編輯，只看這一欄，不要假設跟 `data_type`綁在一起**：7 個表裡 `edit_mode='N'` 絕大部分對應 `data_type='C'`（算出來的唯讀欄），但 `corner_radius` 的 `updated_by`／`updated_at` 是例外——`data_type='T'`、`edit_mode='N'`。前端判斷「這格能不能編輯」一律先看 `edit_mode`（`N`→永遠不能、`NEW`→只有新增列能、`Y`→都能），不要用 `data_type==='C'` 當判斷依據。唯一的例外是尺寸範圍的兩欄，後端會把 `NEW` 放寬成 `Y`（第 10.3 節）。
- **`console_fields.is_key` 用來組 `RecordKey`（修改紀錄用的可讀識別字串），存檔時用來定位要 `UPDATE` 哪一列的 `WHERE` 條件也是用它**——但它不一定等於資料庫真正的 `PRIMARY KEY`/`UNIQUE` 約束（見第 3 節說明）。新增時的重複偵測交給資料庫的真實約束（第 3.1 節），`is_key` 只用來組識別字串，兩者職責分開。
- **新增列的「全部空白就跳過」規則**：`is_new=true` 的列，若所有 `edit_mode IN ('Y','NEW')` 且非 `A` 型別的欄位都是空的，直接略過、不當成錯誤——對應 VBA 判斷「這列是不是真的有新資料」的邏輯，避免使用者按了「新增一列」又沒填就儲存時被要求填必填欄位。
- **欄位限制同時看設定和資料表本身**：長度、小數位數、可存範圍、可否為空讀自 `information_schema.COLUMNS`（`config.py` 的 `_load_columns()`），和 `console_fields` 的上下限取較嚴的一邊。兩邊不一定一致：`anneal_cus` 的「型號／類別」和「HRB 下限」設定成非必填，資料表卻是 `NOT NULL`。文字欄遇到這種情況，空白存成空字串；數字欄則要求填寫。
- **頁面上方的使用說明寫在 `DynamicGridView.vue`**（每張表自己的那一句在 `HINTS`），不讀 `console_grids.subtitle`：那是寫給 Excel 主控台的，顏色和按鈕名稱都和網頁不同。
- **修改既有資料時，只檢查改到的欄位和它們所屬的 `order_group`**：Excel 也在寫這些表，原本就不合規則的資料要能一步一步改好。前端對既有列只送可編輯的欄位，所以「至少要填一個」要把載入時的快照併進來才判斷得準；第一版漏了這點，退火客製修改任何既有資料都會被擋下。
- **`console_grids` 的實際資料列還是沒拿到**（只確認過 `console_fields` 的 87 筆真實資料），`db/console_config_seed.sql` 裡 `table_name` 是從欄位名稱比對反推、`order_by`／`key_format` 是從 `is_key` 與僅有的一筆 `change_log` 樣本（`anneal_cus`，格式是 `客戶-產品|型號|材質|16|1`，下限空白時尺寸只寫一個數字）反推，不是正式資料——上線前務必對照正式 `console_grids` 表核對一次。

### 10.1 尺寸範圍不可重疊（`ranges.py`）

同一組裡，兩筆**啟用中**的資料不可以涵蓋同一個尺寸，否則那個尺寸有兩個預設值，用到哪一個全看運氣。資料表的唯一鍵只擋完全相同的範圍，(3, 6] 和 (5, 8] 可以並存，所以存檔時另外檢查。

| 資料表 | 範圍欄位 | 同一組的條件 |
|---|---|---|
| `anneal_preset_custom` | `size_min_mm`、`size_max_mm` | 客戶-產品、型號／類別、材質、退次都相同 |
| `preset_bar_form`、`preset_coil_form` | `dia_min_mm`、`dia_max_mm` | 整張表 |
| `corner_radius` | `size_gt`、`size_le` | 形狀相同 |

- 範圍一律是「下限 < 尺寸 ≤ 上限」，(3, 6] 和 (6, 10] 相鄰、不算重疊。退火客製的下限空白代表「只有上限這一個尺寸」，這是資料表欄位註解定義的。
- 只檢查這次新增、改了範圍、或改了啟用狀態的列。資料裡本來就有的重疊不會擋住不相干的修改。
- 做法和公差相同：寫入之後、commit 之前用 `SELECT … FOR UPDATE` 檢查，理由見第 13.1 節。
- **空隙只提示、不擋**：存檔成功後在 `warnings` 回傳（例如「尺寸 6–8 沒有啟用中的設定」）。盤線型體本來就有空隙。
- 哪些欄位構成範圍寫在 `RANGE_RULES`。`console_fields` 的 `order_group` 分不出「尺寸範圍」和「內徑下限／上限」，後者可以互相重疊。沒列在 `RANGE_RULES` 的表不檢查。

### 10.2 性質項目的樹狀規則（`tree.py`）

`prop_items` 用 `parent_code` 指向上層，資料庫沒有設外鍵，Excel 也只幫忙帶入，都擋不住指向不存在項目的資料。網頁存檔時檢查：

- **新增**：上層必須存在（大小寫要相同），層級＝上層＋1，沒有上層的必須是第 1 層；屬性、類型和上層相同。這幾欄新增後就不能再改，所以只在這時候檢查。
- **啟用**：上層必須也是啟用中。**停用**：底下不可以還有啟用中的項目。前端會問要不要一起停用（或一起啟用上層），後端把關。
- 「新增子項目」「新增同層」會自動帶入代碼、層級、上層、排序（`utils/gridTree.ts` 的 `newTreeRow()`）。最多幾層讀自 `console_fields` 的 `level_no` 上限。

### 10.3 修改既有資料的尺寸範圍、插入分段點

- 有尺寸範圍的四張表（`RANGE_RULES`），既有資料的上下限也可以改。`console_fields` 裡這兩欄是 `NEW`，**設定不動**，因為 Excel 也讀它，而 Excel 不檢查重疊；由後端的 `with_editable_ranges()` 放寬，回傳給頁面的 `edit_mode` 就是 `Y`。代碼、形狀、客戶等其他識別欄位仍然不能改。
- **直棒、盤線、退火客製的識別字串含有尺寸**，改了範圍就等於換了識別字串。修改紀錄記在**新的**識別字串下（和公差段改代碼的做法相同），說明裡有原值；改範圍之前的舊紀錄仍在舊的識別字串下。
- **界線整排移動**（A 移到 B 原本的範圍、B 再往後移）：唯一鍵會在寫到一半時擋下 A。`_write_updates()` 先跳過被擋的，等其他列寫完再試；再試仍被擋才是真的重複。兩筆直接互換範圍不支援，會回報重複。
- **插入分段點**（`utils/gridRange.ts`）：按列上的按鈕，輸入一個數值，原本那筆留下半段，新的一筆拿上半段並沿用其他內容，按「儲存」才寫入。單一尺寸的退火客製沒有這個按鈕。移除還沒存的新段，會把範圍還給原本那筆。

## 11. `webapp_svc` 建議授權清單（取代 Excel 現在用的 root）

部署主機跟 MySQL 是同一台機器，後端用 `127.0.0.1` 連線（見 `backend/.env.example`），所以帳號的允許來源直接收斂成 `127.0.0.1`，不用 `%`（任何主機）：

```sql
CREATE USER 'webapp_svc'@'127.0.0.1' IDENTIFIED BY '<設一組新密碼，填進 backend/.env 的 DB_PASSWORD>';

GRANT SELECT, INSERT, UPDATE, DELETE ON param_store.steel_grades           TO 'webapp_svc'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE ON param_store.steel_compositions     TO 'webapp_svc'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE ON param_store.steel_annealing        TO 'webapp_svc'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE ON param_store.tolerance_segments     TO 'webapp_svc'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE ON param_store.tolerance_values       TO 'webapp_svc'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE ON param_store.anneal_preset_custom   TO 'webapp_svc'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE ON param_store.preset_bar_form        TO 'webapp_svc'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE ON param_store.preset_coil_form       TO 'webapp_svc'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE ON param_store.preset_packing_methods TO 'webapp_svc'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE ON param_store.preset_basic_values    TO 'webapp_svc'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE ON param_store.corner_radius          TO 'webapp_svc'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE ON param_store.prop_items             TO 'webapp_svc'@'127.0.0.1';
GRANT SELECT                         ON param_store.prop_item_links       TO 'webapp_svc'@'127.0.0.1';
GRANT SELECT, INSERT                 ON param_store.change_log            TO 'webapp_svc'@'127.0.0.1';
GRANT SELECT                         ON param_store.console_modules       TO 'webapp_svc'@'127.0.0.1';
GRANT SELECT                         ON param_store.console_grids         TO 'webapp_svc'@'127.0.0.1';
GRANT SELECT                         ON param_store.console_fields        TO 'webapp_svc'@'127.0.0.1';
GRANT SELECT                         ON param_store.v_param_overview      TO 'webapp_svc'@'127.0.0.1';
-- 不授權 test 表、不給任何 DDL 權限（CREATE/ALTER/DROP 都不給）
-- prop_item_links 刻意只有 SELECT：管理項目對應到哪張表是資料庫管理者的設定，
-- 要改（例如 db/link_corner_radius.sql）用 root 執行。

FLUSH PRIVILEGES;
```

**⚠️ `app_users`／`app_refresh_tokens` 這兩張表的授權，必須等 migration 建出表之後才能補，不能跟上面這批一起下**：MySQL 的 `GRANT ... ON db.table` 要求那張表已經存在，而這兩張表是 `alembic upgrade head`（`deploy/nssm-setup.md` 第 5 步）才會建出來的。所以正確順序是：

1. 先執行上面這批 `CREATE USER`／`GRANT`（這時 `app_users`/`app_refresh_tokens` 還不存在，先不管它們）。
2. 跑 migration 建出 `app_users`/`app_refresh_tokens` ——**這一步不能用 `webapp_svc`**，因為它完全沒有 DDL 權限（這是刻意的：一個會被網頁後端直接連線的帳號，權限範圍應該盡量窄，被盜用時頂多讀寫資料、不能改結構）。要用 `root`（或另一個有 DDL 權限的帳號）執行這一次，之後就不再需要。
3. 兩張表建出來之後，立刻補上這三個 GRANT。前兩個是 `webapp_svc` 日常執行時要用的（登入寫入 `app_refresh_tokens`、使用者管理頁讀寫 `app_users`）；第三個是 `deploy/deploy.ps1` 的 alembic 步驟要用的——那一步也是用 `webapp_svc` 跑，就算沒有任何 migration 要執行，也得先讀得到版本表 `alembic_version`，缺了它會卡在 `SELECT command denied ... alembic_version`（第一次在正式主機跑 `deploy.ps1` 就踩到過；dev 容器的帳號權限是全開的，所以本機怎麼測都測不出來）：
   ```sql
   GRANT SELECT, INSERT, UPDATE, DELETE ON param_store.app_users           TO 'webapp_svc'@'127.0.0.1';
   GRANT SELECT, INSERT, UPDATE, DELETE ON param_store.app_refresh_tokens  TO 'webapp_svc'@'127.0.0.1';
   GRANT SELECT                         ON param_store.alembic_version     TO 'webapp_svc'@'127.0.0.1';
   FLUSH PRIVILEGES;
   ```
   （demo 的 `webapp_demo` 不需要最後這行：`deploy.ps1` 不會對 demo 庫跑 alembic。）
4. 之後 `backend/.env` 的 `DB_USER`/`DB_PASSWORD` 全程都用 `webapp_svc`，不會再用到 `root`。

完整順序對照 `deploy/nssm-setup.md`。

## 12. 鋼種清單／編輯（`services/steel_grades.py`）

專屬表單（非通用表格引擎），涵蓋 `steel_grades` + 巢狀的 `steel_compositions`／`steel_annealing`，第 8 節的跨欄驗證規則已實作在 `validate_payload()`。

- **並發鎖用 SQLAlchemy 原生的 `version_id_col`**，不是像通用表格那樣手刻 `UPDATE...WHERE version=?` 的 SQL 字串——`SteelGrade.__mapper_args__ = {"version_id_col": version}`，ORM 自己會在每次 UPDATE 加上版本比對、版本不符時丟 `StaleDataError`，由 `refusals_explained()` 轉成跟其他模式一致的 409（第 3.1 節）。這個鎖刻意設計成**涵蓋整個巢狀聚合**（化學成分、退火條件的異動也算），不只是 `steel_grades` 自己的欄位——只要聚合裡任何一處真的變了，就會去動 `grade.updated_by`，逼 SQLAlchemy 把這次存檔當成「這個物件髒了」，連帶觸發版本遞增；如果全部都沒變，直接把存檔當成 no-op（不寫 log、不動版本），呼應通用表格「沒有變更的列不用送」的精神。**這裡有一個已踩過的陷阱，見第 13 節**：單純 `grade.updated_by = acting_user` 不夠可靠，同一個人連續存檔兩次時會被 SQLAlchemy 的 history 追蹤判斷成「沒有真的變」而整列跳過，連帶版本也不會跳——程式碼裡已經加上 `attributes.flag_modified(grade, "updated_by")` 修正。
- **`heat_hours`/`cool_hours`/`heat_treat_hardness_center` 用 SQLAlchemy 的 `Computed()` 映射**，不是普通欄位——這樣 ORM 組 INSERT/UPDATE 時會自動排除這三欄（已實測確認編譯出的 SQL 完全不含它們），不用像通用表格那樣手動維護排除清單。`Computed()` 建構子裡的運算式字串只有 cosmetic 作用（這個表不受 Alembic/`create_all` 管理，從來不會真的拿去產生 DDL），但仍然填了跟 `db/schema_reference.sql` 一致的公式，供人閱讀對照。
- **化學成分的「沒改過的元素保留原始文字寫法」規則，職責在前端**：後端收到的 `raw_text` 是什麼就存什麼，不會自己重新算。前端 `utils/steelForm.ts` 的 `compositionText()` 拿載入時的值來比：元素和上下限都沒變，就把原本的 `raw_text` 原封不動送回去（改了又改回原值也算沒變）；變了才用 `下限-上限`／`≤上限`／`≥下限` 三種格式重新產生。
- **會刪除資料的存檔要先確認**：移除元素、取消整組標準退火條件，儲存前會列出來再問一次；修改紀錄寫下被移除的內容。
- **清單搜尋**：名稱、簡稱、代碼、國籍規格、類別、子類別；關鍵字以空白分開，每個詞都要出現。
- **`GET /api/param-console/lookups/{name}`**（`services/lookups.py`）是這個 phase 附帶補上的——第 2 節原本就說「國籍規格／類別／退火型式」三個下拉是即時 `DISTINCT` 查詢，鋼種編輯表單是第一個真的要用到它們的地方，所以一併做掉，不算是範圍外的擴充。

## 13. 公差清單（`services/tolerances.py`）

專屬表單＋批次存檔，涵蓋 `tolerance_segments` + 巢狀的 `tolerance_values`，第 3 節「公差」小節 + 第 9 節的規則都已實作。

- **跟鋼種編輯最大的不同：這是「一次存多段」的批次存檔，不是單一聚合**。前端一個大表格，列＝公差段，每段有自己的 `version`；存檔送出的是整批段落的陣列（`PUT /api/param-console/tolerances`，body 是 `{segments: [...], deleted: [...]}`，刪除見第 13.2 節），後端 `save_tolerances()` 要先把**每一段**的 `version` 都跟資料庫現況比對過、全部沒問題才真的動手寫——任何一段版本不符，整批都不寫（含其他沒衝突的段），這點跟鋼種編輯（永遠只處理一筆）、通用表格（逐欄位比對但沒有「段」這個中介層）都不一樣。
- **衝突偵測用「存檔前先比對」而不是單靠 `StaleDataError`**：雖然 SQLAlchemy 的 `version_id_col` 在真的衝突時也會丟 `StaleDataError`（當作防止「比對完到真正寫入之間」這個極窄時間窗的最後一道防線），但那個例外一次只會指出**某一個**先踩到的衝突，沒辦法列出整批裡所有衝突的段。所以 `save_tolerances()` 先把每段的 `item.version` 跟剛讀到的 `segment.version` 做明確比對，蒐集**全部**衝突段的代碼之後才決定要不要整批 rollback，這樣 409 回應才能一次列出所有有問題的段，不是只列第一個。
- **⚠️ 踩過的真實 bug，寫這個 phase 時才發現、連帶也存在於 Phase 4 的鋼種編輯裡**：原本的作法是「只要這段聚合裡有任何變更，就把 `segment.updated_by` 設成 `acting_user`，藉此讓 SQLAlchemy 認為這個物件髒了，連帶觸發 `version_id_col` 的版本遞增」。**這個假設是錯的**：如果 `acting_user` 剛好跟資料庫裡現有的 `updated_by` 值一樣（例如同一個人連續兩次存檔），`segment.updated_by = acting_user` 對 SQLAlchemy 的屬性變更追蹤（history tracking）來說是「設成一樣的值」，會被判斷成沒有真的改變，於是**整個 `tolerance_segments` 這一列完全不會被包進這次的 UPDATE**——即使子表 `tolerance_values` 真的改了、也真的寫進資料庫了，父段的 `version` 卻完全沒有跳號，衝突偵測形同虛設。
  - **怎麼發現的**：寫完第一版後用 TestClient 實際發兩次 HTTP 請求（建立→修改），而不是只呼叫 service function，才重現出來；打開 SQLAlchemy 的 engine log 直接看到 flush 階段只送出了 `UPDATE tolerance_values ...`，完全沒有 `UPDATE tolerance_segments ...`，才抓到真正原因。只在同一個 Python 腳本裡手動呼叫 function（`acting_user` 刻意跟建立時不同）測試完全測不出這個問題——這也是為什麼這類 bug 要用真正的多次 HTTP 請求、且刻意用同一個使用者身分來驗證，不能只信任「看起來正確」的單元測試。
  - **怎麼修的**：在設定完 `segment.updated_by = acting_user` 之後，額外呼叫 `sqlalchemy.orm.attributes.flag_modified(segment, "updated_by")`，強制 SQLAlchemy 把這個屬性當成「真的被動過」，不管新舊值是否相同，這樣這一列一定會被排進 UPDATE、`version_id_col` 的遞增也一定會觸發。`services/steel_grades.py` 的 `update_steel_grade()` 有一模一樣的手法（同一招 `grade.updated_by = acting_user`），所以也補上了同一行修正，並新增一個專門測「只改化學成分、使用者身分跟建立時相同」的回歸測試（`test_composition_only_change_still_bumps_version`）鎖住這個情境。
- **第 9 節的規則**實作在 `_field_issues()`；`process_state` 限制在固定的 3 個值（`冷抽中間品`／`輕冷抽中間品`／`冷抽最終品`，走 `GET /api/param-console/lookups/process-states`，不是 DISTINCT 查詢也不是使用者可自訂——這 3 個值是業務邏輯本身固定的，跟第 2 節的下拉清單性質不同）。
- **對抗性審查後補的三處防呆**：(1) `code`/`shape`/`shape_param`（VARCHAR(16)）跟 `size_gt`/`size_le`（DECIMAL(7,2)）原本沒有長度/精度檢查，超過範圍的值會在 `db.flush()` 時丟一個沒被接住的 `DataError`（500）而不是乾淨的 422，現在由 `_field_issues()` 檢查。(2) 同一批次裡如果出現兩筆相同 `id`，原本兩筆都會各自通過版本比對，第二筆悄悄蓋掉第一筆的結果（不是報錯，是靜默合併成一筆），`save_tolerances()` 用 `seen_ids` 擋掉。(3) 只填一格公差的 `(-)` 或 `(+)` 其中一邊，前端原本會整組悄悄丟掉不送出，使用者會以為存了但其實沒存；現在照樣送出，由後端指出缺的是哪一格，頁面標紅。

### 13.1 插入分段點、同組尺寸段不可重疊（Phase 5 之後補上）

**插入分段點**（`pages/ToleranceView.vue` 的對話框 + `utils/toleranceSplit.ts` 的純函式 `planSplit()`）：使用者只給「形狀、參數、一個數值」，系統找出**嚴格包含**這個數值的那一段（`size_gt < 數值 < size_le`），在該數值把它切成兩段，其他段完全不動。

- **區間語意是 (size_gt, size_le]，數值本身屬於下半段**：(0,3] 在 1.5 切開 → (0,1.5] 與 (1.5,3]。
- **被切的既有段保留下半**（同 id、同 `code`、同版本鎖，只有 `size_le` 變小），**新段拿上半**，`tolerance_values` 整組複製自被切的段。所以切完當下，任何尺寸查到的公差都跟切之前一樣，之後再逐段修改。既有段只動 `size_le`、不動 `size_gt`，因此 `uk_segment (shape, shape_param, size_gt)` 不會有暫時衝突。
- **新段 `code` 自動建議「同前綴＋下一個號碼」**（RO-01、RO-02 → RO-03），對話框裡可以改；**不重新編號**：`v_param_overview.item_key` 是 `code|製程狀態`、修改紀錄的 `record_key` 也是 code，改名等於改掉歷史識別，而且每個被改名的段都要升版本，切一刀就鎖住後面整串。代價是依尺寸排序時代碼不照順序（RO-01、RO-03、RO-02）；總覽頁是依 `id` 排序，新段會排在該類最後面。
- **拒絕的情況**（改走手動「新增一段」）：剛好等於既有界線、落在該組範圍之外或縫隙裡、有兩段以上同時包含它（資料本來就重疊）、該形狀＋參數還沒有任何段、小數超過 2 位。
- **只改前端表格、沒有新增 API**：切完的兩列（被切段改過的尺寸標橘、新段整列綠底）和一般編輯一樣，按「儲存變更」才經 `PUT /api/param-console/tolerances` 整批送出，所以可以預覽、可以「放棄修改」，被切那段的 `version` 鎖照常把關（別人先改了它 → 409，整批不存）。在新段上按「移除」會把範圍還給下方緊鄰的那一段，不會留下沒人涵蓋的洞。

**同組尺寸段不可重疊**（`services/tolerances.py` 的 `_overlap_issues()`）：資料表唯一鍵 `uk_segment` 只擋下界相同，(0,3] 和 (1,4] 以前存得進去。現在存檔時，**新增的段**或**改了 形狀／參數／尺寸範圍 的段**如果與同組另一段重疊，就整批不存、回 422，訊息指名兩邊的代碼。檢查做兩次：寫入前先用預期的結果檢查，這樣才說得出是哪兩段（等到撞上唯一鍵，MySQL 只會說是哪個鍵）；寫入後、commit 前再用資料庫裡的實際資料檢查一次，擋住同時存檔的人。

- **只檢查「新增」與「改了範圍」的段**；只改公差值或代碼的不檢查，所以資料裡本來就有的重疊（例如 Excel 那邊寫進來的）不會擋住不相干的編輯。**不檢查縫隙**（有縫隙不一定是錯）。
- **並發**：寫入後的那次檢查（`_written_spans()`）用 `SELECT … FOR UPDATE`（鎖定讀取＝current read），會等對方還沒 commit 的列，而不是從自己的舊快照旁邊繞過去。兩個存檔同時各加一段、兩段只和彼此重疊時，只有一個能 commit：後檢查的那個看到先 commit 的列而回 422，或兩邊互等、被 InnoDB 選一個當 deadlock 犧牲者，後者由 `refusals_explained()` 轉成一般的 409。測試用兩條真實執行緒跑（`test_concurrent_saves_cannot_both_add_overlapping_ranges_to_one_group`）；把檢查改成普通 SELECT 之後這個測試連跑 4 次都失敗，確認它真的抓得到。
- ⚠️ **曾經多做、後來拿掉的一步**：原本在檢查前先對整個 (形狀, 參數) 組 `FOR UPDATE`，想讓第二個存檔乾淨地排隊。實測反而更常 deadlock：InnoDB 的鎖佇列裡「排隊中」的鎖請求，也會擋住持有者之後往同一個 gap 插入，兩邊就互等。而且只靠寫入後的鎖定讀取就已經能保證不會兩個都 commit，所以整段拿掉。

**順手修掉的兩個畫面問題**（起因是「公差新增一段沒反應」）：(1) `ElMessage`／`ElMessageBox` 在各頁都是手動 import，自動匯入外掛在這種情況不會補樣式，build 裡完全沒有 `.el-message`／`.el-message-box` 的 CSS，提示訊息變成 `position: static` 掉在頁面最底下看不到；現在在 `main.ts` 補上這兩個樣式匯入。(2) 「新增一段」的新列加在表格最底下，表格本身有 `max-height` 會自己捲動，清單超過 17 段新列就落在可視範圍外；現在新增後會捲到新列，並把游標放進代碼欄。

### 13.2 合併與刪除公差段

- **合併**：只能合併同組裡尺寸剛好接在一起的兩段（前一段的上界＝後一段的下界）。中間有空隙的不給合併，否則空隙裡的尺寸會默默得到一組沒人決定過的公差。對話框並排列出兩段的公差，由使用者選要保留哪一段；保留的那段接手整個範圍，另一段標記刪除（`toleranceSplit.ts` 的 `planMerge()`、`toleranceRows.ts` 的 `applyMerge()`）。
- **刪除**：先說明哪段尺寸會沒有公差；有相鄰的段時，提醒可以改用合併。
- **兩者都只是標記**：畫面上畫刪除線、可以還原，按「儲存變更」並再確認一次才真的刪。還原合併時，接手的那段會把範圍退回去；如果它的範圍在合併之後又改過，就不動它，只提醒使用者自行確認（`restoreRow()`）。
- **API**：`deleted: [{id, version}]` 和其他修改同一批送出，版本不符就整批不存（409）。後端**先刪除並單獨 flush**，再更新、新增，最後檢查重疊。全部放在同一次 flush 的話，SQLAlchemy 會把 DELETE 排在最後，接手範圍或代碼的那段會撞到唯一鍵 `uk_segment`／`uk_code`。
- **一次搬動好幾段**（例如 RO-03 改成 RO-04、RO-04 改成 RO-05，或界線整排往上移）：MySQL 逐列檢查唯一鍵，做到一半就會撞到。`_park_unique_keys()` 先把要搬的段挪到沒人用的暫時值，再寫入真正的值；都在同一個交易裡，別人看不到。
- **修改紀錄**寫下被刪那段的形狀、參數、尺寸範圍和三個製程的公差，之後可以照著補回。
- **對 Excel 的影響**：Excel 的公差頁只能改公差值，不能新增或刪除段。網頁刪掉的段如果還開在別人的 Excel 裡，對方存檔時版本比對不到，會顯示「已被其他人修改」並整批取消，不會寫壞資料；重新載入後就看不到那一段。

## 14. 併爐分組、退火規範報表（`services/furnace.py`／`anneal_report.py`）

兩個都是**唯讀**的計算/報表功能，沒有存檔路徑，所以沒有並發控制要處理，是目前為止最單純的一個 phase。

- **併爐分組演算法**（第 7 節）照原樣移植：先依時數分群（和該群「最短時數」的差，不是和前一筆的差），群內再依溫度分群（和該組「最低溫」的差），最後依「最低溫、最短時數」排序成最終的分組清單。用 dev_seed 的 3 筆資料（TEST-1008 720℃/6h、TEST-1010 727℃/8h、客製 700℃/8h）手算過一次預期結果，再跑程式比對，完全一致才算過關。
- **分組數上限**：第 7 節原文只說「分組數不能超過可顯示的欄數上限，超過要請使用者放寬容許範圍」，沒有具體數字（VBA 原始碼沒有重新核對），所以這裡**沒有硬編碼任何猜測的上限值**——`max_groups` 做成 API 的選填參數，使用者（或前端）自己決定要不要設上限；真的設了又超過，後端一樣是整段報錯，不會靜默截斷分組結果。
- `anneal_preset_custom` 這兩個服務都是用 `text()` 原生 SQL 讀，不是 ORM model——因為它是通用表格引擎本來就在管的表（`grid_code=anneal_cus`），混合式 ORM 策略下這種表維持用 Core 讀，不另外建一份平行的 ORM 映射。
- **對抗性審查補的防呆**：`hour_tolerance`/`temp_tolerance`/`max_groups` 原本沒有下限檢查，直接打 API（繞過前端 `el-input-number` 的 `:min="0"`）送負的容許範圍會得到一個「每筆都自成一組」的詭異結果而不是清楚的錯誤——補上 FastAPI `Query(..., ge=0)`／`ge=1`。
- **退火規範**列出使用中鋼種的標準條件（含碳含量、退火型式）、啟用中的客製條件，以及第 6 節的四條公司規範。標準條件的硬度只有「範圍、單位」兩欄，用表格右上角的按鈕切換熱處理或成型加工；熱處理的範圍後面用括號加上中心值。按鈕、表頭、資料列用同一個顏色，往下捲到看不見表頭時也分得出是哪一種；欄寬固定，切換時其他欄位不會移動。列印出來的是當時選的那一種。紙張是 A4 橫向，每頁都要重複表頭，所以用一般的 `<table>`：Element Plus 的表格把表頭和內容分成兩個表格，列印時表頭不會重複，超出寬度的欄位也會被切掉。
  - **客製條件一個產品一列**，各退次的溫度、時數並排（`utils/customAnneal.ts`），沒有的退次寫「—」。資料庫和退火客製頁仍然是一個退次一列。同一個產品各退次的硬度如果不同，會分成幾列，不會漏掉。
  - **連結**：鋼種名稱到那個鋼種的標準退火條件，客製的溫度、時數、硬度到退火客製的那一列；能不能修改由那兩頁決定，報表本身還是唯讀。退火客製在 `console_grids` 停用時沒有連結。看完按瀏覽器的「上一頁」，會回到原來的位置（`composables/useReturnToPlace.ts`）和原來選的硬度（記在網址的 `?hardness=forming`）。

## 15. 使用者管理頁（`backend/app/services/admin_users.py`）

`app_users` CRUD，admin 專屬。跟其他表一樣**沒有硬刪除**，停用（`is_active=false`）是退場的唯一方式，順便呼應 `AppRefreshToken` docstring 原本就預告的「停用要連帶強制登出」設計。

- **兩道防鎖死的防呆**：(1) 不能修改自己的角色或啟用狀態（`is_self` 檢查，無條件擋，不管目前有幾個管理員）；(2) 不能把目前唯一啟用中的管理員停用或降級。這兩道規則疊起來才真正堵住「操作到最後變成沒有任何管理員能登入」的情境——(1) 單獨看已經擋掉「唯一的管理員自己把自己停用」這個最直接的情境，但擋不住「兩個不同的管理員幾乎同時互相停用對方」這種情境，要靠 (2) 才擋得住，而 (2) 原本的實作方式又有一個靠對抗性審查才抓到的真實 race condition（見下）。
- **⚠️ 對抗性審查抓到的 race condition**：第一版的「唯一管理員」檢查是 `SELECT COUNT(*) ... WHERE role='admin' AND is_active=1 AND id != :target FOR UPDATE`，用 `FOR UPDATE` 鎖住查到的列、以為這樣就能擋住並發。但這個寫法有個破洞：兩個並發請求分別停用「目前僅有的兩個管理員 A、B」裡不同的那一個時，請求一（停用 B）的 SQL 排除 B、只鎖到 A；請求二（停用 A）的 SQL 排除 A、只鎖到 B——**兩者鎖的是不同列，完全不會互相卡住**，於是兩個請求都讀到「還有 1 個其他啟用中管理員」、都通過檢查、都送出去，最後 A、B 兩個都被停用，整個系統沒有任何管理員能登入。
  - **怎麼修的**：改成`_locked_active_admin_ids()`——鎖的是**完全不排除任何人的**啟用中管理員全集（`SELECT id FROM app_users WHERE role='admin' AND is_active=1 FOR UPDATE`），排除目標這件事改成拿到 id 集合後在 Python 裡做集合差集。這樣兩個並發請求鎖的是**同一組列**，一定會卡住：先執行的那個鎖住全部、檢查、UPDATE、commit 釋放鎖；卡住的那個等到鎖釋放後才真正執行查詢，而 `FOR UPDATE` 本來就是讀「當下最新已提交」的資料（不是交易一開始的快照），所以這時候會正確看到對方已經被停用、自己這筆也跟著被擋下來。
  - **怎麼驗證的**：`tests/test_admin_users.py` 裡用兩個真正的 thread、各自開一個 session 直接測鎖本身——第一個 thread 先拿到鎖，第二個 thread 嘗試拿鎖時用 `time.sleep` 搭配 `thread.is_alive()` 斷言它真的卡住了，等第一個 thread 釋放鎖之後才解除卡住，確認耗時確實久於卡住的那段時間。另外用一支腳本做端對端驗證：兩個真正並發的 thread 各自呼叫 `update_user()` 互相停用對方，修正前重現出「兩個管理員都被停用、剩 0 個」的 bug，修正後穩定得到「剛好剩 1 個啟用中管理員」。
- **對抗性審查另外抓到的兩個問題**：(1) 帳號、顯示名稱原本只檢查 `min_length=1`，純空白字元（`"   "`）會通過——補上 `.strip()` 後的空字串檢查；(2) 強制登出自己的 session 原本沒有擋，雖然不是真正的鎖死（重新登入就好），但跟其他自我保護的規則不一致——補上跟修改自己角色/狀態一樣的擋法。
- **管理員替別人重設密碼**時，同時解除登入鎖定，並把那個帳號在所有裝置上登出。被鎖住的人因此可以馬上登入，正在盜用帳號的人也會立刻失去連線。
- **最後登入時間**用資料庫的時鐘寫入，和其他時間欄位一致。以前寫的是 UTC，畫面上會早 8 小時；舊的值不會自動更正，要等那個人下次登入。

## 16. 登入節流與 access token 即時失效（對 demo 站台做對抗性審查後補上，`backend/app/api/routes/auth.py`、`app/api/deps.py`）

審查 demo 站台時實測到兩個問題，這一節記錄修法與取捨。新增三個 `app_users` 欄位（migration `e0eb00345dda`）：`failed_login_attempts`、`locked_until`、`session_version`。

### 16.1 登入節流

- **規則**：同一帳號連續輸錯密碼 `MAX_FAILED_LOGIN_ATTEMPTS`（5）次，鎖定 `LOGIN_LOCKOUT_MINUTES`（15）分鐘（常數在 `app/core/constants.py`，計數在 `app/services/login_guard.py`，登入和改密碼共用）。鎖定期間連正確密碼也拒絕。登入成功歸零；鎖定時間自然過期後，下一次嘗試從 0 重新計（不會帶著舊的次數立刻再鎖）。
- **訊息一律是「帳號或密碼錯誤」**：帳號不存在、密碼錯、被鎖定三種情況回應文字完全相同，維持原本「不能靠錯誤訊息列舉帳號」的設計。代價是被鎖的真人看不出原因（輸入正確密碼仍被拒），要等 15 分鐘或請人處理。**回應時間差**：原本不存在的帳號跳過慢速的 Argon2 驗證，本機實測約 7 ms，存在但密碼錯約 51 ms，單靠時間就能列舉帳號（修改前就存在）。已在 16.4 修掉大部分，剩下約 6 ms 的資料庫動作差距。
- **只計「存在且啟用中」的帳號**：不存在的帳號沒有資料列可記；停用帳號反正登不進去，不計。
- **⚠️ 平行請求會繞過鎖定（寫測試時預測、實測證實）**：一次送出 N 個平行請求，沒有鎖的話每個都先讀到計數 0、都通過「未鎖定」檢查、都去猜一次密碼，最後各自 `+1` 互相覆蓋——用一次計數換 N 次猜測。修法是讀到使用者後立刻 `refresh(with_for_update=True)` 對該列加鎖，讓同一帳號的嘗試排隊，每一個都看得到前一個的結果（做法同 §15 的 `_locked_active_admin_ids`）。只對存在的帳號加鎖：對不存在的帳號做 `FOR UPDATE` 會變成鎖 index 的 gap。驗證：`test_parallel_guesses_cannot_outrun_the_lockout` 用 15 條真實執行緒同時猜，拿掉那行加鎖之後穩定失敗（計數只到 2、帳號沒鎖），有加鎖時剛好計到 5 並鎖定。
- **已知取捨：鎖定本身可被當成阻斷服務**。任何知道帳號名稱的人，故意輸錯 5 次就能讓對方被鎖 15 分鐘，重複做就能長期鎖住。這跟 Windows 網域的帳號鎖定是同一種取捨。**demo 站台要特別留意**：`demo` 是共用、帳號名稱公開的唯一管理員，任何人輸錯 5 次，所有人都登不進去 15 分鐘。要立刻解鎖（不等 15 分鐘）：請另一位管理員在使用者管理頁替它重設密碼；如果它是唯一的管理員，就在資料庫對該帳號 `UPDATE app_users SET failed_login_attempts = 0, locked_until = NULL WHERE username = 'demo';`。若將來要避免，可改成「帳號＋來源 IP」一起計（uvicorn 預設會信任 127.0.0.1 的 Caddy 帶來的 `X-Forwarded-For`，所以 `request.client.host` 會是真實來源 IP），但這要多一張表，這次沒做。

### 16.2 登出與「強制登出」讓已發出的 access token 立刻失效

- **原本的問題**：access token 是無狀態 JWT，登出和強制登出（`revoke_sessions`）都只撤銷 refresh token，**已經發出去的 access token 在它自己的 20 分鐘效期內照樣能用**——實測登出後把登出前的 token 塞回去，`/api/auth/me` 仍回 200。對「管理員發現帳號被盜、按強制登出」這個情境最糟：按下去之後，對方手上的 token 還能再用最多 20 分鐘。（停用帳號原本就沒這個問題：`get_current_user` 每次請求都重新讀 `is_active`。）
- **修法**：`app_users.session_version`（整數，預設 0）。access token 簽發時把當下的值放進 `sv` 宣告，`get_current_user` 驗證時要求它等於該使用者目前的值；登出和強制登出把它 `+1`（用 SQL 運算式 `session_version = session_version + 1`，兩個並發請求不會互相蓋掉一次遞增），所有舊 token 立刻作廢。
- **為什麼用計數器而不是時間戳記**：第一版用「token 的 `iat` ≤ `tokens_invalidated_at` 就作廢」，寫測試前發現不對：JWT 的 `iat` 只有整數秒（無條件捨去），MySQL `DATETIME` 存入時四捨五入到秒，兩邊對不齊，登出後 1～2 秒內重新登入拿到的新 token 會被誤判作廢（人手操作碰不到，腳本和自動化測試會碰到）。計數器沒有時鐘和精度問題。`test_logging_back_in_right_after_logout_works` 專門守這點。
- **登出會讓同一使用者的「所有」access token 作廢，但不會把其他裝置登出**：其他裝置有自己的、沒被撤銷的 refresh token，下一個請求拿到 401 之後，前端 `client.ts` 的攔截器會自動 `/auth/refresh` 換新 token 再重試，使用者無感。強制登出則連 refresh token 一起全撤銷，對方必須重新輸入密碼。
- **相容舊 token**：升級前簽發的 token 沒有 `sv`，視為 0，等於所有人欄位的起始值，所以部署這次改動不會把任何人登出，舊 token 自然到期，直到有人登出把值加到 1 才會作廢。
- **登出時就算 refresh cookie 已經不在**，也會嘗試從 access token cookie 辨識是誰（過期的 token 辨識不出來，此時無事可做）。

### 16.3 登入節流與 token 失效的上線順序（⚠️ 順序錯了 demo 會連登入都壞）

這次有 schema 變更，而 `deploy.ps1` **不會**替 demo 跑 migration（`webapp_demo` 沒有 DDL 權限，見 `deploy/demo-setup.md`）。**先 migration、後部署程式碼**：

1. 用 root 對 `param_store_demo` 跑 `alembic upgrade head`（做法同 `deploy/demo-setup.md` 第 3 步：設 `ENV_FILE=.env.demo`、暫時把 `DB_USER`/`DB_PASSWORD` 蓋成 root）。這一步只對 `app_users` 加三個有預設值的欄位，**舊版程式碼對新 schema 完全相容**，所以先跑 migration 不需要停機。
2. 再跑 `deploy\deploy.ps1` 部署新版程式碼並重啟後端。
3. 不需要補 GRANT：`webapp_demo`／`webapp_svc` 對 `app_users` 是表級授權，自動涵蓋新欄位（只有新增「資料表」才要補）。
4. 反過來（先部署、後 migration）：新程式碼會 SELECT 不存在的欄位，所有需要登入的請求都會 500。

### 16.4 同一輪審查的後續補強（啟動檢查、回應時間、安全標頭）

**後端啟動時拒絕不安全的 `JWT_SECRET`**（`Settings.check_safe_to_serve()`，在 `create_app()` 呼叫）：`jwt_secret` 的預設值是 repo 裡公開的 `change-me-in-.env`，忘了設的部署會照常啟動，任何人都能自己簽出 admin 的登入憑證。現在 `COOKIE_SECURE=true`（正式／demo）而密鑰是範本預設值、或不到 32 個位元組（HS256 的最低要求）時，後端直接起不來，訊息會告訴你怎麼產生，且絕不印出密鑰本身（會進服務 log）。

- 檢查放在 `create_app()` 而不是 `get_settings()`：alembic 和 `scripts/` 也用 `get_settings()`，不該被它們用不到的 JWT 設定擋住。CI 的 alembic 步驟沒設 `COOKIE_SECURE`（預設 true），放在 `get_settings()` 會讓 CI 的 migration 失敗；主機上用 root 手動跑 migration 也一樣。已用真的 uvicorn／alembic 行程驗證：同樣的弱設定下 uvicorn 退出碼 1，alembic 照常執行。
- `COOKIE_SECURE=false`（本機 http 開發）不受影響。
- ⚠️ 換密鑰會讓所有人登出重新登入。部署這版之前先確認主機的 `.env`／`.env.demo`（見下面 16.5 第 0 步）。

**登入回應時間**：每條路徑（帳號不存在、密碼錯、停用、鎖定）都先驗一次 Argon2，不存在的帳號驗 `security.DUMMY_PASSWORD_HASH`（隨機密碼、同一組 Argon2 參數，永遠比對不成功）。驗證結果要到鎖定檢查之後才使用，所以鎖定中的帳號連正確密碼都被拒、不存在的帳號不管假雜湊比對結果都被拒。實測差距 44 ms（7 倍）→ 5.8 ms。**剩下的 5.8 ms 是存在的帳號多做的資料庫動作**（行鎖、失敗時寫計數、commit）；要完全抹平得加固定的最短回應時間（人為 sleep，會佔住執行緒），這次沒做。鎖定機制本身也限制了這個殘餘訊號：同一帳號 15 分鐘內只有前 5 次嘗試會走完整路徑。測試用 spy 計 `verify_password` 的呼叫次數，不用計時斷言（會 flaky）。

**安全回應標頭**（`deploy/Caddyfile` 的 `(security_headers)` snippet，主站與 demo 兩個 site block 都引入）：`X-Content-Type-Options: nosniff`、`X-Frame-Options: DENY`、`Referrer-Policy: same-origin`、`Permissions-Policy`（關相機／麥克風／定位）直接強制；`Content-Security-Policy` 先以 **Report-Only** 上線。

- 政策是依前端實際載入的資源收到最緊：只允許同源的 script／style／font／連線；`img-src` 加 `data:` 是為了 `index.html` 內嵌的 favicon；`style-src` 保守允許 `'unsafe-inline'` 給 Element Plus。
- **不加 HSTS**：瀏覽器不對 IP 位址套用 HSTS（demo 用 IP 連），而且 `tls internal` 的自簽憑證下，HSTS 一旦卡住，憑證信任出問題連點過警告的機會都沒有。哪天站台有了正式網域名稱與公開信任的憑證再加。
- **改成強制的步驟**：用瀏覽器開站台、打開 DevTools Console，把每個頁面點過一輪，再用 Console 的篩選框找 `Content Security Policy`；一筆都沒有，就把 Caddyfile 裡的標頭名稱 `Content-Security-Policy-Report-Only` 改成 `Content-Security-Policy`，**並在政策字串結尾補上 `; frame-ancestors 'none'`**（該指令在 report-only 模式會被瀏覽器忽略，所以這段期間防被嵌入框架靠的是 `X-Frame-Options`），再部署一次。
- 驗證：官方 Caddy 2.11.9 映像檔 `caddy validate` 通過；用 repo 檔案裡抽出來的 snippet 原文跑 Caddy 容器，實測五個標頭在靜態檔、SPA fallback、反向代理的 `/api/*` 三種回應上都有、各一次；無頭 Chromium 走過整個 app（登入含錯誤提示、全部路由、7 個通用表格、鋼種編輯、三個彈出視窗，24 次載入與互動）零違規、沒有空白頁，三個故意違規的對照（連線、行內 script、外部圖片）都被偵測到，注入的 script 確實被擋下。第 17 節的版本再以**強制模式**走過全部操作流程（正式 build、三種角色），同樣零違規。

### 16.5 這一輪全部改動的主機更新步驟

1. **第 0 步（部署前）**：確認主機上 `backend\.env.demo`（有正式環境的話還有 `backend\.env`）的 `JWT_SECRET` 是自己產生的、至少 32 個位元組，不是範本的 `change-me-in-.env`。要重新產生：`backend\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"`。不符合的話，部署後後端會起不來（這是刻意的）。
2. **合進 `main`**：`deploy.ps1` 只認 `origin/main`（`git reset --hard origin/main`），分支推上去主機不會變。
3. **先 migration、後部署**（16.3）：對 demo 的 migration 要用 root 手動跑，`deploy.ps1` 不會替 demo 跑。新增的 migration 檔案在主機上要等 `git fetch`＋`git reset --hard origin/main` 之後才存在，所以順序是：更新主機上的程式碼 → 跑 migration → 跑 `deploy.ps1`。
4. 部署完成後：確認標頭（`curl.exe -skI https://<主機>:8444/`），並依 16.4 把 CSP 從 Report-Only 改成強制。

### 16.6 自己改密碼（`POST /api/auth/change-password`）

- 每個登入的人都能改自己的密碼：要輸入目前的密碼，新密碼至少 8 個字，不可和目前的相同。
- **目前的密碼輸錯回 422，不是 401**：前端遇到 401 會當成登入過期，自動換憑證再送一次，同一個錯誤就會被算兩次。
- **和登入共用同一個失敗計數**：否則坐到一台沒鎖的電腦前，就能不受限制地猜密碼。連錯 5 次一樣鎖 15 分鐘。這裡會直接說明帳號被鎖定，因為對方已經登入這個帳號，沒有什麼需要隱瞞。
- **成功後其他裝置全部登出**（`revoke_sessions()`），目前這個瀏覽器拿到新的憑證，不用重新登入。
- ⚠️ demo 的共用帳號也適用：任何人都能改掉 `demo` 的密碼，把其他人擋在外面。替每個人建立自己的帳號就能避免，16.1 的鎖定也不會一次影響所有人。

## 17. 網頁和 Excel 刻意不同的地方

Excel 和網頁共用同一份資料庫，所以資料的意義必須一致：`change_log` 的格式、範圍的語意、並發控制的方式。除此之外，網頁以功能正確為準，不照抄 Excel。資料庫的欄位也以好管理為準，不必為了 Excel 保留（2026-12-29 決定）。

### 17.1 差異一覽

| 項目 | Excel | 網頁 |
|---|---|---|
| 尺寸範圍重疊 | 不檢查，同一尺寸可能對到兩筆預設值 | 存檔時擋下；空隙只提示（第 10.1、13.1 節） |
| 小數位數過多 | 除了公差，都由資料庫自動四捨五入，修改紀錄卻寫原值 | 擋下並說明最多幾位 |
| 文字過長、不可空白的欄位 | 通用表格只看 500 字上限和設定的必填，其餘顯示資料庫的錯誤 | 依資料表欄位的實際限制檢查，指出是哪一格 |
| 停用性質項目的上層 | 下層照樣啟用 | 要求一起停用（第 10.2 節） |
| R角、直棒、盤線、退火客製的尺寸範圍 | 只有新增時能填 | 既有資料也能改，可插入分段點（第 10.3 節） |
| 公差尺寸段 | 只能改公差值 | 可新增、改範圍、插入分段點、合併、刪除（第 13.1、13.2 節） |
| 管理項目的建置狀態 | 停用的資料也算筆數，除非 `filter_sql` 自己排除 | 只算啟用中的，停用筆數另外列出（第 17.2 節） |
| 管理項目的未建置數量 | 沒有資料、設定有誤的項目也算在內 | 分開顯示 |
| 總覽 | 啟用、停用全部列出；關鍵字當成一整段文字 | 預設只列使用中；關鍵字以空白分開，每個詞都要出現 |
| 關鍵字裡的 `%`、`_` | 被當成萬用字元 | 當一般文字 |
| 修改紀錄 | 只載入最新 1000 筆，篩選也只限這些 | 全部都能查，可依類別、動作、日期、修改者、關鍵字篩選 |
| 儲存前確認 | 每次都跳 | 只有會刪除資料時才確認；平常看儲存按鈕上的數量 |

### 17.2 管理項目（`services/prop_catalog.py`，`GET /api/param-console/prop-catalog`）

列出所有啟用中的性質項目，以及它的預設值建好了沒。哪個項目的預設值放在哪張表是設定（`prop_item_links`，由資料庫管理者維護），狀態每次即時計算，不存檔。

| 狀態 | 意思 |
|---|---|
| 已建置 | 列管（`manage_default='是'`），而且有啟用中的資料 |
| 無資料 | 列管，也有對應的資料表，但沒有啟用中的資料 |
| 未建置 | 列管，但 `prop_item_links` 沒有對應 |
| 設定有誤 | 對應的資料表不存在、篩選條件有錯、或網站帳號沒有讀取權限。只影響這一項，其他照常顯示；原因只給管理員看 |
| 有資料（未列管） | 沒有列管，但對應的表裡有啟用中的資料 |

- 「啟用中」看 `is_active = 1`；鋼種相關的三張表看 `steel_grades.status`；沒有啟用欄位的表（公差）全部都算。
- `filter_sql` 會原樣放進 SQL，信任程度和 `console_fields.select_expr` 相同：網站帳號對這張設定表只有讀取權限，寫得進去的人本來就能直接動資料庫。表名仍會檢查只含英數與底線。
- **改欄位名稱時，`filter_sql` 也要一起改**：條件裡直接寫著欄位名稱，漏掉時程式不會停，只有那一項變成「設定有誤」。硬度改欄位時就漏過一次。
- 「資料頁面」的連結用 `source_table` 對應（`utils/tablePages.ts`），不看 Excel 的巨集名稱。
- 「偶正形類」「長方形類」的 R角項目原本沒有對應，`db/link_corner_radius.sql` 把它們連到 `corner_radius`。這支要用 root 執行，可以重複執行，用法和還原語法都在檔頭。

### 17.3 預設值查詢（`services/resolve.py`，`GET /api/param-console/resolve`）

回答「這個尺寸、形狀、鋼種、客戶，實際適用哪些預設值」。唯讀，沒有自己的規則：範圍的判斷和存檔時用同一套（`ranges.py` 的 `SizeRange`）。

- 只列啟用中的資料。空白的條件不限制，但尺寸、鋼種、客戶至少要填一個。
- **尺寸依形狀分開填**：選了形狀，就依公差清單裡那個形狀的參數出現對應的欄位（`GET /api/param-console/resolve/dimensions`）：長方形是寬、高、對角，異形是寬、高，偶正形是對邊、對角。每個參數只用自己的尺寸查，對角用對角本身的尺寸；沒填的那一項不列出來。沒選形狀時只有一個尺寸，套用到每一個參數。
- **R角**用對邊查，有高的形狀用高查（標準公差表：偶正形看對邊、長方形看高）。異形照長方形處理，標準公差表沒有寫。
- 直棒、盤線型體依線徑分段，退火客製也只有一個尺寸，都不會拿寬、高去查。
- 填了尺寸：查公差、R角、直棒和盤線型體。填了鋼種：查標準退火條件。填了鋼種或客戶：查退火客製。
- 鋼種可以用名稱、簡稱或代碼查，不分大小寫。退火客製的材質是自由文字，一格可能寫好幾個鋼種（以 `/`、`、`、`,`、空白等分開），其中一個相符就算。客戶只要部分相符。
- **沒有符合的設定要明確寫出來**：每一組（公差的形狀＋參數、R角的形狀）分別說明目前涵蓋哪些尺寸，以及有沒有符合但已停用的資料（回應裡的 `covers`、`gaps`）。

### 17.4 主機更新步驟

這一版本身沒有 migration，也不需要補 GRANT。

API 的網址前面多了 `/param-console`。更新當下已經開著的舊分頁會存不了檔，所以部署前先請大家把手上的修改存好。

⚠️ **主機如果還沒更新過第 16 節的版本，要先照 16.5 檢查 `JWT_SECRET` 並跑 migration，再部署**，順序反過來會連登入都壞。不確定的話，照 `deploy/demo-setup.md` 第 3 步設好環境變數後執行 `alembic current`，顯示 `e0eb00345dda (head)` 才表示已經跑過。

1. 合進 `main`，在主機上跑 `deploy\deploy.ps1`。
2. 用 root 對 `param_store_demo` 執行一次 `db\link_corner_radius.sql`（指令見 `deploy/demo-setup.md` 第 2 步）。之後如果重建 demo 的資料，要再執行一次，完整步驟在同一份文件的第 6 節。
3. 請所有人在網站上按一次 F5。之前的版本沒有告訴瀏覽器要檢查更新，有些人可能還會看到舊畫面，或點選單沒有反應。從這一版開始不會再有這個問題：Caddyfile 加上了 `Cache-Control: no-cache`，更新當下開著的舊分頁也會提示重新載入（`frontend/src/router/failedPageLoads.ts`）。

### 17.5 硬度改欄位的更新步驟（2026-12-29）

新欄位見第 6.1 節。資料庫和網站要一起換：從執行 SQL 到部署完成，鋼種編輯、退火規範、以及用鋼種查的預設值查詢會打不開，其他頁面正常。

1. 程式合進 `main`。
2. 用 root 對 `param_store_demo` 和 `param_store` 各執行一次 `db\split_steel_hardness.sql`。可以重複執行，用法和還原的做法在檔案裡。
3. 在主機上跑 `deploy\deploy.ps1`。

這支 SQL 只改結構：熱處理保留原本的數值，補上單位 HRB；成型加工先留空，數值另外匯入，因為這個 repo 是公開的。總覽和「管理項目」計算筆數的條件也一起改讀新的欄位。

資料庫和「系統參數」活頁簿不一致時，以資料庫為準；活頁簿只用來補資料庫沒有的值（2026-12-29 決定）。成型加工就是這樣來的。

本機開發的資料庫照 README 用 `down -v` 重置再重載。
