export type AppRole = 'admin' | 'manager' | 'employee';

// Per-employee, per-section access override — see Backend/utils/section_access.py.
// Keys/labels must match SECTIONS there exactly.
export type SectionKey =
  | 'dashboard' | 'timesheet' | 'history' | 'profile' | 'projects'
  | 'clients' | 'employees' | 'staffing' | 'invoices' | 'reports' | 'reviews';

export interface SectionAccess {
  section: SectionKey;
  label: string;
  can_view: boolean;
  can_edit: boolean;
  /** True when this field is a per-employee override, not the role default. */
  view_overridden: boolean;
  edit_overridden: boolean;
}

export interface SectionAccessPatch {
  section: SectionKey;
  can_view?: boolean | null;
  can_edit?: boolean | null;
}

// Admin-granted, 2-hour exception to the monthly time-entry close — see
// Backend/utils/time_entry_lock.py / routers/time_entry_lock_overrides.py.
export interface TimeEntryLockOverride {
  id: string;
  employee_id: string;
  granted_by: string;
  granted_at: string;
  expires_at: string;
  revoked_at: string | null;
  is_active: boolean;
}

// Admin-granted, open-ended permission for one employee to also log/edit/
// delete time entries for one specific other employee — see
// Backend/models/time_entry_delegates.py / routers/time_entry_delegates.py.
export interface TimeEntryDelegate {
  id: string;
  delegate_user_id: string;
  delegate_name: string;
  target_user_id: string;
  target_name: string;
  granted_by: string;
  granted_at: string;
  revoked_at: string | null;
  is_active: boolean;
}

export interface Employee {
  id: string;
  user_id: string;
  name: string;
  email: string;
  is_active: boolean;
  supervisor_id: string | null;
  title: string | null;
  department: string | null;
  business_unit: string | null;
  created_at: string;
  updated_at: string;
  // Personal Information
  first_name: string | null;
  last_name: string | null;
  date_of_birth: string | null;
  gender: string | null;
  personal_email: string | null;
  personal_phone: string | null;
  id_number: string | null;
  emergency_contact_name: string | null;
  emergency_contact_phone: string | null;
  // Location
  location: string | null;
  country: string | null;
  state: string | null;
  city: string | null;
  timezone: string | null;
  street_address: string | null;
  zip_code: string | null;
  work_mode: string | null;
  // Corporate
  corporate_phone: string | null;
  employee_code: string | null;
  employment_type: string | null;
  start_date: string | null;
  end_date: string | null;
  employment_status: string | null;
  billing_currency: string | null;
  notes: string | null;
  // Capacity baseline Staffing uses to convert an "hours per project" entry
  // into an allocation percentage — defaults to 40.
  max_weekly_hours: number;
  // Read-only — set via POST/DELETE /profile/signature (admins only).
  signature_url: string | null;
}

export interface SkillCatalog {
  id: string;
  name: string;
  category: string;
  created_at: string;
}

export interface EmployeeSkill {
  id: string;
  employee_id: string;
  skill_catalog_id: string | null;
  skill_name: string;
  category: string;
  proficiency_level: number; // 1=Beginner, 2=Intermediate, 3=Advanced, 4=Expert
  years_experience: number | null;
  certified: boolean;
  certificate_name: string | null;
  cert_expiry_date: string | null;
  notes: string | null;
  created_at: string;
}

export interface AnnouncementAttachment {
  id: string;
  announcement_id: string;
  file_name: string;
  file_url: string;
  file_size: number | null;
  created_at: string;
}

export interface Announcement {
  id: string;
  title: string;
  body: string | null;
  visibility: 'all' | 'locations' | 'roles' | 'pegasus_contractors';
  locations: string[];
  roles: AppRole[];
  posted_by: string;
  posted_by_name: string;
  created_at: string;
  attachments: AnnouncementAttachment[];
}

export interface SkillSearchResult {
  employee_id: string;
  employee_name: string;
  title: string | null;
  department: string | null;
  location: string | null;
  skill_id: string;
  skill_name: string;
  category: string;
  proficiency_level: number;
  years_experience: number | null;
  certified: boolean;
}

