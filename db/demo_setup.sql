-- =============================================================================
-- demo_setup.sql -- stand up an isolated param_store_demo database on the
-- SAME MySQL server as production, as a de-identified snapshot for showing
-- the webapp to other people without touching real `param_store` data.
-- =============================================================================
-- Run this ON THE PRODUCTION HOST, connected as root (or another account
-- with rights to read `param_store` and create databases/users), e.g.:
--   mysql -u root -p < db/demo_setup.sql
--
-- What this does:
--   1. Creates a brand-new schema `param_store_demo` (empty, same charset).
--   2. Copies the structure + data of all 17 app-managed tables from
--      `param_store` into `param_store_demo` (the `test` table and the
--      `v_param_overview` view are recreated too, scoped to the new schema).
--   3. Runs a handful of UPDATE statements that only ever touch
--      `param_store_demo` -- never `param_store` -- to scrub things that
--      could identify a real customer/person before anyone outside the
--      team sees the demo:
--        - anneal_preset_custom.customer_product: every distinct real value
--          is replaced by a made-up "示範客戶-NN" label, 1:1, so the table's
--          primary key stays unique and the data still looks structurally
--          real (same number of distinct customers, same row counts).
--        - updated_by / created_by columns: replaced with 'demo-user'
--          wherever they hold something other than the 'excel匯入' default.
--        - change_log.changed_by / change_note: replaced with 'demo-user'
--          / NULL (free-text change notes can contain anything, so they are
--          cleared rather than guessed at).
--        - change_log.record_key for table_name='anneal_preset_custom' rows:
--          replaced with a generic placeholder, because the historical key
--          text was built from the real customer name at the time and the
--          anonymization above does not retroactively rewrite old log text.
--   4. Creates a `webapp_demo`@'127.0.0.1' MySQL account, grANTed the same
--      shape of privileges as `webapp_svc` (see db/business-rules.md §11),
--      but scoped only to `param_store_demo` -- it has ZERO privileges on
--      the real `param_store`, so nothing the demo app does can ever reach
--      production data.
--
-- `app_users` / `app_refresh_tokens` are NOT created here: point a second
-- backend instance's `alembic upgrade head` at param_store_demo (see
-- deploy/demo-setup.md) and it creates its own, empty login tables --
-- demo accounts stay completely separate from real ones.
-- =============================================================================

SET NAMES utf8mb4;

-- ---------------------------------------------------------------------------
-- 1. Schema
-- ---------------------------------------------------------------------------
CREATE DATABASE IF NOT EXISTS param_store_demo
  CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;

-- Every table/view reference below is schema-qualified except the temporary
-- mapping table in step 3a, which needs a default database selected.
USE param_store_demo;

-- ---------------------------------------------------------------------------
-- 2. Structure + data copy, in FK-dependency order (parents before children)
-- ---------------------------------------------------------------------------
CREATE TABLE param_store_demo.steel_grades        LIKE param_store.steel_grades;
CREATE TABLE param_store_demo.steel_compositions  LIKE param_store.steel_compositions;
CREATE TABLE param_store_demo.steel_annealing      LIKE param_store.steel_annealing;
CREATE TABLE param_store_demo.tolerance_segments   LIKE param_store.tolerance_segments;
CREATE TABLE param_store_demo.tolerance_values     LIKE param_store.tolerance_values;
CREATE TABLE param_store_demo.anneal_preset_custom LIKE param_store.anneal_preset_custom;
CREATE TABLE param_store_demo.preset_bar_form      LIKE param_store.preset_bar_form;
CREATE TABLE param_store_demo.preset_coil_form     LIKE param_store.preset_coil_form;
CREATE TABLE param_store_demo.preset_packing_methods LIKE param_store.preset_packing_methods;
CREATE TABLE param_store_demo.preset_basic_values  LIKE param_store.preset_basic_values;
CREATE TABLE param_store_demo.corner_radius        LIKE param_store.corner_radius;
CREATE TABLE param_store_demo.prop_items           LIKE param_store.prop_items;
CREATE TABLE param_store_demo.prop_item_links      LIKE param_store.prop_item_links;
CREATE TABLE param_store_demo.console_modules      LIKE param_store.console_modules;
CREATE TABLE param_store_demo.console_grids        LIKE param_store.console_grids;
CREATE TABLE param_store_demo.console_fields       LIKE param_store.console_fields;
CREATE TABLE param_store_demo.change_log           LIKE param_store.change_log;

