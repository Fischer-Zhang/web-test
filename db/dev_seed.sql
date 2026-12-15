-- OPTIONAL local-dev seed data: a handful of made-up rows so Phase 2's
-- read-only pages (dashboard stats / overview search / change log) have
-- something real to query while developing. Fake, illustrative values only
-- -- never load this against the real param_store.
--
-- Usage (after schema_reference.sql has already been applied):
--   mysql --default-character-set=utf8mb4 -uroot -pdevroot param_store < db/dev_seed.sql
SET NAMES utf8mb4;

INSERT INTO steel_grades (standard, category, name, short_name, status, created_by, updated_by) VALUES
  ('美國 (AISI/SAE)', '碳鋼-低碳鋼', 'TEST-1008', '1008', '使用中', 'dev_seed', 'dev_seed'),
  ('美國 (AISI/SAE)', '碳鋼-低碳鋼', 'TEST-1010', '1010', '使用中', 'dev_seed', 'dev_seed'),
  ('日本 (JIS)', '合金鋼-調質鋼', 'TEST-SCM415', 'SCM415', '停用', 'dev_seed', 'dev_seed');

INSERT INTO steel_annealing (grade_id, hold_temp, hold_hours, heat_rate, cool_rate, cool_to_temp, hrb_min, hrb_max)
SELECT id, 720, 6, 100, 10, 600, 60, 75 FROM steel_grades WHERE name = 'TEST-1008';
INSERT INTO steel_annealing (grade_id, hold_temp, hold_hours, heat_rate, cool_rate, cool_to_temp, hrb_min, hrb_max)
SELECT id, 727, 8, 100, 10, 600, 62, 78 FROM steel_grades WHERE name = 'TEST-1010';

INSERT INTO steel_compositions (grade_id, element, raw_text)
SELECT id, 'C', '0.06-0.08' FROM steel_grades WHERE name = 'TEST-1008';

INSERT INTO tolerance_segments (code, shape, shape_param, size_gt, size_le, created_by, updated_by) VALUES
  ('TEST-RO-01', '圓形類', '直徑', 0, 3, 'dev_seed', 'dev_seed'),
  ('TEST-RO-02', '圓形類', '直徑', 3, 6, 'dev_seed', 'dev_seed');

INSERT INTO tolerance_values (segment_id, process_state, tol_minus, tol_plus)
SELECT id, '冷抽中間品', 0.07, 0.07 FROM tolerance_segments WHERE code = 'TEST-RO-01';
INSERT INTO tolerance_values (segment_id, process_state, tol_minus, tol_plus)
SELECT id, '冷抽中間品', 0.11, 0.11 FROM tolerance_segments WHERE code = 'TEST-RO-02';

INSERT INTO anneal_preset_custom
  (customer_product, model_category, steel_grade, size_max_mm, anneal_pass_no,
   soak_temp, soak_hours, hardness_min, hardness_max, is_active, created_at, updated_by)
VALUES
  ('測試客戶-測試產品', 'T1', 'S55C', 16, 1, 700, 8, 78, 86, 1, NOW(), 'dev_seed');

INSERT INTO change_log (action_type, db_name, table_name, record_key, changed_by, change_note, changed_at) VALUES
  ('新增', 'param_store', 'steel_grades', 'TEST-1008', 'dev_seed', '新增測試鋼種', NOW()),
  ('修改', 'param_store', 'tolerance_segments', 'TEST-RO-01', 'dev_seed', '公差(-) 原值 0.05->0.07', NOW());