export interface Client {
  id: string;
  name: string;
  email: string | null;
  phone: string | null;
  is_active: boolean;
  manager_name: string | null;
  manager_email: string | null;
  manager_phone: string | null;
  client_code: string | null;
  client_number: string | null;
  salutation: string | null;
  first_name: string | null;
  middle_initial: string | null;
  last_name: string | null;
  job_title: string | null;
  main_phone: string | null;
  work_phone: string | null;
  mobile: string | null;
  main_email: string | null;
  street_address_1: string | null;
  street_address_2: string | null;
  city: string | null;
  state: string | null;
  zip: string | null;
  country: string | null;
  rep: string | null;
  payment_terms: string | null;
  team_member: string | null;
  notes: string | null;
  industry: string | null;
  website: string | null;
  tax_id: string | null;
  referral_source: string | null;
  referred_by: string | null;
  acquisition_date: string | null;
  contract_start_date: string | null;
  contract_end_date: string | null;
  billing_rate: number | null;
  billing_currency: string | null;
  billing_email: string | null;
  bank_name?: string | null;
  bank_aba?: string | null;
  bank_account_name?: string | null;
  bank_account_number?: string | null;
  created_at: string;
  // FreshSales CRM
  freshsales_id: number | null;
  crm_synced_at: string | null;
  crm_source: string | null;
}

export interface FreshSalesAccount {
  id: number;
  name: string;
  email: string | null;
  phone: string | null;
  website: string | null;
  city: string | null;
  country: string | null;
  industry: string | null;
}

export interface FreshSalesAccountsResponse {
  accounts: FreshSalesAccount[];
  total: number;
  error?: string;
}

export interface FreshSalesTestResponse {
  success: boolean;
  user?: string;
  domain?: string;
  error?: string;
}

export interface FreshSalesImportResponse {
  imported: number;
  updated: number;
  skipped: number;
  errors: { id: number; error: string }[];
}

export interface Project {
  id: string;
  client_id: string;
  name: string;
  description: string | null;
  is_active: boolean;
  is_internal: boolean;
  // Internal projects only: null = auto-assigned to everyone; a location
  // value restricts auto-assignment to employees at that location.
  location: string | null;
  project_code: string | null;
  area_category: string | null;
  business_unit: string | null;
  manager_id: string | null;
  manager_name: string | null;
  owner_id: string | null;
  owner_name: string | null;
  referral_id: string | null;
  referral_type: string | null;
  referral_value: number | null;
  status: string;
  start_date: string | null;
  end_date: string | null;
  created_at: string;
  owner_company: string;
  is_fixed_fee: boolean;
  fixed_fee_amount: number | null;
  fixed_fee_period: FixedFeePeriod;
  is_managed_services: boolean;
  managed_services_min_hours: number | null;
}

/** What a fixed-fee amount is per: one flat fee, a weekly rate or a monthly rate. */
export type FixedFeePeriod = 'project' | 'week' | 'month';

export const FIXED_FEE_PERIOD_LABELS: Record<FixedFeePeriod, string> = {
  project: 'Whole project',
  week: 'Per week',
  month: 'Per month',
};

export interface ProjectCategory {
  id: string;
  type: string;
  value: string;
  active: boolean;
}

export interface ProjectAssignment {
  id: string;
  user_id: string;
  employee_name: string;
  project_id: string;
  role_id: string | null;
  role_name: string | null;
  rate: number | null;
}

export type MinHoursBasis = 'week' | 'month' | 'period';
export const MIN_HOURS_BASIS_LABELS: Record<MinHoursBasis, string> = {
  week: 'Weekly', month: 'Monthly', period: 'Per period',
};