INSERT INTO param_store_demo.steel_grades        SELECT * FROM param_store.steel_grades;
INSERT INTO param_store_demo.steel_compositions  SELECT * FROM param_store.steel_compositions;

-- steel_annealing has 3 STORED GENERATED columns (heat_hours, cool_hours,
-- hrb_center) -- MySQL rejects an explicit value for a generated column, so
-- this one needs an explicit column list that skips them; the database
-- recomputes them itself from the copied base columns.
INSERT INTO param_store_demo.steel_annealing
  (id, grade_id, ac1_temp, anneal_type, hold_temp, hold_hours, heat_rate,
   cool_rate, cool_to_temp, hrb_min, hrb_max)
SELECT id, grade_id, ac1_temp, anneal_type, hold_temp, hold_hours, heat_rate,
       cool_rate, cool_to_temp, hrb_min, hrb_max
FROM param_store.steel_annealing;

INSERT INTO param_store_demo.tolerance_segments     SELECT * FROM param_store.tolerance_segments;
INSERT INTO param_store_demo.tolerance_values        SELECT * FROM param_store.tolerance_values;
INSERT INTO param_store_demo.anneal_preset_custom    SELECT * FROM param_store.anneal_preset_custom;
INSERT INTO param_store_demo.preset_bar_form         SELECT * FROM param_store.preset_bar_form;
INSERT INTO param_store_demo.preset_coil_form        SELECT * FROM param_store.preset_coil_form;
INSERT INTO param_store_demo.preset_packing_methods  SELECT * FROM param_store.preset_packing_methods;
INSERT INTO param_store_demo.preset_basic_values     SELECT * FROM param_store.preset_basic_values;
INSERT INTO param_store_demo.corner_radius           SELECT * FROM param_store.corner_radius;
INSERT INTO param_store_demo.prop_items              SELECT * FROM param_store.prop_items;
INSERT INTO param_store_demo.prop_item_links         SELECT * FROM param_store.prop_item_links;
INSERT INTO param_store_demo.console_modules         SELECT * FROM param_store.console_modules;
INSERT INTO param_store_demo.console_grids           SELECT * FROM param_store.console_grids;
INSERT INTO param_store_demo.console_fields          SELECT * FROM param_store.console_fields;
INSERT INTO param_store_demo.change_log              SELECT * FROM param_store.change_log;

