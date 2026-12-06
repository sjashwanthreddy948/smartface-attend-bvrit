import React, { useState } from 'react'
import { Crosshair, LocateFixed, MapPin, ShieldAlert, CheckCircle2 } from 'lucide-react'
import { apiFetch } from '../../lib/api'
import type { CoordinateTestResult } from '../../types/geofence'

interface CoordinateTesterProps {
  lat: string
  lng: string
  accuracy: string
  pickMode: boolean
  onLatChange: (v: string) => void
  onLngChange: (v: string) => void
  onAccuracyChange: (v: string) => void
  onTogglePickMode: () => void
  onTestCompleted: (lat: number, lng: number, accuracy: number | null) => void
}

export function CoordinateTester({
  lat,
  lng,
  accuracy,
  pickMode,
  onLatChange,
  onLngChange,
  onAccuracyChange,
  onTogglePickMode,
  onTestCompleted,
}: CoordinateTesterProps) {
  const [onlyEnabled, setOnlyEnabled] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<CoordinateTestResult | null>(null)

  const runTest = async (e?: React.FormEvent) => {
    if (e) e.preventDefault()
    setError(null)
    const parsedLat = Number(lat)
    const parsedLng = Number(lng)
    const parsedAcc = accuracy.trim() ? Number(accuracy) : null

    if (Number.isNaN(parsedLat) || Number.isNaN(parsedLng)) {
      setError('Enter valid numeric latitude and longitude.')
      return
    }

    setLoading(true)
    try {
      const res = await apiFetch<CoordinateTestResult>(
        `/geofences/test-coordinate?only_enabled=${onlyEnabled}`,
        {
          method: 'POST',
          body: JSON.stringify({
            lat: parsedLat,
            lng: parsedLng,
            accuracy_meters: parsedAcc,
          }),
        }
      )
      setResult(res)
      onTestCompleted(parsedLat, parsedLng, parsedAcc)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Coordinate test failed.')
    } finally {
      setLoading(false)
    }
  }

  const useBrowserGps = () => {
    if (!navigator.geolocation) {
      setError('Browser geolocation is not supported on this device.')
      return
    }
    setError(null)
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        onLatChange(pos.coords.latitude.toFixed(7))
        onLngChange(pos.coords.longitude.toFixed(7))
        onAccuracyChange(pos.coords.accuracy.toFixed(1))
      },
      (geoErr) => {
        setError(`GPS error: ${geoErr.message}`)
      },
      { enableHighAccuracy: true, timeout: 10000 }
    )
  }

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-3">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Crosshair className="h-4 w-4 text-blue-600" />
          <h3 className="text-sm font-semibold text-slate-900">Coordinate &amp; GPS Accuracy Tester</h3>
        </div>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={onTogglePickMode}
            className={`rounded-lg px-2.5 py-1 text-xs font-medium border cursor-pointer ${
              pickMode
                ? 'bg-amber-50 border-amber-300 text-amber-800'
                : 'bg-white border-slate-200 text-slate-700 hover:bg-slate-50'
            }`}
          >
            {pickMode ? 'Cancel Map Pick' : 'Pick on Map'}
          </button>
          <button
            type="button"
            onClick={useBrowserGps}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 cursor-pointer"
          >
            <LocateFixed className="h-3.5 w-3.5" />
            Browser GPS
          </button>
        </div>
      </div>

      <form onSubmit={runTest} className="grid grid-cols-1 sm:grid-cols-4 gap-2.5">
        <div>
          <label className="block text-[11px] font-medium text-slate-600 mb-1">Latitude</label>
          <input
            type="text"
            value={lat}
            onChange={(e) => onLatChange(e.target.value)}
            placeholder="17.72469"
            className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-mono focus:border-blue-500 focus:outline-none"
          />
        </div>
        <div>
          <label className="block text-[11px] font-medium text-slate-600 mb-1">Longitude</label>
          <input
            type="text"
            value={lng}
            onChange={(e) => onLngChange(e.target.value)}
            placeholder="78.25362"
            className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-mono focus:border-blue-500 focus:outline-none"
          />
        </div>
        <div>
          <label className="block text-[11px] font-medium text-slate-600 mb-1">GPS Accuracy (m)</label>
          <input
            type="text"
            value={accuracy}
            onChange={(e) => onAccuracyChange(e.target.value)}
            placeholder="15"
            className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-mono focus:border-blue-500 focus:outline-none"
          />
        </div>
        <div className="flex items-end">
          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-50 cursor-pointer"
          >
            {loading ? 'Testing...' : 'Test Point'}
          </button>
        </div>
      </form>

      <label className="inline-flex items-center gap-2 text-xs text-slate-600 cursor-pointer">
        <input
          type="checkbox"
          checked={onlyEnabled}
          onChange={(e) => setOnlyEnabled(e.target.checked)}
          className="rounded border-slate-300"
        />
        Check only enabled geofences
      </label>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {error}
        </div>
      )}

      {result && (
        <div
          className={`rounded-lg border p-3 text-xs space-y-1.5 ${
            result.inside_any_building
              ? 'border-emerald-200 bg-emerald-50 text-emerald-900'
              : 'border-slate-200 bg-slate-50 text-slate-800'
          }`}
        >
          <div className="flex items-center gap-2 font-semibold">
            {result.inside_any_building ? (
              <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
            ) : (
              <MapPin className="h-4 w-4 text-slate-500 shrink-0" />
            )}
            <span>{result.status_label}</span>
          </div>
          {result.accuracy_warning && (
            <div className="flex items-start gap-1.5 text-amber-800 bg-amber-50 border border-amber-200 rounded p-2">
              <ShieldAlert className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
              <span>{result.accuracy_warning}</span>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