export interface ProjectRole {
  id: string;
  project_id: string;
  name: string;
  hourly_rate_usd: number;
  min_hours_enabled: boolean;
  min_hours: number | null;
  additional_hours_enabled: boolean;
  additional_hours_rate: number | null;
  /** Fixed-fee role: each person on it bills fixed_fee_amount per week / month / project instead of hours x rate. null = hourly. */
  fixed_fee_period?: FixedFeePeriod | null;
  fixed_fee_amount?: number | null;
  created_at: string;
}

// Id/name only, no rate — for non-admin consumers that just need to label a
// role (rates are Admin-only, see GET /project-roles/names).
export interface ProjectRoleName {
  id: string;
  project_id: string;
  name: string;
}

export interface ProjectExpense {
  id: string;
  project_id: string;
  user_id: string;
  employee_name?: string;
  date: string;
  category: string;
  amount_usd: number;
  description: string | null;
  // Set once this expense has been pulled into an invoice — null = still unbilled.
  invoice_id: string | null;
  created_at: string;
}

export type TimeEntryStatus = 'normal' | 'on_hold';

export interface TimeEntry {
  id: string;
  user_id: string;
  project_id: string;
  role_id: string | null;
  date: string;
  hours: number;
  billable: boolean;
  notes: string | null;
  status: TimeEntryStatus;
  // Where this hour was actually worked (US state, or "Colombia"/"Ecuador")
  // — null means "same as the employee's home location".
  location: string | null;
  created_at: string;
}

export interface EmployeeProject {
  id: string;
  user_id: string;
  project_id: string;
  role_id: string | null;
  allocation_percentage: number | null;
  // Optional window scoping just this assignment — independent of the
  // project's own start_date/end_date.
  start_date: string | null;
  end_date: string | null;
  assigned_at: string;
  assigned_by: string | null;
  is_active: boolean;
}

export interface EmployeeProjectWithDetails extends EmployeeProject {
  project_name: string;
  client_name: string;
  client_id: string;
}

export interface StaffingAssignment {
  id: string;
  user_id: string;
  employee_name: string;
  project_id: string;
  project_name: string;
  project_is_active: boolean;
  project_is_internal: boolean;
  client_id: string;
  client_name: string;
  role_id: string | null;
  role_name: string | null;
  allocation_percentage: number | null;
  // This assignment's own window — never affects the project.
  start_date: string | null;
  end_date: string | null;
  // The project's own (separate) dates, for context / editing them directly.
  project_start_date: string | null;
  project_end_date: string | null;
  assigned_at: string;
  is_active: boolean;
}

export interface UserRole {
  id: string;
  user_id: string;
  role: AppRole;
}

export type InvoiceStatus = 'draft' | 'sent' | 'paid' | 'cancelled' | 'voided';

export interface Invoice {
  id: string;
  project_id: string;
  status: InvoiceStatus;
  subtotal: number;
  discount: number;
  total: number;
  cap_amount: number | null;
  fixed_fee_amount: number | null;
  /** Set on invoices created as a fixed fee; null on Managed Services and older invoices. */
  fixed_fee_period?: FixedFeePeriod | null;
  /** The per-week / per-month rate; fixed_fee_amount is the total for the period. */
  fixed_fee_unit_amount?: number | null;
  managed_services_min_hours: number | null;
  notes: string | null;
  invoice_number: string | null;
  issue_date: string | null;
  due_date: string | null;
  period_start?: string | null;
  period_end?: string | null;
  signatory_name?: string | null;
  signatory_title?: string | null;
  signatory_employee_id?: string | null;
  owner_company: string;
  bill_to_contact?: string | null;
  bill_to_title?: string | null;
  bill_to_company?: string | null;
  bill_to_street_address_1?: string | null;
  bill_to_street_address_2?: string | null;
  bill_to_city?: string | null;
  bill_to_state?: string | null;
  bill_to_zip?: string | null;
  bank_name?: string | null;
  bank_aba?: string | null;
  bank_account_name?: string | null;
  bank_account_number?: string | null;
  hide_discount_column?: boolean;
  hide_time_detail_page?: boolean;
  created_at: string;
  updated_at: string;
}

