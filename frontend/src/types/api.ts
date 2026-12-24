// Mirrors the backend's Pydantic response schemas (backend/app/schemas/*.py)
// field-for-field. Keep these two in sync by hand for now; nothing
// auto-generates one from the other yet.

export type UserRole = "viewer" | "editor" | "admin";

export interface CurrentUser {
  id: number;
  username: string;
  display_name: string;
  role: UserRole;
}

export interface ChangePasswordRequest {
  current_password: string;
  new_password: string;
}

// ---- why a save was refused (backend/app/services/save_errors.py) ----

export interface SaveIssue {
  /** Position in the list that was sent. */
  row: number;
  /** The cells it is about; empty when it is about the row as a whole. */
  columns: string[];
  message: string;
}

export interface SaveErrorDetail {
  // 422
  errors?: string[];
  // 409: someone else changed it first / there is one like it already /
  // another save was holding the lock
  reason?: "stale" | "duplicate" | "busy";
  message?: string;
  conflicts?: string[];
  duplicates?: string[];
  issues?: SaveIssue[];
}

export interface DashboardStats {
  total_grades: number;
  active_grades: number;
  tolerance_segments: number;
  changes_today: number;
  active_anneal_conditions: number;
}

export interface OverviewRow {
  item_key: string | null;
  status: string;
  category: string;
  subcategory: string;
  target: string | null;
  item: string | null;
  range_text: string | null;
  value_text: string | null;
  unit: string | null;
  source_table: string;
  source_id: number | null;
  updated_by: string | null;
  updated_at: string;
}

export interface OverviewPage {
  items: OverviewRow[];
  total: number;
  page: number;
  page_size: number;
}

export interface ChangeLogRow {
  id: number;
  action_type: string;
  table_name: string;
  record_key: string;
  changed_by: string;
  change_note: string | null;
  changed_at: string;
}

export interface ChangeLogPage {
  items: ChangeLogRow[];
  total: number;
  page: number;
  page_size: number;
}

export interface GridListItem {
  grid_code: string;
  title: string;
  subtitle: string | null;
  table_name: string;
}

// ---- 管理項目 (backend/app/schemas/prop_catalog.py) ----

// built: managed, with rows in use / empty: has a page, nothing in use on it /
// missing: managed, linked to nothing / broken: its link can't be counted /
// unmanaged: has data, but isn't marked as managed / none: nothing to manage
export type CatalogStatus = "built" | "empty" | "missing" | "broken" | "unmanaged" | "none";

export interface CatalogLink {
  source_table: string;
  /** Rows in use, and all rows; null when they could not be counted. */
  active: number | null;
  total: number | null;
  problem: string | null;
}

export interface CatalogItem {
  item_code: string;
  parent_code: string | null;
  level_no: number;
  attr_name: string;
  type_name: string;
  item_name: string;
  short_name: string | null;
  manages_quality: boolean;
  manages_default: boolean;
  mgmt_level: string | null;
  default_group: string | null;
  note: string | null;
  status: CatalogStatus;
  active: number;
  total: number;
  links: CatalogLink[];
}

// 'A' active toggle, 'I' integer, 'N' numeric, 'T' text, 'C' computed/read-only.
export type GridDataType = "A" | "I" | "N" | "T" | "C";
// 'Y' editable on existing rows, 'N' never, 'NEW' only while inserting.
export type GridEditMode = "Y" | "N" | "NEW";

export interface GridFieldSchema {
  column_name: string;
  label: string;
  data_type: GridDataType;
  edit_mode: GridEditMode;
  is_required: boolean;
  min_value: number | null;
  max_value: number | null;
  is_key: boolean;
  list_values: string[] | null;
  order_group: string | null;
  order_seq: number | null;
  group_required: boolean;
  /** Column width in Excel characters. */
  width: number | null;
  max_length: number | null;
  decimals: number | null;
}

export interface GridRange {
  low: string;
  high: string;
}

export interface GridSchemaResponse {
  grid_code: string;
  title: string;
  subtitle: string | null;
  fields: GridFieldSchema[];
  /** The columns that say which sizes a row is for: low < size <= high. */
  size_range: GridRange | null;
}

export type GridRowData = Record<string, string | number | null>;

export interface GridRowsResponse {
  grid_code: string;
  rows: GridRowData[];
}

export interface GridSaveRowPayload {
  is_new: boolean;
  values: GridRowData;
  snapshot?: GridRowData;
}

export interface GridSaveResult {
  inserted: number;
  updated: number;
  /** Saved, but worth a look. */
  warnings: string[];
}

export interface CompositionPayload {
  element: string;
  min_pct: number | null;
  max_pct: number | null;
  raw_text: string | null;
}

// Any of these may still be blank while the form is being filled in; the
// backend answers which required one is missing.
export interface AnnealingPayload {
  ac1_temp: number | null;
  anneal_type: string | null;
  hold_temp: number | null;
  hold_hours: number | null;
  heat_rate: number | null;
  cool_rate: number | null;
  cool_to_temp: number | null;
  hrb_min: number | null;
  hrb_max: number | null;
}

