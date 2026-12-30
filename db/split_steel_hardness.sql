-- 鋼種的硬度分成「熱處理」和「成型加工」兩組，各有自己的單位（db/business-rules.md §6.1）。
--
--   steel_annealing 原本        改成
--   hrb_min                     heat_treat_hardness_min
--   hrb_max                     heat_treat_hardness_max
--   hrb_center（自動計算）      heat_treat_hardness_center（自動計算）
--   （固定是 HRB）              heat_treat_hardness_unit
--   （沒有）                    forming_hardness_min、forming_hardness_max、forming_hardness_unit
--
-- 原本的數值都留著，單位補上 HRB；總覽（v_param_overview）和「管理項目」計算筆數的條件
-- （prop_item_links）改讀新的欄位。
-- 只改結構，不含任何要匯入的硬度數值：這個 repo 是公開的。
--
-- 為什麼不是 Alembic：steel_annealing 是原本就有的表，不歸它管，網站帳號也沒有改結構的
-- 權限（§11）。請用 root 執行。
--
-- 用法（Windows 請用 cmd，PowerShell 不支援 <）：
--   mysql --default-character-set=utf8mb4 -uroot -p param_store_demo < db\split_steel_hardness.sql
--
-- * 可以重複執行：已經改過的資料庫不會再有變動。
-- * 執行後，還在讀舊欄位的程式會立刻出錯，所以網站要接著部署新版（步驟見 §17.5）。
-- * 還原的做法在最後面。

SET NAMES utf8mb4;
SET SESSION lock_wait_timeout = 10;  -- 有人正在用這張表時，10 秒後放棄，不會卡住其他人
SET @safe = @@SESSION.sql_safe_updates, SESSION sql_safe_updates = 0;  -- Workbench 的安全更新模式，最後會恢復

