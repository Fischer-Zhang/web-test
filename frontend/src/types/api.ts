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
