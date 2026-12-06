-- ============================================================================
-- SmartFace Attend – BVRIT | Row Level Security (RLS) Policies
-- Migration: 002_rls_policies.sql
-- ============================================================================

-- Enable RLS on all protected tables
ALTER TABLE public.branches ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.academic_years ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.sections ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.hod_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.students ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.student_face_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.buildings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.geofence_zones ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.attendance_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.qr_challenges ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.attendance_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.attendance_checkpoints ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.verification_attempts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.system_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.notification_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.smartface_docs ENABLE ROW LEVEL SECURITY;

-- Helper: check if current Supabase Auth JWT belongs to an HOD user
CREATE OR REPLACE FUNCTION public.is_hod()
RETURNS BOOLEAN AS $$
  SELECT EXISTS (
    SELECT 1 FROM public.users
    WHERE auth_uid = auth.uid() AND role = 'hod' AND is_active = TRUE
  );
$$ LANGUAGE sql STABLE SECURITY DEFINER;

-- 1. Students: a student can ONLY read their own row; HOD can read all students.
DROP POLICY IF EXISTS "students_select_own_or_hod" ON public.students;
CREATE POLICY "students_select_own_or_hod" ON public.students
  FOR SELECT
  USING (auth_uid = auth.uid() OR public.is_hod());

-- 2. Face profiles: restricted to HOD or backend service_role; student sees only own enrollment status.
DROP POLICY IF EXISTS "face_profiles_select_own_or_hod" ON public.student_face_profiles;
CREATE POLICY "face_profiles_select_own_or_hod" ON public.student_face_profiles
  FOR SELECT
  USING (
    public.is_hod()
    OR EXISTS (
      SELECT 1 FROM public.students s
      WHERE s.id = student_face_profiles.student_id AND s.auth_uid = auth.uid()
    )
  );

-- 3. Attendance records & checkpoints: students can ONLY read their own; NO direct client INSERT/UPDATE/DELETE.
DROP POLICY IF EXISTS "attendance_select_own_or_hod" ON public.attendance_records;
CREATE POLICY "attendance_select_own_or_hod" ON public.attendance_records
  FOR SELECT
  USING (
    public.is_hod()
    OR EXISTS (
      SELECT 1 FROM public.students s
      WHERE s.id = attendance_records.student_id AND s.auth_uid = auth.uid()
    )
  );

DROP POLICY IF EXISTS "checkpoints_select_own_or_hod" ON public.attendance_checkpoints;
CREATE POLICY "checkpoints_select_own_or_hod" ON public.attendance_checkpoints
  FOR SELECT
  USING (
    public.is_hod()
    OR EXISTS (
      SELECT 1 FROM public.students s
      WHERE s.id = attendance_checkpoints.student_id AND s.auth_uid = auth.uid()
    )
  );

-- 4. Active sessions & enabled buildings: authenticated users can read.
DROP POLICY IF EXISTS "buildings_select_authenticated" ON public.buildings;
CREATE POLICY "buildings_select_authenticated" ON public.buildings
  FOR SELECT
  USING (auth.role() = 'authenticated' OR public.is_hod());

DROP POLICY IF EXISTS "sessions_select_authenticated" ON public.attendance_sessions;
CREATE POLICY "sessions_select_authenticated" ON public.attendance_sessions
  FOR SELECT
  USING (auth.role() = 'authenticated' OR public.is_hod());

-- 5. Audit logs, verification attempts, notification logs: HOD read-only; no client modifications.
DROP POLICY IF EXISTS "audit_logs_select_hod_only" ON public.audit_logs;
CREATE POLICY "audit_logs_select_hod_only" ON public.audit_logs
  FOR SELECT
  USING (public.is_hod());

DROP POLICY IF EXISTS "verification_attempts_select_hod_only" ON public.verification_attempts;
CREATE POLICY "verification_attempts_select_hod_only" ON public.verification_attempts
  FOR SELECT
  USING (public.is_hod());

-- Note: Backend service_role / postgres connection bypasses RLS cleanly for server-enforced writes.
