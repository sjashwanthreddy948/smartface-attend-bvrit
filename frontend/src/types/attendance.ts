export type SessionStatus = 'Scheduled' | 'Active' | 'Closed'
export type AttendanceStatus = 'Present' | 'Pending' | 'Failed' | 'Excused' | 'Absent'

export interface SessionItem {
  id: string
  session_code: string
  title: string
  branch: string
  academic_year: string
  sections: string[]
  building_id: string
  building_name: string
  seminar_hall_id?: string | null
  seminar_hall_name?: string | null
  start_time: string
  end_time: string
  attendance_window_minutes?: number | null
  require_biometric: boolean
  status: SessionStatus
  present_count: number
  pending_count: number
  failed_count: number
  created_at: string
}

export interface StudentActiveSession {
  id: string
  session_code: string
  title: string
  branch: string
  academic_year: string
  sections: string[]
  building_id: string
  building_name: string
  seminar_hall_name?: string | null
  start_time: string
  end_time: string
  require_biometric: boolean
  my_attendance_status: AttendanceStatus | null
}

export interface AttendanceRecord {
  id: string
  session_id: string
  session_code: string
  session_title: string
  student_id: string
  roll_number: string
  student_name: string
  building_id: string
  building_name: string
  status: AttendanceStatus
  lat: number
  lng: number
  accuracy_meters: number | null
  inside_geofence: boolean
  biometric_status: string
  risk_score: number
  signals: string[]
  message: string
  timestamp: string
}
