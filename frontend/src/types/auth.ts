export type UserRole = 'hod' | 'student' | 'faculty' | 'admin'

export interface User {
  id: string
  email: string
  full_name: string
  role: UserRole
  branch?: string | null
  is_active: boolean
  created_at: string
}

export interface LoginResponse {
  access_token: string
  token_type: string
  user: User
}

export interface StudentEmailValidationResponse {
  valid_format: boolean
  roll_number: string | null
  domain_allowed: boolean
  registered: boolean
  message: string
  email_provider_configured: boolean
}

export interface StudentOtpRequestResponse {
  sent: boolean
  provider: string
  roll_number: string
  expires_in_seconds: number
  message: string
  dev_otp_preview?: string | null
}
