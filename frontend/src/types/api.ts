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
