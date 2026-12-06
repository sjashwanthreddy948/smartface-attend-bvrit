export type ValidationStatus = 'Draft' | 'Needs validation' | 'Verified' | 'Active'

export interface SeminarHall {
  id: string
  building_id: string
  name: string
  floor?: string | null
  capacity?: number | null
  beacon_uuids: string[]
  wifi_bssids: string[]
  indoor_hardware_configured: boolean
  notes?: string | null
}

export interface GeometryCheck {
  is_valid: boolean
  has_self_intersection: boolean
  overlapping_building_codes: string[]
  warnings: string[]
}

export interface Building {
  id: string
  code: string
  name: string
  color: string
  enabled: boolean
  validation_status: ValidationStatus
  /** Leaflet [lat, lng] coordinates */
  coordinates: [number, number][]
  notes?: string | null
  geojson: {
    type: 'Polygon'
    coordinates: [number, number][][]
  }
  geometry_check: GeometryCheck
  seminar_halls: SeminarHall[]
  created_at: string
  updated_at: string
}

export interface CoordinateTestResult {
  lat: number
  lng: number
  accuracy_meters: number | null
  accuracy_acceptable: boolean
  accuracy_warning: string | null
  matched_buildings: string[]
  matched_building_names: string[]
  inside_any_building: boolean
  checked_only_enabled: boolean
  status_label: string
}
