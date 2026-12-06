import React, { useState } from 'react'
import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  Edit3,
  Plus,
  Radio,
  Save,
  Trash2,
  X,
} from 'lucide-react'
import type { Building, ValidationStatus } from '../../types/geofence'

interface BuildingInspectorProps {
  building: Building | null
  isEditing: boolean
  addVertexMode: boolean
  draftCoordinates: [number, number][] | null
  canEdit: boolean
  saving: boolean
  onStartEdit: (b: Building) => void
  onCancelEdit: () => void
  onSaveEdit: () => void
  onToggleAddVertex: () => void
  onDeleteVertex: (index: number) => void
  onToggleEnabled: (b: Building) => void
  onChangeStatus: (b: Building, status: ValidationStatus) => void
  onAddSeminarHall: (buildingId: string, name: string, floor: string) => Promise<void>
  onDeleteSeminarHall: (hallId: string) => Promise<void>
}

const STATUS_BADGE: Record<ValidationStatus, string> = {
  Draft: 'bg-slate-100 text-slate-700 border-slate-200',
  'Needs validation': 'bg-amber-50 text-amber-800 border-amber-200',
  Verified: 'bg-blue-50 text-blue-700 border-blue-200',
  Active: 'bg-emerald-50 text-emerald-700 border-emerald-200',
}

