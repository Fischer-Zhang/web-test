-- OPTIONAL local-dev seed data: a handful of made-up rows so that every page
-- has something to show while developing (CI loads it too: a few tests expect
-- the steel and annealing rows). Fake, illustrative values only -- never load
-- this against the real param_store.
--
-- Usage (after schema_reference.sql has already been applied):
--   mysql --default-character-set=utf8mb4 -uroot -pdevroot param_store < db/dev_seed.sql
SET NAMES utf8mb4;

INSERT INTO steel_grades (standard, category, name, short_name, status, created_by, updated_by) VALUES
  ('美國 (AISI/SAE)', '碳鋼-低碳鋼', 'TEST-1008', '1008', '使用中', 'dev_seed', 'dev_seed'),
  ('美國 (AISI/SAE)', '碳鋼-低碳鋼', 'TEST-1010', '1010', '使用中', 'dev_seed', 'dev_seed'),
  ('日本 (JIS)', '合金鋼-調質鋼', 'TEST-SCM415', 'SCM415', '停用', 'dev_seed', 'dev_seed');

INSERT INTO steel_annealing
  (grade_id, hold_temp, hold_hours, heat_rate, cool_rate, cool_to_temp,
   heat_treat_hardness_min, heat_treat_hardness_max, heat_treat_hardness_unit,
   forming_hardness_min, forming_hardness_max, forming_hardness_unit)
SELECT id, 720, 6, 100, 10, 600, 60, 75, 'HRB', 80, 90, 'HRB' FROM steel_grades WHERE name = 'TEST-1008';
INSERT INTO steel_annealing
  (grade_id, hold_temp, hold_hours, heat_rate, cool_rate, cool_to_temp,
   heat_treat_hardness_min, heat_treat_hardness_max, heat_treat_hardness_unit,
   forming_hardness_min, forming_hardness_max, forming_hardness_unit)
SELECT id, 727, 8, 100, 10, 600, 20, 25, 'HRC', 28, 35, 'HRC' FROM steel_grades WHERE name = 'TEST-1010';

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

INSERT INTO preset_bar_form
  (dia_min_mm, dia_max_mm, length_min_mm, length_max_mm, length_tol_minus_mm, length_tol_plus_mm,
   straightness_max, bundle_wt_min_kg, bundle_wt_max_kg, piece_wt_min_kg, piece_wt_max_kg, updated_by)
VALUES
  (3, 10, 2000, 3000, 0, 50, 1, 500, 1000, 0.5, 2, 'dev_seed'),
  (10, 20, 2000, 4000, 0, 50, 1, 500, 1000, 2, 8, 'dev_seed');

-- 6-8 mm is left out on purpose: the page points such gaps out.
INSERT INTO preset_coil_form (dia_min_mm, dia_max_mm, coil_direction, weight_min_kg, weight_max_kg, updated_by) VALUES
  (3, 6, '順時針', 300, 600, 'dev_seed'),
  (8, 16, '逆時針', 500, 900, 'dev_seed');

INSERT INTO corner_radius (code, shape, size_gt, size_le, radius_mm, updated_by) VALUES
  ('TEST-EPR-01', '偶正形類', 0, 10, 0.2, 'dev_seed'),
  ('TEST-EPR-02', '偶正形類', 10, 20, 0.4, 'dev_seed'),
  ('TEST-RCR-01', '長方形類', 0, 15, 0.3, 'dev_seed');

INSERT INTO preset_basic_values (category, param_name, default_value, updated_by) VALUES
  ('測試分類', '測試參數', '1 級', 'dev_seed');

-- One property item for every state 管理項目 can show. The two R角大小 items
-- have no link until db/link_corner_radius.sql is run.
INSERT INTO prop_items
  (item_code, parent_code, level_no, attr_name, type_name, item_name, manage_quality, manage_default, mgmt_level, sort_order, updated_by)
VALUES
  ('T-001', NULL,    1, '內部', '材質成分', '測試成分',       '是', '否', NULL,   100, 'dev_seed'),
  ('T-002', 'T-001', 2, '內部', '材質成分', '測試元素',       '是', '是', '關鍵', 101, 'dev_seed'),
  ('T-010', NULL,    1, '內部', '材質性質', '測試性質',       '是', '否', NULL,   200, 'dev_seed'),
  ('T-011', 'T-010', 2, '內部', '材質性質', '測試標準退火',   '是', '是', '重要', 201, 'dev_seed'),
  ('T-012', 'T-010', 2, '內部', '材質性質', '測試客製退火',   '是', '是', '重要', 202, 'dev_seed'),
  ('T-013', 'T-010', 2, '內部', '材質性質', '測試未列管項目', '是', '否', '次要', 203, 'dev_seed'),
  ('T-020', NULL,    1, '型體', '呈現型體', '測試型體',       '是', '否', NULL,   300, 'dev_seed'),
  ('T-021', 'T-020', 2, '型體', '呈現型體', '偶正形類',       '是', '否', NULL,   310, 'dev_seed'),
  ('T-022', 'T-021', 3, '型體', '呈現型體', '對邊',           '是', '否', NULL,   311, 'dev_seed'),
  ('T-023', 'T-022', 4, '型體', '呈現型體', 'R角大小',        '是', '是', '重要', 312, 'dev_seed'),
  ('T-024', 'T-020', 2, '型體', '呈現型體', '長方形類',       '是', '否', NULL,   320, 'dev_seed'),
  ('T-025', 'T-024', 3, '型體', '呈現型體', '厚度',           '是', '否', NULL,   321, 'dev_seed'),
  ('T-026', 'T-025', 4, '型體', '呈現型體', 'R角大小',        '是', '是', '重要', 322, 'dev_seed'),
  ('T-027', 'T-020', 2, '型體', '呈現型體', '測試直棒型體',   '是', '是', '次要', 330, 'dev_seed'),
  ('T-030', NULL,    1, '包裝', '包裝方式', '測試包裝',       '否', '否', NULL,   400, 'dev_seed'),
  ('T-031', 'T-030', 2, '包裝', '包裝方式', '測試無資料項目', '否', '是', '次要', 401, 'dev_seed'),
  ('T-032', 'T-030', 2, '包裝', '包裝方式', '測試設定錯誤',   '否', '是', '次要', 402, 'dev_seed');

INSERT INTO prop_item_links (item_code, module_code, source_table, filter_sql, sort_order) VALUES
  ('T-002', 'steel',      'steel_compositions',     'element = ''C''', 10),
  ('T-011', 'steel',      'steel_annealing',        NULL, 10),
  ('T-012', 'anneal_cus', 'anneal_preset_custom',   'is_active = 1', 10),
  ('T-013', 'tolerance',  'tolerance_values',       NULL, 10),
  ('T-027', 'bar_form',   'preset_bar_form',        'is_active = 1', 10),
  ('T-031', 'packing',    'preset_packing_methods', 'is_active = 1', 10),
  ('T-032', 'none',       'no_such_table',          NULL, 10);

INSERT INTO change_log (action_type, db_name, table_name, record_key, changed_by, change_note, changed_at) VALUES
  ('新增', 'param_store', 'steel_grades', 'TEST-1008', 'dev_seed', '新增測試鋼種', NOW()),
  ('修改', 'param_store', 'tolerance_segments', 'TEST-RO-01', 'dev_seed', '公差(-) 原值 0.05->0.07', NOW());