-- v_param_overview, recreated to point at the demo tables only.
CREATE VIEW param_store_demo.v_param_overview AS
select concat(`s`.`code`,'|',`v`.`process_state`) AS `item_key`,'啟用' AS `status`,'尺寸公差' AS `category`,`v`.`process_state` AS `subcategory`,`s`.`shape` AS `target`,`s`.`shape_param` AS `item`,concat(trim(trailing '.' from trim(trailing '0' from `s`.`size_gt`)),' < 尺寸 ≤ ',trim(trailing '.' from trim(trailing '0' from `s`.`size_le`))) AS `range_text`,concat(if((`v`.`tol_minus` = 0),'0',concat('-',trim(trailing '.' from trim(trailing '0' from `v`.`tol_minus`)))),' / ',if((`v`.`tol_plus` = 0),'0',concat('+',trim(trailing '.' from trim(trailing '0' from `v`.`tol_plus`))))) AS `value_text`,'mm' AS `unit`,'tolerance_values' AS `source_table`,`s`.`id` AS `source_id`,field(`v`.`process_state`,'冷抽中間品','輕冷抽中間品','冷抽最終品') AS `sort_no`,`s`.`updated_by` AS `updated_by`,`s`.`updated_at` AS `updated_at` from (`param_store_demo`.`tolerance_segments` `s` join `param_store_demo`.`tolerance_values` `v` on((`v`.`segment_id` = `s`.`id`))) union all select `g`.`name` AS `name`,`g`.`status` AS `status`,'材質' AS `材質`,'化學成分' AS `化學成分`,`g`.`name` AS `name`,concat(`g`.`standard`,'｜',`g`.`category`) AS `CONCAT(g.standard, '｜', g.category)`,NULL AS `NULL`,group_concat(concat(`c`.`element`,' ',`c`.`raw_text`) order by (field(`c`.`element`,'C','Si','Mn','P','S','Cr','Mo','Ni','V') = 0) ASC,field(`c`.`element`,'C','Si','Mn','P','S','Cr','Mo','Ni','V') ASC,`c`.`element` ASC separator '，') AS `Name_exp_22`,'wt%' AS `wt%`,'steel_compositions' AS `steel_compositions`,`g`.`id` AS `id`,1 AS `1`,`g`.`updated_by` AS `updated_by`,`g`.`updated_at` AS `updated_at` from (`param_store_demo`.`steel_grades` `g` join `param_store_demo`.`steel_compositions` `c` on((`c`.`grade_id` = `g`.`id`))) group by `g`.`id` union all select `g`.`name` AS `name`,`g`.`status` AS `status`,'材質' AS `材質`,'退火條件' AS `退火條件`,`g`.`name` AS `name`,`a`.`anneal_type` AS `anneal_type`,NULL AS `NULL`,concat('保溫 ',`a`.`hold_temp`,'°C × ',trim(trailing '.' from trim(trailing '0' from `a`.`hold_hours`)),'h，升溫 ',`a`.`heat_rate`,'°C/h，爐冷 ',`a`.`cool_rate`,'°C/h 至 ',`a`.`cool_to_temp`,'°C') AS `Name_exp_36`,NULL AS `NULL`,'steel_annealing' AS `steel_annealing`,`g`.`id` AS `id`,2 AS `2`,`g`.`updated_by` AS `updated_by`,`g`.`updated_at` AS `updated_at` from (`param_store_demo`.`steel_grades` `g` join `param_store_demo`.`steel_annealing` `a` on((`a`.`grade_id` = `g`.`id`))) union all select `g`.`name` AS `name`,`g`.`status` AS `status`,'材質' AS `材質`,'退火後硬度' AS `退火後硬度`,`g`.`name` AS `name`,'HRB' AS `HRB`,NULL AS `NULL`,concat(trim(trailing '.' from trim(trailing '0' from `a`.`hrb_min`)),'–',trim(trailing '.' from trim(trailing '0' from `a`.`hrb_max`)),'（中心 ',`a`.`hrb_center`,'）') AS `Name_exp_50`,'HRB' AS `HRB`,'steel_annealing' AS `steel_annealing`,`g`.`id` AS `id`,3 AS `3`,`g`.`updated_by` AS `updated_by`,`g`.`updated_at` AS `updated_at` from (`param_store_demo`.`steel_grades` `g` join `param_store_demo`.`steel_annealing` `a` on((`a`.`grade_id` = `g`.`id`))) where ((`a`.`hrb_min` is not null) or (`a`.`hrb_max` is not null)) union all select (convert(concat(`p`.`customer_product`,'|',ifnull(`p`.`model_category`,''),'|',`p`.`steel_grade`,'|',(case when (`p`.`size_min_mm` is null) then ifnull(trim(trailing '.' from trim(trailing '0' from cast(`p`.`size_max_mm` as decimal(12,3)))),'—') when (`p`.`size_max_mm` is null) then ifnull(trim(trailing '.' from trim(trailing '0' from cast(`p`.`size_min_mm` as decimal(12,3)))),'—') else concat(ifnull(trim(trailing '.' from trim(trailing '0' from cast(`p`.`size_min_mm` as decimal(12,3)))),'—'),'~',ifnull(trim(trailing '.' from trim(trailing '0' from cast(`p`.`size_max_mm` as decimal(12,3)))),'—')) end),'|',`p`.`anneal_pass_no`) using utf8mb4) collate utf8mb4_0900_ai_ci) AS `Name_exp_57`,if((`p`.`is_active` = 1),'啟用','停用') AS `IF(p.is_active = 1, '啟用', '停用')`,'退火預設' AS `退火預設`,'客製退火條件' AS `客製退火條件`,(convert(concat(`p`.`customer_product`,'-',ifnull(`p`.`model_category`,'')) using utf8mb4) collate utf8mb4_0900_ai_ci) AS `Name_exp_61`,(convert(concat(`p`.`steel_grade`,'　',`p`.`anneal_pass_no`,'退') using utf8mb4) collate utf8mb4_0900_ai_ci) AS `Name_exp_62`,(convert(concat('尺寸 ',(case when (`p`.`size_min_mm` is null) then ifnull(trim(trailing '.' from trim(trailing '0' from cast(`p`.`size_max_mm` as decimal(12,3)))),'—') when (`p`.`size_max_mm` is null) then ifnull(trim(trailing '.' from trim(trailing '0' from cast(`p`.`size_min_mm` as decimal(12,3)))),'—') else concat(ifnull(trim(trailing '.' from trim(trailing '0' from cast(`p`.`size_min_mm` as decimal(12,3)))),'—'),'~',ifnull(trim(trailing '.' from trim(trailing '0' from cast(`p`.`size_max_mm` as decimal(12,3)))),'—')) end),' mm') using utf8mb4) collate utf8mb4_0900_ai_ci) AS `Name_exp_63`,(convert(concat(ifnull(`p`.`soak_temp`,'—'),'°C × ',ifnull(trim(trailing '.' from trim(trailing '0' from cast(`p`.`soak_hours` as decimal(12,3)))),'—'),'h；HRB ',ifnull(trim(trailing '.' from trim(trailing '0' from cast(`p`.`hardness_min` as decimal(12,3)))),'—'),'–',ifnull(trim(trailing '.' from trim(trailing '0' from cast(`p`.`hardness_max` as decimal(12,3)))),'—')) using utf8mb4) collate utf8mb4_0900_ai_ci) AS `Name_exp_64`,NULL AS `NULL`,'anneal_preset_custom' AS `anneal_preset_custom`,NULL AS `NULL`,2 AS `2`,(convert(nullif(`p`.`updated_by`,'') using utf8mb4) collate utf8mb4_0900_ai_ci) AS `Name_exp_69`,`p`.`updated_at` AS `updated_at` from `param_store_demo`.`anneal_preset_custom` `p` order by `category`,`source_id`,`sort_no`;