export interface InvoiceExpense {
  id: string;
  invoice_id: string;
  date: string;
  professional: string | null;
  vendor: string | null;
  description: string | null;
  category: string;
  amount_usd: number;
  payment_source: string | null;
  receipt_attached: boolean;
  notes: string | null;
  created_at: string;
}

export interface InvoiceEditLine {
  id: string;
  user_id: string;
  employee_name: string;
  title: string | null;
  role: string | null;
  role_id?: string | null;
  // Current rate on the project's role, when this line has one — 0 means the
  // role has no rate assigned yet, so fixing it here also updates the project.
  project_role_rate?: number | null;
  hours: number;
  hourly_rate: number;
  discount_type: 'amount' | 'percent' | null;
  discount_value: number;
  amount: number;
  original_hours?: number;
  /** Set on fixed-fee lines: amount is the fee itself (hourly_rate is 0), fee_unit_amount the per-period rate. */
  fee_period?: FixedFeePeriod | null;
  fee_unit_amount?: number | null;
}

export interface InvoiceTimeDetailRow {
  line_id: string;
  week_start: string;
  user_id: string;
  employee_name: string;
  title: string | null;
  hourly_rate: number;
  hours: number;
  subtotal: number;
  discount_type: 'amount' | 'percent';
  discount_value: number;
  discount: number;
  total: number;
}

export interface InvoiceManagedServices {
  roles: {
    role_id: string; role_name: string; hourly_rate: number; min_hours: number | null;
    package_amount: number; worked_hours: number; hours_over_min: number;
    additional_rate: number | null; additional_amount: number;
  }[];
  package_total: number;
  additional_total: number;
  additional_fees: { label: string; quantity: number; unit_price: number; total: number }[];
}

export interface InvoiceEditData {
  invoice: Invoice;
  client: {
    id: string; name: string; email: string | null; phone: string | null;
    manager_name?: string | null; job_title?: string | null;
    street_address_1?: string | null; street_address_2?: string | null;
    city?: string | null; state?: string | null; zip?: string | null;
    bank_name?: string | null; bank_aba?: string | null;
    bank_account_name?: string | null; bank_account_number?: string | null;
  } | null;
  project: {
    id: string; name: string; client_id: string;
    is_fixed_fee?: boolean;
    is_managed_services?: boolean;
    managed_services_min_hours?: number | null;
  } | null;
  lines: InvoiceEditLine[];
  expenses: InvoiceExpense[];
  time_detail?: InvoiceTimeDetailRow[];
  managed_services?: InvoiceManagedServices | null;
}

export interface InvoiceLinePatch {
  id: string;
  hours?: number;
  rate_snapshot?: number;
  discount_type?: 'amount' | 'percent' | null;
  discount_value?: number;
  /** Only honoured on fixed-fee lines. */
  amount?: number;
  /** Reassigns which ProjectRole this line was billed at. */
  role_id?: string;
}

export interface TimeDetailWeekPatch {
  line_id: string;
  week_start: string;
  hours: number;
  discount_type: 'amount' | 'percent';
  discount_value: number;
}

export interface InvoiceExpensePatch {
  id: string | null;
  invoice_id?: string;
  date?: string;
  professional?: string | null;
  vendor?: string | null;
  description?: string | null;
  category?: string;
  amount_usd?: number;
  payment_source?: string | null;
  receipt_attached?: boolean;
  notes?: string | null;
}

export interface OnHoldEntryPatch {
  line_id: string;
  employee_name: string;
  original_hours: number;
  billed_hours: number;
  rate: number;
  has_on_hold: boolean;
  reason?: string | null;
}