-- [結構開始]
-- 欄位：一次完成，中途失敗就完全不動。舊檢查條件的名稱每個資料庫不同，所以用查的；
-- 查不到 hrb_min 代表已經改過，什麼都不做。
SET @sql = IFNULL((
  SELECT CONCAT("ALTER TABLE steel_annealing ", IFNULL(CONCAT("DROP CHECK `", k.CONSTRAINT_NAME, "`,"), ""), "
    DROP COLUMN hrb_center,
    CHANGE COLUMN hrb_min heat_treat_hardness_min DECIMAL(4,1) NULL COMMENT '熱處理硬度下限',
    CHANGE COLUMN hrb_max heat_treat_hardness_max DECIMAL(4,1) NULL COMMENT '熱處理硬度上限',
    ADD COLUMN heat_treat_hardness_center DECIMAL(4,0) GENERATED ALWAYS AS
      (ROUND((heat_treat_hardness_min + heat_treat_hardness_max) / 2, 0)) STORED COMMENT '熱處理硬度中心值（自動計算）',
    ADD COLUMN heat_treat_hardness_unit VARCHAR(8) NULL COMMENT '熱處理硬度單位（HRB、HRC）',
    ADD COLUMN forming_hardness_min DECIMAL(4,1) NULL COMMENT '成型加工硬度下限',
    ADD COLUMN forming_hardness_max DECIMAL(4,1) NULL COMMENT '成型加工硬度上限',
    ADD COLUMN forming_hardness_unit VARCHAR(8) NULL COMMENT '成型加工硬度單位（HRB、HRC）',
    ADD CONSTRAINT ck_heat_treat_hardness_order CHECK (heat_treat_hardness_min <= heat_treat_hardness_max),
    ADD CONSTRAINT ck_forming_hardness_order CHECK (forming_hardness_min <= forming_hardness_max)")
    FROM information_schema.COLUMNS c
    LEFT JOIN information_schema.TABLE_CONSTRAINTS k
      ON k.TABLE_SCHEMA = c.TABLE_SCHEMA AND k.TABLE_NAME = c.TABLE_NAME AND k.CONSTRAINT_TYPE = 'CHECK'
   WHERE c.TABLE_SCHEMA = DATABASE() AND c.TABLE_NAME = 'steel_annealing' AND c.COLUMN_NAME = 'hrb_min'
), 'DO 0');
PREPARE s FROM @sql;
EXECUTE s;

-- 原本的數值都是 HRB。
UPDATE steel_annealing SET heat_treat_hardness_unit = 'HRB'
 WHERE heat_treat_hardness_unit IS NULL
   AND (heat_treat_hardness_min IS NOT NULL OR heat_treat_hardness_max IS NOT NULL);

-- 總覽：從現有的定義換掉欄位名稱，單位改讀新欄位（原本寫死 HRB），其他內容和擁有者都不變。
SET @sql = (
  SELECT CONCAT("CREATE OR REPLACE DEFINER = `", REPLACE(DEFINER, "@", "`@`"), "` VIEW v_param_overview AS ",
           REPLACE(REPLACE(REPLACE(REPLACE(VIEW_DEFINITION,
             "'HRB' AS `HRB`", "`a`.`heat_treat_hardness_unit`"),
             "`hrb_min`", "`heat_treat_hardness_min`"),
             "`hrb_max`", "`heat_treat_hardness_max`"),
             "`hrb_center`", "`heat_treat_hardness_center`"))
    FROM information_schema.VIEWS
   WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'v_param_overview'
);
PREPARE s FROM @sql;
EXECUTE s;
DEALLOCATE PREPARE s;

-- 「管理項目」計算筆數的條件也寫著欄位名稱，沒有一起換的話，那一項會變成「設定有誤」。
UPDATE prop_item_links
   SET filter_sql = 'heat_treat_hardness_min IS NOT NULL OR heat_treat_hardness_max IS NOT NULL'
 WHERE item_code = 'A3-012'
   AND source_table = 'steel_annealing'
   AND filter_sql = 'hrb_min IS NOT NULL OR hrb_max IS NOT NULL';
-- [結構結束]

SET SESSION sql_safe_updates = @safe;

-- 結果：每組硬度各有幾個鋼種。剛執行完時，成型加工還沒有數值，單位是 NULL。
SELECT '熱處理' AS `硬度`, heat_treat_hardness_unit AS `單位`, COUNT(*) AS `鋼種數` FROM steel_annealing GROUP BY 2
UNION ALL
SELECT '成型加工', forming_hardness_unit, COUNT(*) FROM steel_annealing GROUP BY 2;

-- 還原（要一起換回舊版網站；兩組的單位和成型加工的數值會刪除）：把以下每行開頭的 -- 拿掉再執行。
-- ALTER TABLE steel_annealing
--   DROP CHECK ck_heat_treat_hardness_order,
--   DROP CHECK ck_forming_hardness_order,
--   DROP COLUMN heat_treat_hardness_center,
--   DROP COLUMN heat_treat_hardness_unit,
--   DROP COLUMN forming_hardness_min,
--   DROP COLUMN forming_hardness_max,
--   DROP COLUMN forming_hardness_unit,
--   CHANGE COLUMN heat_treat_hardness_min hrb_min DECIMAL(4,1) NULL,
--   CHANGE COLUMN heat_treat_hardness_max hrb_max DECIMAL(4,1) NULL,
--   ADD COLUMN hrb_center DECIMAL(4,0) GENERATED ALWAYS AS (ROUND((hrb_min + hrb_max) / 2, 0)) STORED,
--   ADD CONSTRAINT ck_hrb_order CHECK (hrb_min IS NULL OR hrb_max IS NULL OR hrb_min <= hrb_max);
-- SET @sql = (
--   SELECT CONCAT("CREATE OR REPLACE DEFINER = `", REPLACE(DEFINER, "@", "`@`"), "` VIEW v_param_overview AS ",
--            REPLACE(REPLACE(REPLACE(REPLACE(VIEW_DEFINITION,
--              "`a`.`heat_treat_hardness_unit` AS `heat_treat_hardness_unit`", "'HRB' AS `HRB`"),
--              "`heat_treat_hardness_min`", "`hrb_min`"),
--              "`heat_treat_hardness_max`", "`hrb_max`"),
--              "`heat_treat_hardness_center`", "`hrb_center`"))
--     FROM information_schema.VIEWS
--    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'v_param_overview'
-- );
-- PREPARE s FROM @sql;
-- EXECUTE s;
-- DEALLOCATE PREPARE s;
-- UPDATE prop_item_links
--    SET filter_sql = 'hrb_min IS NOT NULL OR hrb_max IS NOT NULL'
--  WHERE item_code = 'A3-012'
--    AND source_table = 'steel_annealing'
--    AND filter_sql = 'heat_treat_hardness_min IS NOT NULL OR heat_treat_hardness_max IS NOT NULL';