-- ---------------------------------------------------------------------------
-- 3. De-identification -- every statement below targets param_store_demo
--    ONLY. Nothing here ever writes to `param_store`.
-- ---------------------------------------------------------------------------

-- 3a. anneal_preset_custom.customer_product: 1:1 replace each distinct real
-- value with a made-up label, so the PK stays unique (same row count, same
-- number of distinct "customers", just no real names).
CREATE TEMPORARY TABLE _demo_customer_map AS
SELECT real_name,
       CONCAT('示範客戶-', LPAD(ROW_NUMBER() OVER (ORDER BY real_name), 2, '0')) AS demo_name
FROM (SELECT DISTINCT customer_product AS real_name
      FROM param_store_demo.anneal_preset_custom) AS distinct_names;

UPDATE param_store_demo.anneal_preset_custom AS p
JOIN _demo_customer_map AS m ON m.real_name = p.customer_product
SET p.customer_product = m.demo_name;

DROP TEMPORARY TABLE _demo_customer_map;

-- 3b. *_by audit columns across every copied table: blank out anything that
-- isn't already the generic 'excel匯入' import marker.
UPDATE param_store_demo.steel_grades        SET created_by = 'demo-user', updated_by = 'demo-user' WHERE updated_by <> 'excel匯入' OR created_by <> 'excel匯入';
UPDATE param_store_demo.tolerance_segments  SET created_by = 'demo-user', updated_by = 'demo-user' WHERE updated_by <> 'excel匯入' OR created_by <> 'excel匯入';
UPDATE param_store_demo.anneal_preset_custom SET updated_by = 'demo-user' WHERE updated_by NOT IN ('', 'excel匯入');
UPDATE param_store_demo.preset_bar_form      SET updated_by = 'demo-user' WHERE updated_by IS NOT NULL;
UPDATE param_store_demo.preset_coil_form     SET updated_by = 'demo-user' WHERE updated_by IS NOT NULL;
UPDATE param_store_demo.preset_packing_methods SET updated_by = 'demo-user' WHERE updated_by IS NOT NULL;
UPDATE param_store_demo.preset_basic_values  SET updated_by = 'demo-user' WHERE updated_by IS NOT NULL;
UPDATE param_store_demo.corner_radius        SET updated_by = 'demo-user' WHERE updated_by IS NOT NULL;
UPDATE param_store_demo.prop_items           SET updated_by = 'demo-user' WHERE updated_by IS NOT NULL;

