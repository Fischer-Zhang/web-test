-- =============================================================================
-- param_store -- reconstructed schema reference (NOT the authoritative DDL)
-- =============================================================================
-- Generated from information_schema.{tables,columns,table_constraints,
-- key_column_usage,views} output run against the real param_store database
-- on 2026-12-15 (see the plan file / db/business-rules.md for the exact
-- queries used). Column types, defaults, nullability, PKs/FKs/uniques and the
-- view definition below are transcribed directly from that output.
--
-- Two things in here are NOT verified against production and exist only so
-- this file can double as the seed script for the local dev container
-- (docker-compose.dev.yml) -- do not treat them as fact:
--   1. steel_annealing.heat_hours / cool_hours: production
--      confirms these are STORED GENERATED columns, but information_schema
--      does not expose the generation expression, so the formulas below are
--      a best-effort reconstruction from the VBA's own display logic. Before
--      relying on exact values anywhere but this dev sandbox, run
--      `SHOW CREATE TABLE steel_annealing` against param_store and fix this
--      file (and the comment on the columns) to match.
--   2. No sample data is included on purpose (see db/business-rules.md):
--      real parameter values stay out of version control.
--
-- The `test` table (a 3646-row scratch/reconciliation table with Chinese
-- analysis-only columns) is deliberately NOT reproduced here -- it is out of
-- scope for this app (see the plan's "待確認事項" history).
--
-- Table order below is dependency order (referenced tables first) so this
-- file can be run top-to-bottom with foreign keys enabled throughout.
-- =============================================================================

-- Force the connection to utf8mb4 regardless of how this file is invoked
-- (docker-entrypoint-initdb.d connects with a plain `mysql` client, whose
-- character_set_client defaults to latin1; without this line the Chinese
-- DEFAULT literals below get mis-decoded and overflow their VARCHAR length,
-- e.g. prop_items.manage_quality fails with "Invalid default value").
SET NAMES utf8mb4;

-- ---------------------------------------------------------------------------
-- steel_grades / steel_compositions / steel_annealing
-- ---------------------------------------------------------------------------
CREATE TABLE steel_grades (
  id              INT UNSIGNED NOT NULL AUTO_INCREMENT,
  code            VARCHAR(10)  NULL,
  standard        VARCHAR(32)  NOT NULL,
  category        VARCHAR(32)  NOT NULL,
  subcategory     VARCHAR(32)  NULL,
  name            VARCHAR(64)  NOT NULL,
  short_name      VARCHAR(32)  NULL,
  other_elements  VARCHAR(100) NULL,
  density         DECIMAL(4,2) NULL COMMENT '比重 (g/cm³)',
  characteristics VARCHAR(255) NULL,
  remarks         VARCHAR(500) NULL,
  status          VARCHAR(16)  NOT NULL DEFAULT '使用中',
  created_by      VARCHAR(32)  NOT NULL DEFAULT 'excel匯入',
  updated_by      VARCHAR(32)  NOT NULL DEFAULT 'excel匯入',
  created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  version         INT UNSIGNED NOT NULL DEFAULT 1,
  PRIMARY KEY (id),
  UNIQUE KEY uk_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE steel_compositions (
  grade_id  INT UNSIGNED NOT NULL,
  element   VARCHAR(2)   NOT NULL,
  min_pct   DECIMAL(7,4) NULL,
  max_pct   DECIMAL(7,4) NULL,
  raw_text  VARCHAR(32)  NULL,
  PRIMARY KEY (grade_id, element),
  CONSTRAINT fk_comp_grade FOREIGN KEY (grade_id) REFERENCES steel_grades (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE steel_annealing (
  id           INT UNSIGNED NOT NULL AUTO_INCREMENT,
  grade_id     INT UNSIGNED NOT NULL,
  ac1_temp     SMALLINT NULL,
  anneal_type  VARCHAR(64) NULL,
  hold_temp    SMALLINT NOT NULL,
  hold_hours   DECIMAL(4,1) NULL,
  heat_rate    SMALLINT NOT NULL,
  -- see file header note (1): best-effort reconstruction, dev-only
  heat_hours   DECIMAL(5,1) GENERATED ALWAYS AS (ROUND((hold_temp - 550) / NULLIF(heat_rate, 0), 1)) STORED,
  cool_rate    SMALLINT NOT NULL,
  cool_to_temp SMALLINT NOT NULL,
  -- see file header note (1): best-effort reconstruction, dev-only
  cool_hours   DECIMAL(5,1) GENERATED ALWAYS AS (ROUND((hold_temp - cool_to_temp) / NULLIF(cool_rate, 0), 1)) STORED,
  -- Two hardness ranges, each in a unit of its own (db/business-rules.md §6.1).
  -- 熱處理: what annealing aims for
  heat_treat_hardness_min    DECIMAL(4,1) NULL COMMENT '熱處理硬度下限',
  heat_treat_hardness_max    DECIMAL(4,1) NULL COMMENT '熱處理硬度上限',
  heat_treat_hardness_center DECIMAL(4,0) GENERATED ALWAYS AS
    (ROUND((heat_treat_hardness_min + heat_treat_hardness_max) / 2, 0)) STORED COMMENT '熱處理硬度中心值（自動計算）',
  heat_treat_hardness_unit   VARCHAR(8) NULL COMMENT '熱處理硬度單位（HRB、HRC）',
  -- 成型加工
  forming_hardness_min       DECIMAL(4,1) NULL COMMENT '成型加工硬度下限',
  forming_hardness_max       DECIMAL(4,1) NULL COMMENT '成型加工硬度上限',
  forming_hardness_unit      VARCHAR(8) NULL COMMENT '成型加工硬度單位（HRB、HRC）',
  PRIMARY KEY (id),
  UNIQUE KEY uk_grade (grade_id),
  CONSTRAINT fk_anneal_grade FOREIGN KEY (grade_id) REFERENCES steel_grades (id),
  CONSTRAINT ck_heat_treat_hardness_order CHECK (heat_treat_hardness_min <= heat_treat_hardness_max),
  CONSTRAINT ck_forming_hardness_order CHECK (forming_hardness_min <= forming_hardness_max)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ---------------------------------------------------------------------------
-- tolerance_segments / tolerance_values
-- ---------------------------------------------------------------------------
CREATE TABLE tolerance_segments (
  id          INT UNSIGNED NOT NULL AUTO_INCREMENT,
  code        VARCHAR(16)  NOT NULL,
  shape       VARCHAR(16)  NOT NULL,
  shape_param VARCHAR(16)  NOT NULL,
  size_gt     DECIMAL(7,2) NOT NULL,
  size_le     DECIMAL(7,2) NOT NULL,
  created_by  VARCHAR(32)  NOT NULL DEFAULT 'excel匯入',
  updated_by  VARCHAR(32)  NOT NULL DEFAULT 'excel匯入',
  created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  version     INT UNSIGNED NOT NULL DEFAULT 1,
  PRIMARY KEY (id),
  UNIQUE KEY uk_code (code),
  UNIQUE KEY uk_segment (shape, shape_param, size_gt)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE tolerance_values (
  segment_id    INT UNSIGNED NOT NULL,
  process_state VARCHAR(16)  NOT NULL,
  tol_minus     DECIMAL(6,3) NOT NULL,
  tol_plus      DECIMAL(6,3) NOT NULL,
  PRIMARY KEY (segment_id, process_state),
  CONSTRAINT fk_tolerance_values_segment FOREIGN KEY (segment_id) REFERENCES tolerance_segments (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ---------------------------------------------------------------------------
-- anneal_preset_custom (grid_code = anneal_cus)
-- ---------------------------------------------------------------------------
CREATE TABLE anneal_preset_custom (
  customer_product VARCHAR(60)  NOT NULL COMMENT '客戶與產品',
  model_category   VARCHAR(60)  NOT NULL COMMENT '型號或類別',
  steel_grade      VARCHAR(60)  NOT NULL COMMENT '鋼種，可能含複值',
  size_min_mm      DECIMAL(6,2) NULL COMMENT '下界不含；NULL=單一尺寸點值',
  size_max_mm      DECIMAL(6,2) NOT NULL COMMENT '上界含；下界NULL時即為該尺寸',
  anneal_pass_no   SMALLINT     NOT NULL COMMENT '第幾次退火',
  soak_temp        DECIMAL(5,1) NOT NULL COMMENT '保溫溫度 C',
  soak_hours       DECIMAL(4,1) NOT NULL COMMENT '保溫時數 hr',
  hardness_min     DECIMAL(4,1) NOT NULL COMMENT '硬度下限',
  hardness_max     DECIMAL(4,1) NOT NULL COMMENT '硬度上限',
  hardness_target  DECIMAL(4,1) NULL COMMENT '硬度中心值',
  is_active        TINYINT(1)   NOT NULL DEFAULT 1,
  created_at       DATETIME(6)  NOT NULL COMMENT '建立時間（Asia/Taipei）',
  updated_at       DATETIME(6)  NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  updated_by       VARCHAR(32)  NOT NULL DEFAULT '',
  PRIMARY KEY (customer_product, model_category, steel_grade, size_max_mm, anneal_pass_no)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='客製退火預設參數';

-- ---------------------------------------------------------------------------
-- generic "preset_*" grids (console_grids/console_fields-driven)
-- ---------------------------------------------------------------------------
CREATE TABLE preset_bar_form (
  id                  INT UNSIGNED NOT NULL AUTO_INCREMENT,
  dia_min_mm          DECIMAL(8,2)  NOT NULL,
  dia_max_mm          DECIMAL(8,2)  NOT NULL,
  length_min_mm       DECIMAL(10,1) NULL,
  length_max_mm       DECIMAL(10,1) NULL,
  length_tol_minus_mm DECIMAL(8,2)  NULL,
  length_tol_plus_mm  DECIMAL(8,2)  NULL,
  chamfer_min_mm      DECIMAL(8,3)  NULL,
  chamfer_max_mm      DECIMAL(8,3)  NULL,
  straightness_max    DECIMAL(8,3)  NULL,
  twist_max           DECIMAL(8,3)  NULL,
  waviness_max        DECIMAL(8,3)  NULL,
  bundle_wt_min_kg    DECIMAL(10,2) NULL,
  bundle_wt_max_kg    DECIMAL(10,2) NULL,
  piece_wt_min_kg     DECIMAL(10,4) NULL,
  piece_wt_max_kg     DECIMAL(10,4) NULL,
  is_active           TINYINT(1) NOT NULL DEFAULT 1,
  created_at          DATETIME NULL,
  updated_at          DATETIME NULL,
  updated_by          VARCHAR(50) NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uk_preset_bar_form_dia (dia_min_mm, dia_max_mm)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE preset_coil_form (
  id             INT UNSIGNED NOT NULL AUTO_INCREMENT,
  dia_min_mm     DECIMAL(8,2) NOT NULL,
  dia_max_mm     DECIMAL(8,2) NOT NULL,
  coil_direction VARCHAR(16) NULL,
  weight_min_kg  DECIMAL(10,2) NULL,
  weight_max_kg  DECIMAL(10,2) NULL,
  inner_min_mm   DECIMAL(8,1) NULL,
  inner_max_mm   DECIMAL(8,1) NULL,
  outer_min_mm   DECIMAL(8,1) NULL,
  outer_max_mm   DECIMAL(8,1) NULL,
  height_min_mm  DECIMAL(8,1) NULL,
  height_max_mm  DECIMAL(8,1) NULL,
  is_active      TINYINT(1) NOT NULL DEFAULT 1,
  created_at     DATETIME NULL,
  updated_at     DATETIME NULL,
  updated_by     VARCHAR(50) NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uk_preset_coil_form_dia (dia_min_mm, dia_max_mm)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE preset_packing_methods (
  id          INT UNSIGNED NOT NULL AUTO_INCREMENT,
  code        VARCHAR(16) NOT NULL,
  method_name VARCHAR(64) NOT NULL,
  note        VARCHAR(255) NULL,
  is_active   TINYINT(1) NOT NULL DEFAULT 1,
  created_at  DATETIME NULL,
  updated_at  DATETIME NULL,
  updated_by  VARCHAR(50) NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uk_preset_packing_methods_code (code),
  UNIQUE KEY uk_preset_packing_methods_name (method_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE preset_basic_values (
  id            INT UNSIGNED NOT NULL AUTO_INCREMENT,
  category      VARCHAR(16) NOT NULL,
  param_name    VARCHAR(64) NOT NULL,
  default_value VARCHAR(64) NOT NULL,
  note          VARCHAR(255) NULL,
  is_active     TINYINT(1) NOT NULL DEFAULT 1,
  created_at    DATETIME NULL,
  updated_at    DATETIME NULL,
  updated_by    VARCHAR(50) NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uk_preset_basic_values_param (param_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE corner_radius (
  id         INT NOT NULL AUTO_INCREMENT,
  code       VARCHAR(20) NOT NULL COMMENT '代碼：形狀前綴＋R＋流水號，例如 EPR-01',
  shape      VARCHAR(20) NOT NULL COMMENT '奇正形類／偶正形類／長方形類／異形類',
  size_gt    DECIMAL(8,2) NOT NULL COMMENT '尺寸下界 mm（不含）',
  size_le    DECIMAL(8,2) NOT NULL COMMENT '尺寸上界 mm（含）',
  radius_mm  DECIMAL(6,3) NOT NULL COMMENT 'R 角大小 mm',
  remarks    VARCHAR(500) NULL,
  is_active  TINYINT(1) NOT NULL DEFAULT 1,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  updated_by VARCHAR(50) NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uk_corner_radius_code (code),
  UNIQUE KEY uk_corner_radius_seg (shape, size_gt, size_le)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='R 角大小（依形狀與尺寸段）';

-- ---------------------------------------------------------------------------
-- prop_items (樹狀, 性質項目維護／管理項目) / prop_item_links
-- ---------------------------------------------------------------------------
CREATE TABLE prop_items (
  id             INT UNSIGNED NOT NULL AUTO_INCREMENT,
  item_code      VARCHAR(16) NOT NULL,
  attr_code      CHAR(1) NULL,
  attr_name      VARCHAR(8) NOT NULL,
  body_class     VARCHAR(8) NULL,
  type_code      VARCHAR(4) NULL,
  type_name      VARCHAR(16) NOT NULL,
  level_no       TINYINT NOT NULL,
  level_kind     VARCHAR(16) NULL,
  item_name      VARCHAR(100) NOT NULL,
  parent_code    VARCHAR(16) NULL,
  path_text      VARCHAR(500) NULL,
  short_name     VARCHAR(16) NULL,
  manage_quality VARCHAR(2) NOT NULL DEFAULT '否',
  manage_default VARCHAR(2) NOT NULL DEFAULT '否',
  mgmt_level     VARCHAR(4) NULL,
  default_group  VARCHAR(32) NULL,
  note           VARCHAR(500) NULL,
  sort_order     INT NOT NULL DEFAULT 99999,
  source_row     INT NULL,
  is_active      TINYINT(1) NOT NULL DEFAULT 1,
  created_at     DATETIME NULL,
  updated_at     DATETIME NULL,
  updated_by     VARCHAR(50) NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uk_prop_items_code (item_code)
  -- NOTE: parent_code has NO foreign key in production either (confirmed via
  -- information_schema.table_constraints) -- tree integrity is enforced
  -- purely in application code (see GridEngine.TreeAddRow in the VBA source,
  -- to be ported). Don't "fix" this by adding a FK here.
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE prop_item_links (
  id           INT UNSIGNED NOT NULL AUTO_INCREMENT,
  item_code    VARCHAR(16) NOT NULL,
  module_code  VARCHAR(32) NOT NULL,
  source_table VARCHAR(64) NOT NULL,
  filter_sql   VARCHAR(500) NULL,
  sort_order   INT NOT NULL DEFAULT 0,
  PRIMARY KEY (id),
  CONSTRAINT fk_prop_item_links_item FOREIGN KEY (item_code) REFERENCES prop_items (item_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ---------------------------------------------------------------------------
-- console_modules / console_grids / console_fields: the metadata that
-- drives the menu and the generic grid engine (see db/business-rules.md)
-- ---------------------------------------------------------------------------
CREATE TABLE console_modules (
  module_code   VARCHAR(32) NOT NULL,
  module_name   VARCHAR(32) NOT NULL,
  sheet_name    VARCHAR(31) NULL,
  menu_group    VARCHAR(16) NULL,
  sort_order    INT NOT NULL DEFAULT 0,
  is_primary    TINYINT(1) NOT NULL DEFAULT 0,
  open_macro    VARCHAR(64) NULL,
  load_macro    VARCHAR(64) NULL,
  load_order    INT NOT NULL DEFAULT 0,
  install_macro VARCHAR(64) NULL,
  jump_macro    VARCHAR(64) NULL,
  jump_tables   VARCHAR(255) NULL,
  log_tables    VARCHAR(500) NULL,
  tab_color     VARCHAR(7) NULL,
  is_active     TINYINT(1) NOT NULL DEFAULT 1,
  updated_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (module_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE console_grids (
  grid_code        VARCHAR(32) NOT NULL,
  title            VARCHAR(64) NOT NULL,
  subtitle         VARCHAR(255) NULL,
  sheet_name       VARCHAR(31) NOT NULL,
  after_sheet      VARCHAR(31) NULL,
  table_name       VARCHAR(64) NOT NULL,
  from_clause      TEXT NULL,
  order_by         VARCHAR(255) NULL,
  key_format       VARCHAR(255) NULL,
  log_name         VARCHAR(32) NULL,
  focus_column     VARCHAR(64) NULL,
  after_save_macro VARCHAR(64) NULL,
  is_active        TINYINT(1) NOT NULL DEFAULT 1,
  updated_at       TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (grid_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE console_fields (
  id             INT UNSIGNED NOT NULL AUTO_INCREMENT,
  grid_code      VARCHAR(32) NOT NULL,
  column_name    VARCHAR(64) NOT NULL,
  label          VARCHAR(32) NOT NULL,
  data_type      CHAR(1) NOT NULL,
  edit_mode      VARCHAR(3) NOT NULL DEFAULT 'Y',
  is_required    TINYINT(1) NOT NULL DEFAULT 0,
  min_value      DECIMAL(14,4) NULL,
  max_value      DECIMAL(14,4) NULL,
  width          DECIMAL(5,1) NOT NULL DEFAULT 10.0,
  is_key         TINYINT(1) NOT NULL DEFAULT 0,
  select_expr    TEXT NULL,
  list_values    VARCHAR(500) NULL,
  order_group    VARCHAR(16) NULL,
  order_seq      INT NULL,
  group_required TINYINT(1) NOT NULL DEFAULT 0,
  sort_order     INT NOT NULL DEFAULT 0,
  is_active      TINYINT(1) NOT NULL DEFAULT 1,
  PRIMARY KEY (id),
  UNIQUE KEY uk_console_fields_col (grid_code, column_name),
  CONSTRAINT fk_console_fields_grid FOREIGN KEY (grid_code) REFERENCES console_grids (grid_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ---------------------------------------------------------------------------
-- change_log: shared modification history (both Excel and this app write here)
-- ---------------------------------------------------------------------------
CREATE TABLE change_log (
  id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  action_type VARCHAR(10) NOT NULL,
  db_name     VARCHAR(64) NULL,
  table_name  VARCHAR(64) NOT NULL,
  record_key  VARCHAR(255) NOT NULL,
  changed_by  VARCHAR(50) NOT NULL,
  change_note VARCHAR(500) NULL,
  changed_at  DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ---------------------------------------------------------------------------
-- v_param_overview: transcribed verbatim below from the production
-- information_schema.views.view_definition output, with only the escaped
-- quotes (\') turned back into plain quotes -- nothing about its logic is
-- reconstructed or guessed, unlike the two STORED GENERATED columns noted
-- in the file header above.
-- ---------------------------------------------------------------------------
CREATE VIEW v_param_overview AS
select concat(`s`.`code`,'|',`v`.`process_state`) AS `item_key`,'啟用' AS `status`,'尺寸公差' AS `category`,`v`.`process_state` AS `subcategory`,`s`.`shape` AS `target`,`s`.`shape_param` AS `item`,concat(trim(trailing '.' from trim(trailing '0' from `s`.`size_gt`)),' < 尺寸 ≤ ',trim(trailing '.' from trim(trailing '0' from `s`.`size_le`))) AS `range_text`,concat(if((`v`.`tol_minus` = 0),'0',concat('-',trim(trailing '.' from trim(trailing '0' from `v`.`tol_minus`)))),' / ',if((`v`.`tol_plus` = 0),'0',concat('+',trim(trailing '.' from trim(trailing '0' from `v`.`tol_plus`))))) AS `value_text`,'mm' AS `unit`,'tolerance_values' AS `source_table`,`s`.`id` AS `source_id`,field(`v`.`process_state`,'冷抽中間品','輕冷抽中間品','冷抽最終品') AS `sort_no`,`s`.`updated_by` AS `updated_by`,`s`.`updated_at` AS `updated_at` from (`param_store`.`tolerance_segments` `s` join `param_store`.`tolerance_values` `v` on((`v`.`segment_id` = `s`.`id`))) union all select `g`.`name` AS `name`,`g`.`status` AS `status`,'材質' AS `材質`,'化學成分' AS `化學成分`,`g`.`name` AS `name`,concat(`g`.`standard`,'｜',`g`.`category`) AS `CONCAT(g.standard, '｜', g.category)`,NULL AS `NULL`,group_concat(concat(`c`.`element`,' ',`c`.`raw_text`) order by (field(`c`.`element`,'C','Si','Mn','P','S','Cr','Mo','Ni','V') = 0) ASC,field(`c`.`element`,'C','Si','Mn','P','S','Cr','Mo','Ni','V') ASC,`c`.`element` ASC separator '，') AS `Name_exp_22`,'wt%' AS `wt%`,'steel_compositions' AS `steel_compositions`,`g`.`id` AS `id`,1 AS `1`,`g`.`updated_by` AS `updated_by`,`g`.`updated_at` AS `updated_at` from (`param_store`.`steel_grades` `g` join `param_store`.`steel_compositions` `c` on((`c`.`grade_id` = `g`.`id`))) group by `g`.`id` union all select `g`.`name` AS `name`,`g`.`status` AS `status`,'材質' AS `材質`,'退火條件' AS `退火條件`,`g`.`name` AS `name`,`a`.`anneal_type` AS `anneal_type`,NULL AS `NULL`,concat('保溫 ',`a`.`hold_temp`,'°C × ',trim(trailing '.' from trim(trailing '0' from `a`.`hold_hours`)),'h，升溫 ',`a`.`heat_rate`,'°C/h，爐冷 ',`a`.`cool_rate`,'°C/h 至 ',`a`.`cool_to_temp`,'°C') AS `Name_exp_36`,NULL AS `NULL`,'steel_annealing' AS `steel_annealing`,`g`.`id` AS `id`,2 AS `2`,`g`.`updated_by` AS `updated_by`,`g`.`updated_at` AS `updated_at` from (`param_store`.`steel_grades` `g` join `param_store`.`steel_annealing` `a` on((`a`.`grade_id` = `g`.`id`))) union all select `g`.`name` AS `name`,`g`.`status` AS `status`,'材質' AS `材質`,'退火後硬度' AS `退火後硬度`,`g`.`name` AS `name`,`a`.`heat_treat_hardness_unit` AS `heat_treat_hardness_unit`,NULL AS `NULL`,concat(trim(trailing '.' from trim(trailing '0' from `a`.`heat_treat_hardness_min`)),'–',trim(trailing '.' from trim(trailing '0' from `a`.`heat_treat_hardness_max`)),'（中心 ',`a`.`heat_treat_hardness_center`,'）') AS `Name_exp_50`,`a`.`heat_treat_hardness_unit` AS `heat_treat_hardness_unit`,'steel_annealing' AS `steel_annealing`,`g`.`id` AS `id`,3 AS `3`,`g`.`updated_by` AS `updated_by`,`g`.`updated_at` AS `updated_at` from (`param_store`.`steel_grades` `g` join `param_store`.`steel_annealing` `a` on((`a`.`grade_id` = `g`.`id`))) where ((`a`.`heat_treat_hardness_min` is not null) or (`a`.`heat_treat_hardness_max` is not null)) union all select (convert(concat(`p`.`customer_product`,'|',ifnull(`p`.`model_category`,''),'|',`p`.`steel_grade`,'|',(case when (`p`.`size_min_mm` is null) then ifnull(trim(trailing '.' from trim(trailing '0' from cast(`p`.`size_max_mm` as decimal(12,3)))),'—') when (`p`.`size_max_mm` is null) then ifnull(trim(trailing '.' from trim(trailing '0' from cast(`p`.`size_min_mm` as decimal(12,3)))),'—') else concat(ifnull(trim(trailing '.' from trim(trailing '0' from cast(`p`.`size_min_mm` as decimal(12,3)))),'—'),'~',ifnull(trim(trailing '.' from trim(trailing '0' from cast(`p`.`size_max_mm` as decimal(12,3)))),'—')) end),'|',`p`.`anneal_pass_no`) using utf8mb4) collate utf8mb4_0900_ai_ci) AS `Name_exp_57`,if((`p`.`is_active` = 1),'啟用','停用') AS `IF(p.is_active = 1, '啟用', '停用')`,'退火預設' AS `退火預設`,'客製退火條件' AS `客製退火條件`,(convert(concat(`p`.`customer_product`,'-',ifnull(`p`.`model_category`,'')) using utf8mb4) collate utf8mb4_0900_ai_ci) AS `Name_exp_61`,(convert(concat(`p`.`steel_grade`,'　',`p`.`anneal_pass_no`,'退') using utf8mb4) collate utf8mb4_0900_ai_ci) AS `Name_exp_62`,(convert(concat('尺寸 ',(case when (`p`.`size_min_mm` is null) then ifnull(trim(trailing '.' from trim(trailing '0' from cast(`p`.`size_max_mm` as decimal(12,3)))),'—') when (`p`.`size_max_mm` is null) then ifnull(trim(trailing '.' from trim(trailing '0' from cast(`p`.`size_min_mm` as decimal(12,3)))),'—') else concat(ifnull(trim(trailing '.' from trim(trailing '0' from cast(`p`.`size_min_mm` as decimal(12,3)))),'—'),'~',ifnull(trim(trailing '.' from trim(trailing '0' from cast(`p`.`size_max_mm` as decimal(12,3)))),'—')) end),' mm') using utf8mb4) collate utf8mb4_0900_ai_ci) AS `Name_exp_63`,(convert(concat(ifnull(`p`.`soak_temp`,'—'),'°C × ',ifnull(trim(trailing '.' from trim(trailing '0' from cast(`p`.`soak_hours` as decimal(12,3)))),'—'),'h；HRB ',ifnull(trim(trailing '.' from trim(trailing '0' from cast(`p`.`hardness_min` as decimal(12,3)))),'—'),'–',ifnull(trim(trailing '.' from trim(trailing '0' from cast(`p`.`hardness_max` as decimal(12,3)))),'—')) using utf8mb4) collate utf8mb4_0900_ai_ci) AS `Name_exp_64`,NULL AS `NULL`,'anneal_preset_custom' AS `anneal_preset_custom`,NULL AS `NULL`,2 AS `2`,(convert(nullif(`p`.`updated_by`,'') using utf8mb4) collate utf8mb4_0900_ai_ci) AS `Name_exp_69`,`p`.`updated_at` AS `updated_at` from `param_store`.`anneal_preset_custom` `p` order by `category`,`source_id`,`sort_no`;