export interface InvoicePatch {
  status?: string;
  cap_amount?: number | null;
  fixed_fee_amount?: number | null;
  invoice_number?: string | null;
  issue_date?: string | null;
  due_date?: string | null;
  period_start?: string | null;
  period_end?: string | null;
  notes?: string | null;
  signatory_name?: string | null;
  signatory_title?: string | null;
  signatory_employee_id?: string | null;
  owner_company?: string | null;
  bill_to_contact?: string | null;
  bill_to_title?: string | null;
  bill_to_company?: string | null;
  bill_to_street_address_1?: string | null;
  bill_to_street_address_2?: string | null;
  bill_to_city?: string | null;
  bill_to_state?: string | null;
  bill_to_zip?: string | null;
  bank_name?: string | null;
  bank_aba?: string | null;
  bank_account_name?: string | null;
  bank_account_number?: string | null;
  hide_discount_column?: boolean;
  hide_time_detail_page?: boolean;
  lines?: InvoiceLinePatch[];
  expenses?: InvoiceExpensePatch[];
  on_hold_entries?: OnHoldEntryPatch[];
  time_detail_weeks?: TimeDetailWeekPatch[];
}

export interface InvoiceHoursOnHold {
  id: string;
  invoice_id: string;
  line_id: string;
  employee_name: string;
  original_hours: number;
  billed_hours: number;
  on_hold_hours: number;
  rate: number;
  on_hold_amount: number;
  reason: string | null;
  created_at: string;
  updated_at: string;
}

export interface InvoiceManualLine {
  id: string;
  invoice_id: string;
  person_name: string;
  hours: number;
  rate_usd: number;
  description: string | null;
  line_total: number;
  created_at: string;
}

export interface InvoiceFee {
  id: string;
  invoice_id: string;
  label: string;
  quantity: number;
  unit_price_usd: number;
  description: string | null;
  fee_total: number;
  created_at: string;
}

export interface InvoiceFeeAttachment {
  id: string;
  fee_id: string;
  file_name: string;
  file_url: string;
  file_size: number | null;
  created_at: string;
}

export interface InvoiceLine {
  id: string;
  invoice_id: string;
  user_id: string;
  employee_name: string;
  role_name: string | null;
  role_id?: string | null;
  hours: number;
  rate_snapshot: number;
  amount: number;
  discount_type: string | null;
  discount_value: number;
  fee_period?: FixedFeePeriod | null;
  fee_unit_amount?: number | null;
  created_at: string;
}

export type PtoCategory = 'vacation' | 'sick' | 'holiday' | 'other';
export type PtoStatus = 'pending' | 'approved' | 'rejected' | 'cancelled';

export interface PtoRequest {
  id: string;
  user_id: string;
  employee_name: string;
  category: PtoCategory;
  start_date: string;
  end_date: string;
  hours: number;
  notes: string | null;
  status: PtoStatus;
  approver_id: string | null;
  approver_name: string | null;
  reviewed_by: string | null;
  reviewer_name: string | null;
  reviewed_at: string | null;
  review_notes: string | null;
  created_at: string;
}

export interface PtoRequestAttachment {
  id: string;
  pto_request_id: string;
  file_name: string;
  file_url: string;
  file_size: number | null;
  uploaded_by: string | null;
  uploaded_by_name: string | null;
  created_at: string;
}

export interface Notification {
  id: string;
  user_id: string;
  type: string;
  title: string;
  message: string | null;
  link: string | null;
  is_read: boolean;
  created_at: string;
}

export interface AssignableEmployeeSkill {
  name: string;
  category: string;
  level: number;
  level_label: string;
  years: number | null;
}

export interface AssignableEmployee {
  id: string;
  name: string;
  title: string | null;
  skills: AssignableEmployeeSkill[];
  match_score: number;
  matched_skills: string[];
  missing_skills: string[];
  already_assigned: boolean;
  suggested_role: string | null;
}

export interface ProjectRequiredSkill {
  id: string;
  project_id: string;
  skill_id: string;
  skill_name: string;
  skill_category: string;
  min_level: number;
  min_level_label: string;
  created_at: string;
}

export interface SkillCoverage {
  skill_id: string;
  skill_name: string;
  skill_category: string;
  min_level: number;
  min_level_label: string;
  coverage_status: 'covered' | 'partial' | 'missing';
  covered_by_names: string[];
}

