import React, { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  History,
  Plus,
  RotateCcw,
  Search,
  Upload,
  Users,
  X,
} from 'lucide-react'
import { apiFetch } from '../lib/api'
import { formatIST } from '../lib/time'
import type {
  DataQualityReport,
  ImportBatch,
  ImportPreviewResponse,
  Student,
} from '../types/student'

export function StudentsPage() {
  const [students, setStudents] = useState<Student[]>([])
  const [quality, setQuality] = useState<DataQualityReport | null>(null)
  const [history, setHistory] = useState<ImportBatch[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  // Filters
  const [search, setSearch] = useState('')
  const [branchFilter, setBranchFilter] = useState('')
  const [yearFilter, setYearFilter] = useState('')
  const [sectionFilter, setSectionFilter] = useState('')

  // Selection for bulk update
  const [selectedIds, setSelectedIds] = useState<string[]>([])
  const [bulkYear, setBulkYear] = useState('')
  const [bulkSection, setBulkSection] = useState('')

  // Add student modal
  const [showAddModal, setShowAddModal] = useState(false)
  const [formRoll, setFormRoll] = useState('')
  const [formName, setFormName] = useState('')
  const [formBranch, setFormBranch] = useState('AIML')
  const [formYear, setFormYear] = useState('2')
  const [formSection, setFormSection] = useState('A')

  // Import preview & history modals
  const [preview, setPreview] = useState<ImportPreviewResponse | null>(null)
  const [updateExisting, setUpdateExisting] = useState(false)
  const [showHistory, setShowHistory] = useState(false)

  const loadAll = async () => {
    setLoading(true)
    setError(null)
    try {
      const params = new URLSearchParams()
      if (search.trim()) params.set('search', search.trim())
      if (branchFilter.trim()) params.set('branch', branchFilter.trim())
      if (yearFilter.trim()) params.set('academic_year', yearFilter.trim())
      if (sectionFilter.trim()) params.set('section', sectionFilter.trim())

      const [list, q, hist] = await Promise.all([
        apiFetch<Student[]>(`/students?${params.toString()}`),
        apiFetch<DataQualityReport>('/students/reports/quality'),
        apiFetch<ImportBatch[]>('/students/import/history'),
      ])
      setStudents(list)
      setQuality(q)
      setHistory(hist)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load students.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadAll()
  }, [branchFilter, yearFilter, sectionFilter])

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    loadAll()
  }

  const handleCreateStudent = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setNotice(null)
    try {
      const created = await apiFetch<Student>('/students', {
        method: 'POST',
        body: JSON.stringify({
          roll_number: formRoll,
          full_name: formName,
          branch: formBranch,
          academic_year: formYear,
          section: formSection,
        }),
      })
      setShowAddModal(false)
      setFormRoll('')
      setFormName('')
      setNotice(`Registered ${created.roll_number} (${created.college_email}).`)
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not register student.')
    }
  }

  const handleUploadImport = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    setError(null)
    setNotice(null)
    try {
      const fd = new FormData()
      fd.append('file', file)
      const res = await apiFetch<ImportPreviewResponse>('/students/import/preview', {
        method: 'POST',
        body: fd,
      })
      setPreview(res)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to preview import file.')
    } finally {
      e.target.value = ''
    }
  }

  const handleCommitImport = async () => {
    if (!preview) return
    setError(null)
    try {
      const res = await apiFetch<ImportBatch>('/students/import/commit', {
        method: 'POST',
        body: JSON.stringify({
          preview_id: preview.preview_id,
          update_existing: updateExisting,
        }),
      })
      setPreview(null)
      setNotice(`Import committed: ${res.inserted_count} inserted, ${res.updated_count} updated.`)
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Import commit failed.')
    }
  }

  const handleRollback = async (batchId: string) => {
    setError(null)
    try {
      const res = await apiFetch<ImportBatch>(`/students/import/${batchId}/rollback`, {
        method: 'POST',
      })
      setNotice(`Rolled back import batch "${res.filename}".`)
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Rollback failed.')
    }
  }

  const handlePhotoUpload = async (studentId: string, e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    setError(null)
    try {
      const fd = new FormData()
      fd.append('file', file)
      const updated = await apiFetch<Student>(`/students/${studentId}/photo`, {
        method: 'POST',
        body: fd,
      })
      setNotice(`Uploaded reference photo for ${updated.roll_number}.`)
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Photo upload failed.')
    } finally {
      e.target.value = ''
    }
  }

  const handleBulkUpdate = async () => {
    if (selectedIds.length === 0) return
    setError(null)
    try {
      const payload: Record<string, unknown> = { student_ids: selectedIds }
      if (bulkYear.trim()) payload.academic_year = bulkYear.trim()
      if (bulkSection.trim()) payload.section = bulkSection.trim()
      const res = await apiFetch<{ modified_count: number }>('/students/bulk-update', {
        method: 'POST',
        body: JSON.stringify(payload),
      })
      setSelectedIds([])
      setBulkYear('')
      setBulkSection('')
      setNotice(`Bulk updated ${res.modified_count} student record(s).`)
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Bulk update failed.')
    }
  }

  const downloadCsvTemplate = () => {
    const csv = 'roll_number,full_name,college_email,branch,academic_year,section,enrollment_status\n'
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'bvrit-students-template.csv'
    a.click()
    URL.revokeObjectURL(url)
  }

  const handleSyncAcademicYears = async () => {
    setError(null)
    try {
      const res = await apiFetch<{ updated_count: number; graduated_count: number; ist_date: string }>(
        '/students/sync-academic-years',
        { method: 'POST' }
      )
      setNotice(
        `Synced academic years as of ${res.ist_date}: ${res.updated_count} updated, ${res.graduated_count} graduated.`
      )
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Academic year sync failed.')
    }
  }

  const toggleSelectAll = () => {
    if (selectedIds.length === students.length) {
      setSelectedIds([])
    } else {
      setSelectedIds(students.map((s) => s.id))
    }
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="space-y-5"
    >
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-slate-900">Student Database &amp; Roster Import</h2>
          <p className="text-xs text-slate-500">
            Import-ready student directory. Unnecessary PII (address, DOB, blood group, parent phone) is never retained.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={downloadCsvTemplate}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
          >
            <Download className="h-3.5 w-3.5" />
            CSV Template
          </button>
          <label className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer">
            <Upload className="h-3.5 w-3.5" />
            Import CSV / Excel
            <input
              type="file"
              accept=".csv,.xlsx"
              onChange={handleUploadImport}
              className="hidden"
            />
          </label>
          <button
            type="button"
            onClick={handleSyncAcademicYears}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
          >
            Sync Academic Years
          </button>
          <button
            type="button"
            onClick={() => setShowHistory(true)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
          >
            <History className="h-3.5 w-3.5" />
            Import History ({history.length})
          </button>
          <button
            type="button"
            onClick={() => setShowAddModal(true)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-700 cursor-pointer"
          >
            <Plus className="h-3.5 w-3.5" />
            Add Student
          </button>
        </div>
      </div>

      {/* Data Quality Summary Cards */}
      {quality && (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div className="rounded-xl border border-slate-200 bg-white p-3.5 shadow-sm">
            <p className="text-xs text-slate-500 font-medium">Total Registered Students</p>
            <p className="mt-1 text-xl font-bold text-slate-900">{quality.total_students}</p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-3.5 shadow-sm">
            <p className="text-xs text-slate-500 font-medium">Missing Information</p>
            <p className="mt-1 text-xl font-bold text-amber-700">{quality.missing_info_count}</p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-3.5 shadow-sm">
            <p className="text-xs text-slate-500 font-medium">Missing Reference Photograph</p>
            <p className="mt-1 text-xl font-bold text-slate-900">{quality.missing_photo_count}</p>
          </div>
        </div>
      )}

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

      {/* Import Preview Panel */}
      {preview && (
        <div className="rounded-xl border border-blue-200 bg-white p-4 shadow-sm space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <FileSpreadsheet className="h-4 w-4 text-blue-600" />
              <h3 className="text-sm font-bold text-slate-900">
                Import Preview: {preview.filename}
              </h3>
            </div>
            <button
              type="button"
              onClick={() => setPreview(null)}
              className="text-slate-400 hover:text-slate-600 cursor-pointer"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
            <div className="rounded-lg bg-slate-50 border border-slate-200 p-2">
              Total Rows: <strong>{preview.total_rows}</strong>
            </div>
            <div className="rounded-lg bg-emerald-50 border border-emerald-200 p-2 text-emerald-900">
              New Inserts: <strong>{preview.valid_new_rows}</strong>
            </div>
            <div className="rounded-lg bg-blue-50 border border-blue-200 p-2 text-blue-900">
              Existing Matches: <strong>{preview.valid_update_rows}</strong>
            </div>
            <div className="rounded-lg bg-red-50 border border-red-200 p-2 text-red-900">
              Errors Skipped: <strong>{preview.error_rows}</strong>
            </div>
          </div>

          {preview.disallowed_pii_columns.length > 0 && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
              Ignored unnecessary PII columns: {preview.disallowed_pii_columns.join(', ')}
            </div>
          )}

          {preview.issues.length > 0 && (
            <div className="max-h-32 overflow-y-auto rounded-lg border border-slate-200 bg-slate-50 p-2 text-xs space-y-1">
              {preview.issues.map((iss, idx) => (
                <div key={idx} className="flex items-start gap-1.5 text-amber-800">
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                  <span>
                    Row {iss.row_number} ({iss.roll_number || 'N/A'}): {iss.message}
                  </span>
                </div>
              ))}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
            <label className="inline-flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={updateExisting}
                onChange={(e) => setUpdateExisting(e.target.checked)}
              />
              Update existing roll numbers with imported values
            </label>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setPreview(null)}
                className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-600 cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleCommitImport}
                disabled={preview.valid_new_rows === 0 && (!updateExisting || preview.valid_update_rows === 0)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50 cursor-pointer"
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                Commit Import
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Filters & Bulk Actions */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-3">
        <form onSubmit={handleSearchSubmit} className="grid grid-cols-1 sm:grid-cols-5 gap-2.5">
          <div className="sm:col-span-2 relative">
            <Search className="absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search roll number or name..."
              className="w-full rounded-lg border border-slate-200 pl-8 pr-3 py-1.5 text-xs focus:border-blue-500 focus:outline-none"
            />
          </div>
          <input
            type="text"
            value={branchFilter}
            onChange={(e) => setBranchFilter(e.target.value)}
            placeholder="Branch (e.g. AIML)"
            className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs focus:border-blue-500 focus:outline-none"
          />
          <input
            type="text"
            value={yearFilter}
            onChange={(e) => setYearFilter(e.target.value)}
            placeholder="Year (e.g. 2)"
            className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs focus:border-blue-500 focus:outline-none"
          />
          <div className="flex gap-2">
            <input
              type="text"
              value={sectionFilter}
              onChange={(e) => setSectionFilter(e.target.value)}
              placeholder="Section"
              className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs focus:border-blue-500 focus:outline-none"
            />
            <button
              type="submit"
              className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-800 cursor-pointer"
            >
              Filter
            </button>
          </div>
        </form>

        {selectedIds.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 rounded-lg border border-blue-200 bg-blue-50 px-3 py-2 text-xs">
            <span className="font-semibold text-blue-900">{selectedIds.length} selected</span>
            <input
              type="text"
              value={bulkYear}
              onChange={(e) => setBulkYear(e.target.value)}
              placeholder="New Year"
              className="w-24 rounded border border-slate-200 bg-white px-2 py-1 text-xs"
            />
            <input
              type="text"
              value={bulkSection}
              onChange={(e) => setBulkSection(e.target.value)}
              placeholder="New Section"
              className="w-24 rounded border border-slate-200 bg-white px-2 py-1 text-xs"
            />
            <button
              type="button"
              onClick={handleBulkUpdate}
              className="rounded bg-blue-600 px-2.5 py-1 font-semibold text-white hover:bg-blue-700 cursor-pointer"
            >
              Apply Bulk Update
            </button>
          </div>
        )}

        {/* Students Table */}
        {loading ? (
          <p className="text-xs text-slate-500 py-6 text-center">Loading student roster...</p>
        ) : students.length === 0 ? (
          <div className="py-10 text-center space-y-2">
            <Users className="mx-auto h-8 w-8 text-slate-300" />
            <p className="text-sm font-semibold text-slate-700">No students registered yet</p>
            <p className="text-xs text-slate-500">
              Upload a CSV/Excel roster or add a student manually to populate the BVRIT database.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-2 pr-2">
                    <input
                      type="checkbox"
                      checked={selectedIds.length === students.length && students.length > 0}
                      onChange={toggleSelectAll}
                    />
                  </th>
                  <th className="py-2 pr-3 font-semibold">Roll Number</th>
                  <th className="py-2 pr-3 font-semibold">Name</th>
                  <th className="py-2 pr-3 font-semibold">College Email</th>
                  <th className="py-2 pr-3 font-semibold">Branch / Yr / Sec</th>
                  <th className="py-2 pr-3 font-semibold">Face Status</th>
                  <th className="py-2 font-semibold">Photo</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {students.map((s) => (
                  <tr key={s.id} className="hover:bg-slate-50">
                    <td className="py-2.5 pr-2">
                      <input
                        type="checkbox"
                        checked={selectedIds.includes(s.id)}
                        onChange={() =>
                          setSelectedIds((prev) =>
                            prev.includes(s.id) ? prev.filter((id) => id !== s.id) : [...prev, s.id]
                          )
                        }
                      />
                    </td>
                    <td className="py-2.5 pr-3 font-mono font-semibold text-slate-900">
                      {s.roll_number}
                    </td>
                    <td className="py-2.5 pr-3 text-slate-800">{s.full_name}</td>
                    <td className="py-2.5 pr-3 font-mono text-slate-600">{s.college_email}</td>
                    <td className="py-2.5 pr-3 text-slate-700">
                      {s.branch} • Y{s.academic_year} • {s.section}
                    </td>
                    <td className="py-2.5 pr-3">
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
                        {s.face_enrollment_status}
                      </span>
                    </td>
                    <td className="py-2.5">
                      <label className="inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50 cursor-pointer">
                        <Camera className="h-3 w-3" />
                        {s.photograph_ref ? 'Replace' : 'Upload'}
                        <input
                          type="file"
                          accept="image/jpeg,image/png"
                          onChange={(e) => handlePhotoUpload(s.id, e)}
                          className="hidden"
                        />
                      </label>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Add Student Modal */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-5 shadow-xl border border-slate-200 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900">Register BVRIT Student</h3>
              <button
                type="button"
                onClick={() => setShowAddModal(false)}
                className="text-slate-400 hover:text-slate-600 cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <form onSubmit={handleCreateStudent} className="space-y-3">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Roll Number</label>
                <input
                  type="text"
                  required
                  value={formRoll}
                  onChange={(e) => setFormRoll(e.target.value.toUpperCase())}
                  placeholder="e.g. 24211A6601"
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs font-mono focus:border-blue-500 focus:outline-none"
                />
                {formRoll.trim() && (
                  <p className="mt-1 text-[11px] text-slate-500">
                    College email: <span className="font-mono">{formRoll.trim().toLowerCase()}@bvrit.ac.in</span>
                  </p>
                )}
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Full Name</label>
                <input
                  type="text"
                  required
                  value={formName}
                  onChange={(e) => setFormName(e.target.value)}
                  placeholder="Student full name"
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs focus:border-blue-500 focus:outline-none"
                />
              </div>
              <div className="grid grid-cols-3 gap-2">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Branch</label>
                  <input
                    type="text"
                    required
                    value={formBranch}
                    onChange={(e) => setFormBranch(e.target.value.toUpperCase())}
                    className="w-full rounded-lg border border-slate-200 px-2.5 py-2 text-xs"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Year</label>
                  <input
                    type="text"
                    required
                    value={formYear}
                    onChange={(e) => setFormYear(e.target.value)}
                    className="w-full rounded-lg border border-slate-200 px-2.5 py-2 text-xs"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Section</label>
                  <input
                    type="text"
                    required
                    value={formSection}
                    onChange={(e) => setFormSection(e.target.value.toUpperCase())}
                    className="w-full rounded-lg border border-slate-200 px-2.5 py-2 text-xs"
                  />
                </div>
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
                  Register Student
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Import History Modal */}
      {showHistory && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <div className="w-full max-w-lg rounded-xl bg-white p-5 shadow-xl border border-slate-200 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900">Import History &amp; Rollback</h3>
              <button
                type="button"
                onClick={() => setShowHistory(false)}
                className="text-slate-400 hover:text-slate-600 cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            {history.length === 0 ? (
              <p className="text-xs text-slate-500">No import batches recorded yet.</p>
            ) : (
              <div className="max-h-72 overflow-y-auto space-y-2">
                {history.map((b) => (
                  <div
                    key={b.id}
                    className="flex items-center justify-between rounded-lg border border-slate-200 p-3 text-xs"
                  >
                    <div>
                      <p className="font-semibold text-slate-900">{b.filename}</p>
                      <p className="text-slate-500">
                        +{b.inserted_count} inserted, {b.updated_count} updated • {formatIST(b.created_at)}
                      </p>
                    </div>
                    {b.rolled_back ? (
                      <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-medium text-slate-500">
                        Rolled back
                      </span>
                    ) : (
                      <button
                        type="button"
                        onClick={() => handleRollback(b.id)}
                        className="inline-flex items-center gap-1 rounded-lg border border-red-200 bg-red-50 px-2.5 py-1 text-[11px] font-semibold text-red-700 hover:bg-red-100 cursor-pointer"
                      >
                        <RotateCcw className="h-3 w-3" />
                        Rollback
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </motion.div>
  )
}
