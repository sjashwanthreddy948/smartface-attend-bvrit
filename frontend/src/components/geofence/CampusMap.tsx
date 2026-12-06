import { useEffect, useRef, useState } from 'react'
import L from 'leaflet'
import type { Building } from '../../types/geofence'

interface CampusMapProps {
  buildings: Building[]
  selectedBuildingId: string | null
  editingBuildingId: string | null
  draftCoords: [number, number][] | null
  addVertexMode: boolean
  pickTestPointMode: boolean
  testPoint: { lat: number; lng: number; accuracy?: number | null } | null
  onSelectBuilding: (buildingId: string) => void
  onDraftCoordsChange: (coords: [number, number][]) => void
  onPickTestPoint: (lat: number, lng: number) => void
}

const BVRIT_CENTER: [number, number] = [17.7247, 78.2550]

export function CampusMap({
  buildings,
  selectedBuildingId,
  editingBuildingId,
  draftCoords,
  addVertexMode,
  pickTestPointMode,
  testPoint,
  onSelectBuilding,
  onDraftCoordsChange,
  onPickTestPoint,
}: CampusMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null)
  const mapRef = useRef<L.Map | null>(null)
  const layersRef = useRef<L.LayerGroup | null>(null)
  const editLayerRef = useRef<L.LayerGroup | null>(null)
  const testLayerRef = useRef<L.LayerGroup | null>(null)
  const osmLayerRef = useRef<L.TileLayer | null>(null)
  const satLayerRef = useRef<L.TileLayer | null>(null)

  const satelliteUrl = (import.meta.env.VITE_SATELLITE_TILE_URL || '').trim()
  const satelliteAttr =
    (import.meta.env.VITE_SATELLITE_TILE_ATTRIBUTION || '').trim() ||
    'Satellite imagery provider'
  const [tileMode, setTileMode] = useState<'osm' | 'satellite'>('osm')

  // Keep latest callbacks in refs for Leaflet event listeners
  const callbacksRef = useRef({
    onSelectBuilding,
    onDraftCoordsChange,
    onPickTestPoint,
    addVertexMode,
    pickTestPointMode,
    editingBuildingId,
    draftCoords,
  })
  callbacksRef.current = {
    onSelectBuilding,
    onDraftCoordsChange,
    onPickTestPoint,
    addVertexMode,
    pickTestPointMode,
    editingBuildingId,
    draftCoords,
  }

  // Initialize Leaflet map once
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return

    const map = L.map(containerRef.current, {
      center: BVRIT_CENTER,
      zoom: 17,
      maxZoom: 21,
    })

    const osm = L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 20,
      attribution: '&copy; OpenStreetMap contributors',
    })
    osm.addTo(map)
    osmLayerRef.current = osm

    if (satelliteUrl) {
      satLayerRef.current = L.tileLayer(satelliteUrl, {
        maxZoom: 21,
        attribution: satelliteAttr,
      })
    }

    layersRef.current = L.layerGroup().addTo(map)
    editLayerRef.current = L.layerGroup().addTo(map)
    testLayerRef.current = L.layerGroup().addTo(map)

    map.on('click', (e: L.LeafletMouseEvent) => {
      const cb = callbacksRef.current
      if (cb.pickTestPointMode) {
        cb.onPickTestPoint(e.latlng.lat, e.latlng.lng)
        return
      }
      if (cb.editingBuildingId && cb.addVertexMode && cb.draftCoords) {
        cb.onDraftCoordsChange([...cb.draftCoords, [e.latlng.lat, e.latlng.lng]])
      }
    })

    mapRef.current = map

    return () => {
      map.remove()
      mapRef.current = null
    }
  }, [satelliteUrl, satelliteAttr])

  // Switch tile layers when tileMode changes
  useEffect(() => {
    const map = mapRef.current
    if (!map || !osmLayerRef.current) return
    if (tileMode === 'satellite' && satLayerRef.current) {
      map.removeLayer(osmLayerRef.current)
      satLayerRef.current.addTo(map)
    } else {
      if (satLayerRef.current && map.hasLayer(satLayerRef.current)) {
        map.removeLayer(satLayerRef.current)
      }
      if (!map.hasLayer(osmLayerRef.current)) {
        osmLayerRef.current.addTo(map)
      }
    }
  }, [tileMode])

  // Render building polygons
  useEffect(() => {
    const group = layersRef.current
    if (!group) return
    group.clearLayers()

    buildings.forEach((b) => {
      const isEditing = b.id === editingBuildingId
      const isSelected = b.id === selectedBuildingId
      const coords = isEditing && draftCoords ? draftCoords : b.coordinates

      const polygon = L.polygon(coords, {
        color: b.color,
        weight: isSelected || isEditing ? 3 : 2,
        opacity: b.enabled ? 0.95 : 0.45,
        fillColor: b.color,
        fillOpacity: b.enabled ? (isSelected ? 0.34 : 0.22) : 0.08,
        dashArray: b.enabled ? undefined : '5, 5',
      })

      polygon.bindTooltip(
        `${b.name}${!b.enabled ? ' (Disabled)' : ''}`,
        {
          permanent: true,
          direction: 'center',
          className: 'bvrit-building-label',
        }
      )

      polygon.on('click', (ev) => {
        if (callbacksRef.current.pickTestPointMode || callbacksRef.current.addVertexMode) {
          return
        }
        L.DomEvent.stopPropagation(ev)
        callbacksRef.current.onSelectBuilding(b.id)
      })

      polygon.addTo(group)
    })
  }, [buildings, selectedBuildingId, editingBuildingId, draftCoords])

  // Render draggable vertex handles when editing a building
  useEffect(() => {
    const editGroup = editLayerRef.current
    if (!editGroup) return
    editGroup.clearLayers()

    if (!editingBuildingId || !draftCoords) return

    draftCoords.forEach(([lat, lng], index) => {
      const icon = L.divIcon({
        className: '',
        html: `<div style="width:14px;height:14px;border-radius:9999px;background:#ffffff;border:3px solid #2563EB;box-shadow:0 1px 4px rgba(0,0,0,0.4);cursor:grab;"></div>`,
        iconSize: [14, 14],
        iconAnchor: [7, 7],
      })

      const marker = L.marker([lat, lng], {
        draggable: true,
        icon,
      })

      marker.bindTooltip(`Vertex #${index + 1} (drag to move)`, { direction: 'top' })

      marker.on('drag', (ev) => {
        const ll = (ev.target as L.Marker).getLatLng()
        const next = [...draftCoords]
        next[index] = [ll.lat, ll.lng]
        callbacksRef.current.onDraftCoordsChange(next)
      })

      marker.addTo(editGroup)
    })
  }, [editingBuildingId, draftCoords])

  // Render coordinate test marker & accuracy circle
  useEffect(() => {
    const testGroup = testLayerRef.current
    if (!testGroup) return
    testGroup.clearLayers()

    if (!testPoint) return

    const marker = L.circleMarker([testPoint.lat, testPoint.lng], {
      radius: 7,
      color: '#0F172A',
      weight: 2,
      fillColor: '#F59E0B',
      fillOpacity: 1,
    })
    marker.bindPopup(
      `<strong>Test Coordinate</strong><br/>Lat: ${testPoint.lat.toFixed(6)}<br/>Lng: ${testPoint.lng.toFixed(6)}${
        testPoint.accuracy ? `<br/>Accuracy: &plusmn;${testPoint.accuracy}m` : ''
      }`
    )
    marker.addTo(testGroup)

    if (testPoint.accuracy && testPoint.accuracy > 0) {
      L.circle([testPoint.lat, testPoint.lng], {
        radius: testPoint.accuracy,
        color: '#F59E0B',
        weight: 1,
        fillColor: '#F59E0B',
        fillOpacity: 0.12,
      }).addTo(testGroup)
    }
  }, [testPoint])

  const fitAllBuildings = () => {
    const map = mapRef.current
    if (!map || buildings.length === 0) return
    const allPts = buildings.flatMap((b) => b.coordinates)
    if (allPts.length > 0) {
      map.fitBounds(L.latLngBounds(allPts), { padding: [36, 36] })
    }
  }

  return (
    <div className="relative rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
      {/* Map Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50 px-3 py-2">
        <div className="flex items-center gap-2 text-xs">
          <span className="font-semibold text-slate-700">Base Layer:</span>
          <button
            type="button"
            onClick={() => setTileMode('osm')}
            className={`rounded-md px-2.5 py-1 font-medium cursor-pointer ${
              tileMode === 'osm'
                ? 'bg-blue-600 text-white'
                : 'bg-white text-slate-600 border border-slate-200 hover:bg-slate-100'
            }`}
          >
            OpenStreetMap
          </button>
          <button
            type="button"
            disabled={!satelliteUrl}
            onClick={() => setTileMode('satellite')}
            title={
              satelliteUrl
                ? 'Switch to configured satellite imagery'
                : 'Configure VITE_SATELLITE_TILE_URL in frontend/.env to enable licensed satellite tiles'
            }
            className={`rounded-md px-2.5 py-1 font-medium ${
              !satelliteUrl
                ? 'bg-slate-100 text-slate-400 border border-slate-200 cursor-not-allowed'
                : tileMode === 'satellite'
                ? 'bg-blue-600 text-white cursor-pointer'
                : 'bg-white text-slate-600 border border-slate-200 hover:bg-slate-100 cursor-pointer'
            }`}
          >
            Satellite {!satelliteUrl && '(Not Configured)'}
          </button>
        </div>

        <button
          type="button"
          onClick={fitAllBuildings}
          className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 cursor-pointer"
        >
          Fit BVRIT Campus
        </button>
      </div>

      {/* Mode banner */}
      {(addVertexMode || pickTestPointMode) && (
        <div className="bg-amber-50 border-b border-amber-200 px-3 py-1.5 text-xs font-medium text-amber-800">
          {pickTestPointMode
            ? 'Click anywhere on the map to test that coordinate against BVRIT building geofences.'
            : 'Add Vertex Mode active: click on the map to append a new boundary point to the selected building.'}
        </div>
      )}

      <div ref={containerRef} className="h-[460px] w-full z-10" />
    </div>
  )
}