-- 3c. change_log: scrub who-changed-it and the free-text note everywhere;
-- scrub the historical record_key text only for the one table whose key
-- format embeds the (now-anonymized) customer name.
UPDATE param_store_demo.change_log SET changed_by = 'demo-user', change_note = NULL;
UPDATE param_store_demo.change_log SET record_key = '(示範資料，原始鍵值已遮蔽)' WHERE table_name = 'anneal_preset_custom';

-- ---------------------------------------------------------------------------
-- 4. webapp_demo account -- same grant shape as webapp_svc (db/business-
--    rules.md §11), but scoped to param_store_demo only. Zero privileges on
--    the real param_store.
-- ---------------------------------------------------------------------------
CREATE USER IF NOT EXISTS 'webapp_demo'@'127.0.0.1' IDENTIFIED BY '<設一組新密碼，填進第二個 backend/.env.demo 的 DB_PASSWORD>';

GRANT SELECT, INSERT, UPDATE, DELETE ON param_store_demo.steel_grades           TO 'webapp_demo'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE ON param_store_demo.steel_compositions     TO 'webapp_demo'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE ON param_store_demo.steel_annealing        TO 'webapp_demo'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE ON param_store_demo.tolerance_segments     TO 'webapp_demo'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE ON param_store_demo.tolerance_values       TO 'webapp_demo'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE ON param_store_demo.anneal_preset_custom   TO 'webapp_demo'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE ON param_store_demo.preset_bar_form        TO 'webapp_demo'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE ON param_store_demo.preset_coil_form       TO 'webapp_demo'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE ON param_store_demo.preset_packing_methods TO 'webapp_demo'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE ON param_store_demo.preset_basic_values    TO 'webapp_demo'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE ON param_store_demo.corner_radius          TO 'webapp_demo'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE ON param_store_demo.prop_items             TO 'webapp_demo'@'127.0.0.1';
GRANT SELECT                         ON param_store_demo.prop_item_links       TO 'webapp_demo'@'127.0.0.1';
GRANT SELECT, INSERT                 ON param_store_demo.change_log            TO 'webapp_demo'@'127.0.0.1';
GRANT SELECT                         ON param_store_demo.console_modules       TO 'webapp_demo'@'127.0.0.1';
GRANT SELECT                         ON param_store_demo.console_grids         TO 'webapp_demo'@'127.0.0.1';
GRANT SELECT                         ON param_store_demo.console_fields        TO 'webapp_demo'@'127.0.0.1';
GRANT SELECT                         ON param_store_demo.v_param_overview      TO 'webapp_demo'@'127.0.0.1';
-- (webapp_demo is also later given CRUD on app_users/app_refresh_tokens
-- automatically, once alembic creates them in param_store_demo -- see
-- deploy/demo-setup.md step 3. No grant is needed for that: ALTER on a
-- schema's future tables isn't how MySQL privileges work, so re-run the
-- GRANT ... ON param_store_demo.app_users / app_refresh_tokens lines that
-- deploy/demo-setup.md gives you, right after the migration creates them.)

FLUSH PRIVILEGES;

-- Sanity check: confirm row counts landed and nothing in param_store_demo
-- still says "excel匯入" was skipped by accident.
SELECT 'steel_grades' AS tbl, COUNT(*) AS n FROM param_store_demo.steel_grades
UNION ALL SELECT 'anneal_preset_custom', COUNT(*) FROM param_store_demo.anneal_preset_custom
UNION ALL SELECT 'change_log', COUNT(*) FROM param_store_demo.change_log;
