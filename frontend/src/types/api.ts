// What every function of the site shares: accounts, and why a save was refused.
// Mirrors the backend's Pydantic response schemas (backend/app/schemas/*.py)
// field-for-field. Keep these two in sync by hand for now; nothing
// auto-generates one from the other yet. Each function's own types are in its
// folder (features/<key>/types.ts).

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
