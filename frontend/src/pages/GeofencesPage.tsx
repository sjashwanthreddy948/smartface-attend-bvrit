import React, { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import {
  AlertTriangle,
  Building2,
  Download,
  Edit3,
  Plus,
  Save,
  Trash2,
  Upload,
  X,
} from 'lucide-react'
import { CampusMap } from '../components/geofence/CampusMap'
import { CoordinateTester } from '../components/geofence/CoordinateTester'
import { apiFetch } from '../lib/api'
import { formatIST } from '../lib/time'
import type { Building, ValidationStatus } from '../types/geofence'

const STATUS_STYLES: Record<ValidationStatus, string> = {
  Draft: 'bg-slate-100 text-slate-700 border-slate-200',
  'Needs validation': 'bg-amber-50 text-amber-800 border-amber-200',
  Verified: 'bg-blue-50 text-blue-700 border-blue-200',
  Active: 'bg-emerald-50 text-emerald-700 border-emerald-200',
}

export function GeofencesPage() {
  const [buildings, setBuildings] = useState<Building[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [draftCoords, setDraftCoords] = useState<[number, number][] | null>(null)
  const [addVertexMode, setAddVertexMode] = useState(false)
  const [saving, setSaving] = useState(false)

  // Coordinate tester state
  const [testLat, setTestLat] = useState('17.724698')
  const [testLng, setTestLng] = useState('78.253625')
  const [testAcc, setTestAcc] = useState('15')
  const [pickTestMode, setPickTestMode] = useState(false)
  const [testMarker, setTestMarker] = useState<{
    lat: number
    lng: number
    accuracy?: number | null
  } | null>(null)

  // Add building modal state
  const [showAddModal, setShowAddModal] = useState(false)
  const [newCode, setNewCode] = useState('')
  const [newName, setNewName] = useState('')
  const [newColor, setNewColor] = useState('#0284C7')

  // Seminar hall form state
  const [newHallName, setNewHallName] = useState('')
  const [newHallFloor, setNewHallFloor] = useState('')

  const loadBuildings = async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await apiFetch<Building[]>('/geofences/buildings')
      setBuildings(data)
      if (!selectedId && data.length > 0) {
        setSelectedId(data[0].id)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load campus geofences.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadBuildings()
  }, [])

  const selectedBuilding = buildings.find((b) => b.id === selectedId) || null

  const startEditing = (b: Building) => {
    setEditingId(b.id)
    setDraftCoords(b.coordinates.map(([lat, lng]) => [lat, lng]))
    setAddVertexMode(false)
    setPickTestMode(false)
  }

  const cancelEditing = () => {
    setEditingId(null)
    setDraftCoords(null)
    setAddVertexMode(false)
  }

  const saveBoundary = async () => {
    if (!editingId || !draftCoords) return
    setSaving(true)
    setError(null)
    setNotice(null)
    try {
      const updated = await apiFetch<Building>(`/geofences/buildings/${editingId}`, {
        method: 'PATCH',
        body: JSON.stringify({ coordinates: draftCoords }),
      })
      setBuildings((prev) => prev.map((b) => (b.id === updated.id ? updated : b)))
      setEditingId(null)
      setDraftCoords(null)
      setAddVertexMode(false)
      setNotice(`Saved updated boundary for ${updated.name}.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save boundary.')
    } finally {
      setSaving(false)
    }
  }

  const updateBuildingField = async (
    buildingId: string,
    patch: Partial<{ enabled: boolean; validation_status: ValidationStatus }>
  ) => {
    setError(null)
    setNotice(null)
    try {
      const updated = await apiFetch<Building>(`/geofences/buildings/${buildingId}`, {
        method: 'PATCH',
        body: JSON.stringify(patch),
      })
      setBuildings((prev) => prev.map((b) => (b.id === updated.id ? updated : b)))
      setNotice(`Updated ${updated.name}.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Update failed.')
    }
  }

  const deleteVertex = (index: number) => {
    if (!draftCoords || draftCoords.length <= 3) {
      setError('A building polygon must retain at least 3 vertices.')
      return
    }
    setDraftCoords(draftCoords.filter((_, i) => i !== index))
  }

  const handleCreateBuilding = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    try {
      // Default small box near campus center so HOD can immediately drag vertices into place
      const defaultBox: [number, number][] = [
        [17.72485, 78.25570],
        [17.72485, 78.25600],
        [17.72455, 78.25600],
        [17.72455, 78.25570],
      ]
      const created = await apiFetch<Building>('/geofences/buildings', {
        method: 'POST',
        body: JSON.stringify({
          code: newCode,
          name: newName,
          color: newColor,
          enabled: true,
          validation_status: 'Draft',
          coordinates: defaultBox,
          notes: 'Created via Campus Geofence Map; drag vertices to survey boundary.',
        }),
      })
      setBuildings((prev) => [...prev, created])
      setSelectedId(created.id)
      setShowAddModal(false)
      setNewCode('')
      setNewName('')
      setNotice(`Added ${created.name}. Click "Edit Boundary" to position its vertices on the map.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not create building.')
    }
  }

  const handleAddSeminarHall = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!selectedBuilding || !newHallName.trim()) return
    setError(null)
    try {
      await apiFetch(`/geofences/buildings/${selectedBuilding.id}/seminar-halls`, {
        method: 'POST',
        body: JSON.stringify({
          building_id: selectedBuilding.id,
          name: newHallName.trim(),
          floor: newHallFloor.trim() || null,
        }),
      })
      setNewHallName('')
      setNewHallFloor('')
      await loadBuildings()
      setNotice(`Added seminar hall to ${selectedBuilding.name}.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not add seminar hall.')
    }
  }

  const handleDeleteHall = async (hallId: string) => {
    setError(null)
    try {
      await apiFetch(`/geofences/seminar-halls/${hallId}`, { method: 'DELETE' })
      await loadBuildings()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not delete seminar hall.')
    }
  }

  const handleExportJson = async () => {
    try {
      const data = await apiFetch<Record<string, unknown>>('/geofences/export')
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = 'bvrit-campus-geofences.json'
      a.click()
      URL.revokeObjectURL(url)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Export failed.')
    }
  }

  const handleImportJson = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    setError(null)
    try {
      const text = await file.text()
      const parsed = JSON.parse(text)
      if (!Array.isArray(parsed.buildings)) {
        throw new Error('JSON must contain a "buildings" array.')
      }
      const res = await apiFetch<{ created: number; updated: number }>('/geofences/import', {
        method: 'POST',
        body: JSON.stringify({ buildings: parsed.buildings, replace_existing: false }),
      })
      await loadBuildings()
      setNotice(`Imported geofences: ${res.created} created, ${res.updated} updated.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Import failed.')
    } finally {
      e.target.value = ''
    }
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="space-y-5"
    >
      {/* Page Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-slate-900">BVRIT Campus Geofences</h2>
          <p className="text-xs text-slate-500">
            Provisional building polygons require HOD map review before enabling attendance enforcement.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleExportJson}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
          >
            <Download className="h-3.5 w-3.5" />
            Export JSON
          </button>
          <label className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer">
            <Upload className="h-3.5 w-3.5" />
            Import JSON
            <input type="file" accept=".json,application/json" onChange={handleImportJson} className="hidden" />
          </label>
          <button
            type="button"
            onClick={() => setShowAddModal(true)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-700 cursor-pointer"
          >
            <Plus className="h-3.5 w-3.5" />
            Add Building
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-700">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800">
          {notice}
        </div>
      )}

      {/* Main Grid: Map + Tester on left, Building Inspector on right */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        <div className="xl:col-span-8 space-y-4">
          <CampusMap
            buildings={buildings}
            selectedBuildingId={selectedId}
            editingBuildingId={editingId}
            draftCoords={draftCoords}
            addVertexMode={addVertexMode}
            pickTestPointMode={pickTestMode}
            testPoint={testMarker}
            onSelectBuilding={(id) => setSelectedId(id)}
            onDraftCoordsChange={setDraftCoords}
            onPickTestPoint={(lat, lng) => {
              setTestLat(lat.toFixed(7))
              setTestLng(lng.toFixed(7))
              setPickTestMode(false)
            }}
          />

          <CoordinateTester
            lat={testLat}
            lng={testLng}
            accuracy={testAcc}
            pickMode={pickTestMode}
            onLatChange={setTestLat}
            onLngChange={setTestLng}
            onAccuracyChange={setTestAcc}
            onTogglePickMode={() => {
              setPickTestMode((v) => !v)
              setAddVertexMode(false)
            }}
            onTestCompleted={(lat, lng, accuracy) => setTestMarker({ lat, lng, accuracy })}
          />
        </div>

        {/* Right Panel: Buildings & Selected Building Details */}
        <div className="xl:col-span-4 space-y-4">
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <h3 className="text-sm font-semibold text-slate-900 mb-3 flex items-center gap-2">
              <Building2 className="h-4 w-4 text-blue-600" />
              Campus Blocks ({buildings.length})
            </h3>

            {loading ? (
              <p className="text-xs text-slate-500">Loading BVRIT buildings...</p>
            ) : (
              <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
                {buildings.map((b) => {
                  const hasWarnings = b.geometry_check.warnings.length > 0
                  return (
                    <button
                      key={b.id}
                      type="button"
                      onClick={() => setSelectedId(b.id)}
                      className={`w-full text-left rounded-lg border p-2.5 transition-colors cursor-pointer ${
                        b.id === selectedId
                          ? 'border-blue-500 bg-blue-50/50'
                          : 'border-slate-200 hover:bg-slate-50'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2 min-w-0">
                          <span
                            className="h-3 w-3 rounded-sm shrink-0"
                            style={{ backgroundColor: b.color }}
                          />
                          <span className="text-xs font-semibold text-slate-900 truncate">
                            {b.name}
                          </span>
                        </div>
                        <span
                          className={`rounded-full border px-2 py-0.5 text-[10px] font-medium shrink-0 ${
                            STATUS_STYLES[b.validation_status]
                          }`}
                        >
                          {b.validation_status}
                        </span>
                      </div>
                      <div className="mt-1 flex items-center justify-between text-[11px] text-slate-500">
                        <span>{b.coordinates.length} vertices • {b.enabled ? 'Enabled' : 'Disabled'}</span>
                        {hasWarnings && (
                          <span className="inline-flex items-center gap-1 text-amber-700 font-medium">
                            <AlertTriangle className="h-3 w-3" /> Warning
                          </span>
                        )}
                      </div>
                    </button>
                  )
                })}
              </div>
            )}
          </div>

          {/* Selected Building Inspector */}
          {selectedBuilding && (
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="text-sm font-bold text-slate-900">{selectedBuilding.name}</h3>
                  <p className="text-[11px] text-slate-500">
                    Code: <span className="font-mono">{selectedBuilding.code}</span> • Updated{' '}
                    {formatIST(selectedBuilding.updated_at)}
                  </p>
                </div>
                {editingId === selectedBuilding.id ? (
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={saveBoundary}
                      disabled={saving}
                      className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-emerald-700 cursor-pointer"
                    >
                      <Save className="h-3.5 w-3.5" />
                      {saving ? 'Saving' : 'Save'}
                    </button>
                    <button
                      type="button"
                      onClick={cancelEditing}
                      className="rounded-lg border border-slate-200 px-2 py-1 text-xs text-slate-600 hover:bg-slate-50 cursor-pointer"
                    >
                      Cancel
                    </button>
                  </div>
                ) : (
                  <button
                    type="button"
                    onClick={() => startEditing(selectedBuilding)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
                  >
                    <Edit3 className="h-3.5 w-3.5" />
                    Edit Boundary
                  </button>
                )}
              </div>

              {/* Geometry warnings */}
              {selectedBuilding.geometry_check.warnings.length > 0 && (
                <div className="rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-800 space-y-1">
                  {selectedBuilding.geometry_check.warnings.map((w, idx) => (
                    <div key={idx} className="flex items-start gap-1.5">
                      <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                      <span>{w}</span>
                    </div>
                  ))}
                </div>
              )}

              {/* Controls: Enabled + Admin Review Status */}
              <div className="grid grid-cols-2 gap-2.5">
                <div>
                  <label className="block text-[11px] font-medium text-slate-600 mb-1">
                    Review Status
                  </label>
                  <select
                    value={selectedBuilding.validation_status}
                    onChange={(e) =>
                      updateBuildingField(selectedBuilding.id, {
                        validation_status: e.target.value as ValidationStatus,
                      })
                    }
                    className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs focus:border-blue-500 focus:outline-none"
                  >
                    <option value="Draft">Draft</option>
                    <option value="Needs validation">Needs validation</option>
                    <option value="Verified">Verified</option>
                    <option value="Active">Active</option>
                  </select>
                </div>
                <div className="flex items-end">
                  <label className="flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 w-full cursor-pointer">
                    <input
                      type="checkbox"
                      checked={selectedBuilding.enabled}
                      onChange={(e) =>
                        updateBuildingField(selectedBuilding.id, { enabled: e.target.checked })
                      }
                    />
                    Geofence Enabled
                  </label>
                </div>
              </div>

              {/* Edit mode vertex tools */}
              {editingId === selectedBuilding.id && draftCoords && (
                <div className="rounded-lg border border-blue-200 bg-blue-50/50 p-3 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-blue-900">
                      Boundary Vertices ({draftCoords.length})
                    </span>
                    <button
                      type="button"
                      onClick={() => setAddVertexMode((v) => !v)}
                      className={`rounded-md px-2 py-1 text-[11px] font-semibold cursor-pointer ${
                        addVertexMode
                          ? 'bg-amber-500 text-white'
                          : 'bg-blue-600 text-white hover:bg-blue-700'
                      }`}
                    >
                      {addVertexMode ? 'Click Map to Add...' : '+ Add Vertex'}
                    </button>
                  </div>
                  <div className="max-h-36 overflow-y-auto space-y-1">
                    {draftCoords.map(([lat, lng], idx) => (
                      <div
                        key={idx}
                        className="flex items-center justify-between rounded bg-white px-2 py-1 text-[11px] font-mono border border-slate-200"
                      >
                        <span>
                          #{idx + 1}: {lat.toFixed(6)}, {lng.toFixed(6)}
                        </span>
                        <button
                          type="button"
                          onClick={() => deleteVertex(idx)}
                          className="text-red-500 hover:text-red-700 cursor-pointer"
                          title="Delete vertex"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Coordinates summary when not editing */}
              {editingId !== selectedBuilding.id && (
                <div>
                  <p className="text-[11px] font-medium text-slate-600 mb-1">
                    Polygon Vertices ([lat, lng])
                  </p>
                  <div className="max-h-28 overflow-y-auto rounded-lg border border-slate-200 bg-slate-50 p-2 font-mono text-[11px] text-slate-700 space-y-0.5">
                    {selectedBuilding.coordinates.map(([lat, lng], idx) => (
                      <div key={idx}>
                        [{lat.toFixed(7)}, {lng.toFixed(7)}]
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Seminar Hall Sub-Zones */}
              <div className="border-t border-slate-200 pt-3 space-y-2">
                <p className="text-xs font-semibold text-slate-900">
                  Indoor Seminar Hall Sub-Zones ({selectedBuilding.seminar_halls.length})
                </p>
                <p className="text-[11px] text-slate-500">
                  Ordinary GPS cannot reliably distinguish indoor halls. Sub-zones are prepared for authorized BLE beacons or managed Wi-Fi.
                </p>
                {selectedBuilding.seminar_halls.length > 0 && (
                  <div className="space-y-1">
                    {selectedBuilding.seminar_halls.map((h) => (
                      <div
                        key={h.id}
                        className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs"
                      >
                        <div>
                          <p className="font-medium text-slate-800">{h.name}</p>
                          <p className="text-[10px] text-slate-500">
                            {h.floor ? `Floor: ${h.floor} • ` : ''}
                            Indoor hardware: {h.indoor_hardware_configured ? 'Configured' : 'Pending'}
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={() => handleDeleteHall(h.id)}
                          className="text-slate-400 hover:text-red-600 cursor-pointer"
                          title="Remove seminar hall"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    ))}
                  </div>
                )}

                <form onSubmit={handleAddSeminarHall} className="flex gap-1.5">
                  <input
                    type="text"
                    value={newHallName}
                    onChange={(e) => setNewHallName(e.target.value)}
                    placeholder="Seminar hall name"
                    className="flex-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs focus:border-blue-500 focus:outline-none"
                  />
                  <input
                    type="text"
                    value={newHallFloor}
                    onChange={(e) => setNewHallFloor(e.target.value)}
                    placeholder="Floor"
                    className="w-16 rounded-lg border border-slate-200 px-2 py-1 text-xs focus:border-blue-500 focus:outline-none"
                  />
                  <button
                    type="submit"
                    className="rounded-lg bg-slate-900 px-2.5 py-1 text-xs font-semibold text-white hover:bg-slate-800 cursor-pointer"
                  >
                    Add
                  </button>
                </form>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Add Building Modal */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-5 shadow-xl border border-slate-200 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900">Add Campus Building</h3>
              <button
                type="button"
                onClick={() => setShowAddModal(false)}
                className="text-slate-400 hover:text-slate-600 cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <form onSubmit={handleCreateBuilding} className="space-y-3">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Building Code</label>
                <input
                  type="text"
                  required
                  value={newCode}
                  onChange={(e) => setNewCode(e.target.value)}
                  placeholder="e.g. LIBRARY"
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs focus:border-blue-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Building Name</label>
                <input
                  type="text"
                  required
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  placeholder="e.g. Central Library Block"
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs focus:border-blue-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Polygon Color</label>
                <input
                  type="color"
                  value={newColor}
                  onChange={(e) => setNewColor(e.target.value)}
                  className="h-9 w-20 rounded border border-slate-200 cursor-pointer"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowAddModal(false)}
                  className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-600 cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="rounded-lg bg-blue-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-blue-700 cursor-pointer"
                >
                  Create Building
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </motion.div>
  )
}