export interface EmployeeInternalCost {
  id: string;
  employee_id: string;
  cost_type: string;
  internal_hourly: number | null;
  monthly_salary: number | null;
  currency: string;
  reference_billing_rate: number | null;
  effective_from: string | null;
  effective_to: string | null;
  internal_notes: string | null;
  created_by: string | null;
  updated_by: string | null;
  created_at: string;
  updated_at: string;
}

export interface InvoiceTimeEntry {
  id: string;
  invoice_id: string;
  time_entry_id: string;
  created_at: string;
}

// ---------- Performance reviews ----------
// Fixed Impact Point review format — the template (criteria/sub-criteria) is
// served by GET /performance-reviews/template; see
// Backend/services/performance_reviews.py.

export type PerformanceReviewStatus = 'self_assessment' | 'in_review' | 'completed';

/** The two evaluations of every review: the employee's self-assessment, and
 * the Manager Review — ONE shared evaluation every assigned reviewer edits,
 * and the official one. */
export type EvaluationKey = 'self' | 'manager';

export interface ReviewEvaluation {
  /** False while the caller may not see it yet — scores come back empty. */
  visible: boolean;
  scores: Record<string, ReviewScore>;
  criteria_averages: { key: string; label: string; average: number | null }[];
  overall_average: number | null;
  /** Only populated for "self" — one free-text comment per criterion,
   * replacing per-item scores (the self evaluation no longer scores anything). */
  section_comments?: Record<string, string> | null;
}

/** The shared Manager Review — the official evaluation. */
export interface ManagerEvaluation extends ReviewEvaluation {
  strengths_notes: string | null;
  improvement_notes: string | null;
  development_notes: string | null;
  notes: string | null;
}

export interface ReviewReviewer {
  reviewer_id: string;
  reviewer_name: string | null;
}

export interface ReviewScore {
  score: number | null;
  notes: string | null;
}

export interface ReviewCriterion {
  key: string;
  label: string;
  short_label: string;
  sub_criteria: { key: string; label: string }[];
}

export interface ReviewTemplate {
  /** Evaluation format key this template belongs to (e.g. "standard"). */
  format: string;
  format_label: string;
  score_min: number;
  score_max: number;
  criteria: ReviewCriterion[];
}