export interface AnnealingDetail extends AnnealingPayload {
  // STORED GENERATED in the database -- read-only, never sent back on save.
  heat_hours: number | null;
  cool_hours: number | null;
  hrb_center: number | null;
}

export interface SteelGradeListItem {
  id: number;
  code: string | null;
  standard: string;
  category: string;
  subcategory: string | null;
  name: string;
  short_name: string | null;
  status: string;
  updated_by: string;
  updated_at: string;
}

export interface SteelGradeDetail extends SteelGradeListItem {
  other_elements: string | null;
  characteristics: string | null;
  remarks: string | null;
  created_by: string;
  created_at: string;
  version: number;
  compositions: CompositionPayload[];
  annealing: AnnealingDetail | null;
}

export interface SteelGradeSaveRequest {
  code: string | null;
  standard: string;
  category: string;
  subcategory: string | null;
  name: string;
  short_name: string | null;
  other_elements: string | null;
  characteristics: string | null;
  remarks: string | null;
  status: string;
  version: number | null;
  compositions: CompositionPayload[];
  annealing: AnnealingPayload | null;
}

export interface SteelGradeSaveResult {
  id: number;
  version: number;
}

export interface ToleranceValuePayload {
  process_state: string;
  tol_minus: number;
  tol_plus: number;
}

export interface ToleranceSegmentListItem {
  id: number;
  code: string;
  shape: string;
  shape_param: string;
  size_gt: number;
  size_le: number;
  version: number;
  updated_by: string;
  updated_at: string;
  values: ToleranceValuePayload[];
}

export interface ToleranceValueInput {
  process_state: string;
  tol_minus: number | null;
  tol_plus: number | null;
}

export interface ToleranceSegmentSavePayload {
  id: number | null;
  version: number | null;
  code: string;
  shape: string;
  shape_param: string;
  size_gt: number | null;
  size_le: number | null;
  values: ToleranceValueInput[];
}

export interface ToleranceSegmentDelete {
  id: number;
  version: number;
  code: string;
}

export interface ToleranceSaveResult {
  inserted: number;
  updated: number;
  deleted: number;
}

// ---- 預設值查詢 (backend/app/schemas/resolve.py) ----

export interface ResolvedTolerance {
  shape: string;
  shape_param: string;
  /** The one it was looked up by. */
  size: number;
  /** Null when no segment of the group covers the size. */
  segment: ToleranceSegmentListItem | null;
  /** The sizes it does cover: ["0–80"]. */
  covers: string[];
}

export interface ResolvedGrade {
  id: number;
  name: string;
  standard: string;
  category: string;
  status: string;
  annealing: AnnealingDetail | null;
}

/** Rows that go together, none of which applies. */
export interface ResolvedGap {
  /** What they have in common, e.g. the shape. */
  group: string;
  covers: string[];
  /** How many would apply if they weren't switched off. */
  inactive: number;
}

export interface ResolvedTable {
  grid_code: string;
  title: string;
  fields: { column_name: string; label: string }[];
  rows: GridRowData[];
  gaps: ResolvedGap[];
}

export interface Resolution {
  tolerances: ResolvedTolerance[];
  grades: ResolvedGrade[];
  tables: ResolvedTable[];
}

export interface FurnaceGroupItem {
  source: string;
  label: string;
  temp: number;
  hours: number;
}

export interface FurnaceGroup {
  temp_min: number;
  temp_max: number;
  hours_min: number;
  hours_max: number;
  count: number;
  items: FurnaceGroupItem[];
}

export interface FurnaceGroupResponse {
  hour_tolerance: number;
  temp_tolerance: number;
  groups: FurnaceGroup[];
}

export interface StandardAnnealRow {
  grade_name: string;
  standard: string;
  category: string;
  /** Text, as the steel grade has it: "0.43-0.48". */
  carbon: string | null;
  anneal_type: string | null;
  hold_temp: number;
  hold_hours: number | null;
  heat_rate: number;
  heat_hours: number | null;
  cool_rate: number;
  cool_to_temp: number;
  cool_hours: number | null;
  hrb_min: number | null;
  hrb_max: number | null;
  hrb_center: number | null;
}

export interface CustomAnnealRow {
  customer_product: string;
  model_category: string;
  steel_grade: string;
  size_min_mm: number | null;
  size_max_mm: number;
  anneal_pass_no: number;
  soak_temp: number;
  soak_hours: number;
  hardness_min: number;
  hardness_max: number;
  hardness_target: number | null;
}

export interface AnnealReportResponse {
  standard: StandardAnnealRow[];
  custom: CustomAnnealRow[];
}

export interface AdminUserListItem {
  id: number;
  username: string;
  display_name: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
  last_login_at: string | null;
}

export interface AdminUserCreateRequest {
  username: string;
  password: string;
  display_name: string;
  role: UserRole;
}

export interface AdminUserUpdateRequest {
  display_name?: string;
  role?: UserRole;
  is_active?: boolean;
  password?: string;
}