export function BuildingInspector({
  building,
  isEditing,
  addVertexMode,
  draftCoordinates,
  canEdit,
  saving,
  onStartEdit,
  onCancelEdit,
  onSaveEdit,
  onToggleAddVertex,
  onDeleteVertex,
  onToggleEnabled,
  onChangeStatus,
  onAddSeminarHall,
  onDeleteSeminarHall,
}: BuildingInspectorProps) {
  const [newHallName, setNewHallName] = useState('')
  const [newHallFloor, setNewHallFloor] = useState('')
  const [coordTab, setCoordTab] = useState<'leaflet' | 'geojson'>('leaflet')

  if (!building) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-500">
        Click any BVRIT building polygon on the map or in the list to inspect coordinates, validation status, and seminar halls.
      </div>
    )
  }

  const activeCoords = isEditing && draftCoordinates ? draftCoordinates : building.coordinates

  const handleHallSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!newHallName.trim()) return
    await onAddSeminarHall(building.id, newHallName.trim(), newHallFloor.trim())
    setNewHallName('')
    setNewHallFloor('')
  }

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-4">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-2.5 min-w-0">
          <span
            className="h-4 w-4 rounded-full shrink-0 border border-slate-300"
            style={{ backgroundColor: building.color }}
          />
          <div className="min-w-0">
            <h3 className="text-sm font-bold text-slate-900 truncate">{building.name}</h3>
            <p className="text-xs text-slate-500">Code: {building.code}</p>
          </div>
        </div>
        <span
          className={`shrink-0 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${
            STATUS_BADGE[building.validation_status]
          }`}
        >
          {building.validation_status}
        </span>
      </div>

      {/* Geometry warnings */}
      {building.geometry_check.warnings.length > 0 && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-800 space-y-1">
          <div className="flex items-center gap-1.5 font-semibold">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            Geometry Warning
          </div>
          {building.geometry_check.warnings.map((w, i) => (
            <p key={i}>{w}</p>
          ))}
        </div>
      )}

      {/* Controls */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
        <div>
          <label className="block text-[11px] font-medium text-slate-600 mb-1">Review Status</label>
          <select
            disabled={!canEdit || saving}
            value={building.validation_status}
            onChange={(e) => onChangeStatus(building, e.target.value as ValidationStatus)}
            className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs disabled:bg-slate-100"
          >
            <option value="Draft">Draft</option>
            <option value="Needs validation">Needs validation</option>
            <option value="Verified">Verified</option>
            <option value="Active">Active</option>
          </select>
        </div>
        <div className="flex items-end">
          <button
            type="button"
            disabled={!canEdit || saving}
            onClick={() => onToggleEnabled(building)}
            className={`w-full rounded-lg border px-3 py-1.5 text-xs font-semibold transition-colors disabled:opacity-50 ${
              building.enabled
                ? 'border-emerald-200 bg-emerald-50 text-emerald-700 hover:bg-emerald-100'
                : 'border-slate-200 bg-slate-100 text-slate-600 hover:bg-slate-200'
            }`}
          >
            {building.enabled ? 'Geofence Enabled' : 'Geofence Disabled'}
          </button>
        </div>
      </div>

      {/* Polygon editing controls */}
      <div className="border-t border-slate-100 pt-3 space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs font-semibold text-slate-800">
            Polygon Vertices ({activeCoords.length})
          </span>
          {canEdit ? (
            isEditing ? (
              <div className="flex flex-wrap items-center gap-1.5">
                <button
                  type="button"
                  onClick={onToggleAddVertex}
                  className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-medium border ${
                    addVertexMode
                      ? 'border-blue-600 bg-blue-50 text-blue-700'
                      : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                  }`}
                >
                  <Plus className="h-3.5 w-3.5" />
                  {addVertexMode ? 'Click Map to Add' : 'Add Point'}
                </button>
                <button
                  type="button"
                  disabled={saving}
                  onClick={onSaveEdit}
                  className="inline-flex items-center gap-1 rounded-lg bg-blue-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-60"
                >
                  <Save className="h-3.5 w-3.5" />
                  {saving ? 'Saving...' : 'Save'}
                </button>
                <button
                  type="button"
                  onClick={onCancelEdit}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2 py-1 text-xs text-slate-600 hover:bg-slate-50"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => onStartEdit(building)}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
              >
                <Edit3 className="h-3.5 w-3.5" />
                Edit Boundary
              </button>
            )
          ) : (
            <span className="text-[11px] text-slate-500">Sign in as HOD/Admin to edit</span>
          )}
        </div>

        {/* Coordinate convention toggle */}
        <div className="flex gap-1 text-[11px]">
          <button
            type="button"
            onClick={() => setCoordTab('leaflet')}
            className={`rounded px-2 py-0.5 font-medium ${
              coordTab === 'leaflet' ? 'bg-slate-800 text-white' : 'bg-slate-100 text-slate-600'
            }`}
          >
            Leaflet [lat, lng]
          </button>
          <button
            type="button"
            onClick={() => setCoordTab('geojson')}
            className={`rounded px-2 py-0.5 font-medium ${
              coordTab === 'geojson' ? 'bg-slate-800 text-white' : 'bg-slate-100 text-slate-600'
            }`}
          >
            GeoJSON [lng, lat]
          </button>
        </div>

        {coordTab === 'leaflet' ? (
          <div className="max-h-36 overflow-y-auto rounded-lg border border-slate-200 bg-slate-50 divide-y divide-slate-200">
            {activeCoords.map((pt, idx) => (
              <div key={idx} className="flex items-center justify-between px-2.5 py-1.5 text-[11px] font-mono text-slate-700">
                <span>
                  #{idx + 1}: [{pt[0].toFixed(8)}, {pt[1].toFixed(8)}]
                </span>
                {isEditing && activeCoords.length > 3 && (
                  <button
                    type="button"
                    onClick={() => onDeleteVertex(idx)}
                    className="text-red-600 hover:text-red-800"
                    title="Delete vertex"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
            ))}
          </div>
        ) : (
          <pre className="max-h-36 overflow-auto rounded-lg border border-slate-200 bg-slate-900 p-2.5 text-[11px] text-slate-100">
            {JSON.stringify(building.geojson, null, 2)}
          </pre>
        )}
      </div>

      {/* Seminar Hall Sub-zones */}
      <div className="border-t border-slate-100 pt-3 space-y-2">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-1.5">
            <Building2 className="h-4 w-4 text-slate-600" />
            <span className="text-xs font-semibold text-slate-800">
              Indoor Seminar Halls ({building.seminar_halls.length})
            </span>
          </div>
        </div>

        <div className="rounded-lg border border-amber-200 bg-amber-50 p-2 text-[11px] text-amber-900 flex items-start gap-1.5">
          <Radio className="h-3.5 w-3.5 shrink-0 mt-0.5" />
          <span>
            Ordinary GPS cannot reliably identify an indoor seminar hall. Indoor sub-zones are prepared for future BLE beacons or managed Wi-Fi BSSIDs.
          </span>
        </div>

        {building.seminar_halls.length > 0 ? (
          <div className="space-y-1.5">
            {building.seminar_halls.map((hall) => (
              <div
                key={hall.id}
                className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs"
              >
                <div>
                  <p className="font-medium text-slate-800">{hall.name}</p>
                  <p className="text-[11px] text-slate-500">
                    {hall.floor ? `Floor: ${hall.floor} • ` : ''}
                    {hall.indoor_hardware_configured ? 'BLE/Wi-Fi Ready' : 'Hardware Pending'}
                  </p>
                </div>
                {canEdit && (
                  <button
                    type="button"
                    onClick={() => onDeleteSeminarHall(hall.id)}
                    className="text-slate-400 hover:text-red-600"
                    title="Remove seminar hall"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
            ))}
          </div>
        ) : (
          <p className="text-xs text-slate-500">No seminar halls configured for this block.</p>
        )}

        {canEdit && (
          <form onSubmit={handleHallSubmit} className="flex gap-1.5 pt-1">
            <input
              type="text"
              value={newHallName}
              onChange={(e) => setNewHallName(e.target.value)}
              placeholder="New seminar hall name"
              className="flex-1 rounded-lg border border-slate-300 px-2.5 py-1 text-xs"
            />
            <input
              type="text"
              value={newHallFloor}
              onChange={(e) => setNewHallFloor(e.target.value)}
              placeholder="Floor"
              className="w-20 rounded-lg border border-slate-300 px-2 py-1 text-xs"
            />
            <button
              type="submit"
              className="rounded-lg bg-slate-800 px-2.5 py-1 text-xs font-medium text-white hover:bg-slate-900"
            >
              Add
            </button>
          </form>
        )}
      </div>

      {building.validation_status === 'Active' && (
        <div className="flex items-center gap-1.5 text-[11px] text-emerald-700">
          <CheckCircle2 className="h-3.5 w-3.5" />
          Reviewed and active for attendance geofence enforcement.
        </div>
      )}
    </div>
  )
}