export interface PerformanceReview {
  id: string;
  project_id: string;
  project_name: string;
  client_name: string | null;
  employee_id: string;
  employee_name: string;
  /** Who may edit the shared Manager Review. */
  reviewers: ReviewReviewer[];
  review_date: string;
  /** Deadline for the SELF stage only — null means no deadline. The Manager
   * Review stage never has one. */
  self_due_date: string | null;
  /** True once self_due_date has passed and it still hasn't been submitted —
   * the employee can no longer edit/submit it (Admin/Manager always can). */
  self_locked: boolean;
  /** Which evaluation format (template) this review uses — e.g. "standard"
   * or "seniors_managers" (see useEvaluationFormats / useReviewTemplate). */
  evaluation_format: string;
  evaluation_format_label?: string | null;
  period_start: string | null;
  period_end: string | null;
  duration_hours: number | null;
  project_description: string | null;
  employee_role: string | null;
  self_strengths: string | null;
  self_improvement: string | null;
  self_development: string | null;
  evaluations: {
    self: ReviewEvaluation;
    manager: ManagerEvaluation;
  };
  /** Official score = the Manager Review's overall average. */
  overall_average: number | null;
  status: PerformanceReviewStatus;
  self_submitted_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export type PerformanceReviewPatch = Partial<Pick<PerformanceReview,
  | 'review_date' | 'self_due_date' | 'evaluation_format' | 'period_start' | 'period_end' | 'duration_hours'
  | 'project_description' | 'employee_role'
  | 'self_strengths' | 'self_improvement' | 'self_development'>> & {
  reviewer_ids?: string[];
  self_section_comments?: Record<string, string>;
  /** Only the changed items — merged into the stored Manager Review server-side. */
  manager_scores?: Record<string, ReviewScore>;
  manager_notes?: string | null;
  manager_strengths_notes?: string | null;
  manager_improvement_notes?: string | null;
  manager_development_notes?: string | null;
};

export interface ReviewProject {
  id: string;
  name: string;
  project_code: string | null;
  client_name: string | null;
  is_internal: boolean;
  manager_id: string | null;
  manager_name: string | null;
  is_active: boolean;
  status: string;
  performance_review_enabled: boolean;
  team_size: number;
  reviews_total: number;
  reviews_self_assessment: number;
  reviews_in_review: number;
  reviews_completed: number;
}

export interface ReviewTeamMember {
  employee_id: string;
  name: string;
  title: string | null;
  role_name: string | null;
  is_assigned: boolean;
  is_active: boolean;
  logged_hours: number;
  reviews: {
    id: string;
    status: PerformanceReviewStatus;
    review_date: string;
    reviewer_ids: string[];
    reviewer_names: string[];
    overall_average: number | null;
  }[];
}

export interface AnalyticsEvaluationScores {
  criteria: Record<string, number | null>;
  overall: number | null;
  items: Record<string, number>;
}

export interface AnalyticsReview {
  id: string;
  employee_id: string;
  employee_name: string;
  project_id: string;
  project_name: string;
  client_name: string | null;
  reviewer_names: string[];
  review_date: string;
  duration_hours: number | null;
  evaluation_format: string;
  self: AnalyticsEvaluationScores;
  /** The shared Manager Review — the official evaluation. */
  manager: AnalyticsEvaluationScores;
}

export interface ReviewAnalytics {
  years: number[];
  year: number | null;
  reviews: AnalyticsReview[];
}

// ---------- Reports › Performance tab (GET /reports/employee-performance) ----------

export interface PerformanceMonth {
  key: string;        // "YYYY-MM"
  label: string;      // "Nov 2025"
  complete: boolean;  // finished month — only these count toward averages/capacity
  workdays: number;
}

export interface EmployeeReviewScore {
  id: string;
  project_id: string;
  project_name: string;
  client_name: string | null;
  review_date: string;
  hours_in_window: number;
  self: number | null;
  manager: number | null;
  joint: number | null;
}

export interface EmployeePerformanceRow {
  employee_id: string;
  name: string;
  title: string | null;
  location: string | null;
  is_active: boolean;
  max_weekly_hours: number;
  monthly: Record<string, { total: number; billable: number }>;
  total_hours: number;
  billable_hours: number;
  avg_monthly_hours: number | null;
  billable_pct: number | null;
  utilization_pct: number | null;
  projects_count: number;
  pto_hours: number;
  reviews: EmployeeReviewScore[];
  reviews_count: number;
  /** Mean of the joint overall averages of reviews completed in the window. */
  review_score: number | null;
  self_manager_gap: number | null;
  open_reviews: number;
}

export interface ProjectReviewScore {
  project_id: string;
  name: string;
  client_name: string | null;
  reviews_count: number;
  employees_reviewed: number;
  joint_avg: number | null;
  self_avg: number | null;
  manager_avg: number | null;
  hours_in_window: number;
}

export interface EmployeePerformanceReport {
  start: string;
  end: string;
  months: PerformanceMonth[];
  employees: EmployeePerformanceRow[];
  projects: ProjectReviewScore[];
}

// ── Project hours migration (move a specific person's hours off a project
// they were wrongly logging/staffed on, onto the correct one) ──────────────

export interface ProjectRosterMember {
  user_id: string;
  name: string;
  logged_hours: number;
  is_assigned: boolean;
}

export interface MigratedEmployee {
  user_id: string;
  name: string;
  entries_moved: number;
  entries_discarded: number;
  invoice_protected_duplicates: number;
  assignment_copied: boolean;
  assignment_skipped_reason: string | null;
}

export interface MigrationPlan {
  source_project_id: string;
  source_project_name: string;
  target_project_id: string;
  target_project_name: string;
  roles_created: string[];
  roles_reused: string[];
  employees: MigratedEmployee[];
  warnings: string[];
}
