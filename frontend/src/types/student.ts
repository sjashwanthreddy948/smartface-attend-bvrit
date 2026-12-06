export type EnrollmentStatus = 'Active' | 'Inactive' | 'Graduated' | 'Suspended'
export type FaceEnrollmentStatus =
  | 'Not enrolled'
  | 'Pending'
  | 'Completed'
  | 'Failed'
  | 'Needs re-enrollment'

export interface Student {
  id: string
  roll_number: string
  full_name: string
  college_email: string
  branch: string
  academic_year: string
  section: string
  enrollment_status: EnrollmentStatus
  photograph_ref: string | null
  face_enrollment_status: FaceEnrollmentStatus
  created_at: string
  updated_at: string
}

export interface ImportRowIssue {
  row_number: number
  roll_number: string | null
  issue_type: string
  message: string
}

export interface ImportPreviewRow {
  row_number: number
  roll_number: string
  full_name: string
  college_email: string
  branch: string
  academic_year: string
  section: string
  enrollment_status: string
  action: 'insert' | 'update'
}

export interface ImportPreviewResponse {
  preview_id: string
  filename: string
  total_rows: number
  valid_new_rows: number
  valid_update_rows: number
  error_rows: number
  disallowed_pii_columns: string[]
  issues: ImportRowIssue[]
  preview_rows: ImportPreviewRow[]
}

export interface ImportBatch {
  id: string
  filename: string
  inserted_count: number
  updated_count: number
  rolled_back: boolean
  imported_by_email: string
  created_at: string
  rolled_back_at: string | null
}

export interface DataQualityReport {
  total_students: number
  missing_info_count: number
  missing_photo_count: number
  missing_info_students: Student[]
  missing_photo_students: Student[]
}
