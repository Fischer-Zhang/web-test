// Mirrors the backend's Pydantic response schemas (backend/app/schemas/*.py)
// field-for-field. Keep these two in sync by hand for now; nothing
// auto-generates one from the other yet.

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
}

export interface GridSchemaResponse {
  grid_code: string;
  title: string;
  subtitle: string | null;
  fields: GridFieldSchema[];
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
}

export interface GridErrorDetail {
  errors?: string[];
  conflicts?: string[];
  duplicates?: string[];
}

export interface CompositionPayload {
  element: string;
  min_pct: number | null;
  max_pct: number | null;
  raw_text: string | null;
}

export interface AnnealingPayload {
  ac1_temp: number | null;
  anneal_type: string | null;
  hold_temp: number;
  hold_hours: number | null;
  heat_rate: number;
  cool_rate: number;
  cool_to_temp: number;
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

export interface SteelGradeErrorDetail {
  errors?: string[];
  message?: string;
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

export interface ToleranceSegmentSavePayload {
  id: number | null;
  version: number | null;
  code: string;
  shape: string;
  shape_param: string;
  size_gt: number;
  size_le: number;
  values: ToleranceValuePayload[];
}

export interface ToleranceSaveResult {
  inserted: number;
  updated: number;
}

export interface ToleranceErrorDetail {
  errors?: string[];
  conflicts?: string[];
  duplicates?: string[];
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

export type AppUserRole = "viewer" | "editor" | "admin";

export interface AdminUserListItem {
  id: number;
  username: string;
  display_name: string;
  role: AppUserRole;
  is_active: boolean;
  created_at: string;
  last_login_at: string | null;
}

export interface AdminUserCreateRequest {
  username: string;
  password: string;
  display_name: string;
  role: AppUserRole;
}

export interface AdminUserUpdateRequest {
  display_name?: string;
  role?: AppUserRole;
  is_active?: boolean;
  password?: string;
}

export interface AdminUserErrorDetail {
  errors?: string[];
}
