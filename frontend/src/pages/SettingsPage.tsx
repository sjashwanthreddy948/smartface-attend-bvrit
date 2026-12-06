import { useEffect, useState } from 'react'
import { Lock, MailCheck, MapPin, Radio, ShieldCheck } from 'lucide-react'
import { apiFetch } from '../lib/api'

interface SettingsData {
  app_name: string
  environment: string
  display_timezone: string
  email_otp_provider: string
  otp_expiry_minutes: number
  gps_target_accuracy_meters: number
  gps_max_acceptable_accuracy_meters: number
  biometric_policy: {
    provider: string
    requires_explicit_consent: boolean
    manual_alternative_enabled: boolean
    raw_selfie_retention: string
  }
  vedic_dev_integration: {
    status: string
    policy: string
  }
  indoor_proximity: {
    status: string
    note: string
  }
}

export function SettingsPage() {
  const [settings, setSettings] = useState<SettingsData | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    apiFetch<SettingsData>('/dashboard/settings')
      .then(setSettings)
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load settings.'))
  }, [])

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-lg font-bold text-slate-900">System &amp; Integration Settings</h2>
        <p className="text-xs text-slate-500">
          Environment-configured thresholds, privacy safeguards, and external integration readiness.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
          {error}
        </div>
      )}

      {settings && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-2 text-xs">
            <div className="flex items-center gap-2 font-semibold text-slate-900 text-sm">
              <MailCheck className="h-4 w-4 text-blue-600" />
              Institutional Email OTP Adapter
            </div>
            <p className="text-slate-600">
              Active Provider: <strong className="text-slate-900">{settings.email_otp_provider}</strong>
            </p>
            <p className="text-slate-600">OTP Expiry: {settings.otp_expiry_minutes} minutes</p>
            <p className="text-slate-500">
              Configure <code className="bg-slate-100 px-1 rounded">EMAIL_PROVIDER=smtp</code> and SMTP
              credentials in <code className="bg-slate-100 px-1 rounded">backend/.env</code> for production.
            </p>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-2 text-xs">
            <div className="flex items-center gap-2 font-semibold text-slate-900 text-sm">
              <MapPin className="h-4 w-4 text-emerald-600" />
              GPS &amp; Geofencing Thresholds
            </div>
            <p className="text-slate-600">
              Target Accuracy: <strong className="text-slate-900">≤ {settings.gps_target_accuracy_meters}m</strong>
            </p>
            <p className="text-slate-600">
              Max Acceptable Accuracy:{' '}
              <strong className="text-slate-900">≤ {settings.gps_max_acceptable_accuracy_meters}m</strong>
            </p>
            <p className="text-slate-500">
              Display Timezone: <strong className="text-slate-800">{settings.display_timezone}</strong> (UTC stored
              internally).
            </p>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-2 text-xs">
            <div className="flex items-center gap-2 font-semibold text-slate-900 text-sm">
              <ShieldCheck className="h-4 w-4 text-amber-600" />
              Biometric &amp; Privacy Policy
            </div>
            <p className="text-slate-600">
              Adapter: <strong className="text-slate-900">{settings.biometric_policy.provider}</strong>
            </p>
            <p className="text-slate-600">
              Explicit Student Consent Required:{' '}
              {settings.biometric_policy.requires_explicit_consent ? 'Yes' : 'No'}
            </p>
            <p className="text-slate-600">
              Manual Alternative Enabled:{' '}
              {settings.biometric_policy.manual_alternative_enabled ? 'Yes' : 'No'}
            </p>
            <p className="text-slate-500">{settings.biometric_policy.raw_selfie_retention}</p>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-2 text-xs">
            <div className="flex items-center gap-2 font-semibold text-slate-900 text-sm">
              <Lock className="h-4 w-4 text-slate-700" />
              Vedic.dev &amp; Indoor Hardware Readiness
            </div>
            <p className="text-slate-600">
              Vedic.dev Status: <strong className="text-slate-900">{settings.vedic_dev_integration.status}</strong>
            </p>
            <p className="text-slate-500">{settings.vedic_dev_integration.policy}</p>
            <div className="pt-1 flex items-center gap-1.5 text-slate-600">
              <Radio className="h-3.5 w-3.5 text-blue-600" />
              <span>
                Indoor Proximity ({settings.indoor_proximity.status}): {settings.indoor_proximity.note}
              </span>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

