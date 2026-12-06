"""Pydantic models for BVRIT campus buildings, geofence polygons, and indoor seminar halls."""

from datetime import datetime
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator


class ValidationStatus(str, Enum):
    DRAFT = "Draft"
    NEEDS_VALIDATION = "Needs validation"
    VERIFIED = "Verified"
    ACTIVE = "Active"


class LatLngPoint(BaseModel):
    """Coordinate in Leaflet [latitude, longitude] convention."""

    lat: float = Field(..., ge=-90.0, le=90.0)
    lng: float = Field(..., ge=-180.0, le=180.0)


class SeminarHallBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    floor: Optional[str] = Field(default=None, max_length=40)
    capacity: Optional[int] = Field(default=None, ge=1, le=2000)
    # Optional sub-zone polygon inside the building (supplied later when surveyed)
    polygon: List[LatLngPoint] = Field(default_factory=list)
    # Extensible indoor proximity placeholders (BLE beacons / managed Wi-Fi BSSIDs)
    beacon_uuids: List[str] = Field(default_factory=list)
    wifi_bssids: List[str] = Field(default_factory=list)
    indoor_hardware_configured: bool = False
    notes: Optional[str] = Field(
        default="GPS alone cannot reliably distinguish indoor seminar halls; requires BLE beacons or managed Wi-Fi.",
        max_length=500,
    )


class SeminarHallCreate(SeminarHallBase):
    building_id: str


class SeminarHallOut(SeminarHallBase):
    id: str
    building_id: str
    created_at: datetime
    updated_at: datetime


class BuildingBase(BaseModel):
    code: str = Field(..., min_length=2, max_length=32)
    name: str = Field(..., min_length=2, max_length=120)
    color: str = Field(default="#2563EB", pattern=r"^#[0-9A-Fa-f]{6}$")
    enabled: bool = True
    validation_status: ValidationStatus = ValidationStatus.NEEDS_VALIDATION
    # Stored as [lat, lng] pairs matching Leaflet convention
    coordinates: List[List[float]] = Field(..., min_length=3)
    notes: Optional[str] = Field(default=None, max_length=500)

    @field_validator("coordinates")
    @classmethod
    def validate_coordinates(cls, coords: List[List[float]]) -> List[List[float]]:
        if len(coords) < 3:
            raise ValueError("A building polygon must have at least 3 vertices.")
        for pt in coords:
            if len(pt) != 2:
                raise ValueError("Each coordinate must be a [lat, lng] pair.")
            lat, lng = pt
            if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0):
                raise ValueError(f"Coordinate out of bounds: [{lat}, {lng}]")
        return coords


class BuildingCreate(BuildingBase):
    pass


class BuildingUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    color: Optional[str] = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    enabled: Optional[bool] = None
    validation_status: Optional[ValidationStatus] = None
    coordinates: Optional[List[List[float]]] = None
    notes: Optional[str] = Field(default=None, max_length=500)


class GeometryCheckOut(BaseModel):
    is_valid: bool
    has_self_intersection: bool
    overlapping_building_codes: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class BuildingOut(BuildingBase):
    id: str
    geojson: dict
    geometry_check: GeometryCheckOut
    seminar_halls: List[SeminarHallOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class CoordinateTestRequest(BaseModel):
    lat: float = Field(..., ge=-90.0, le=90.0)
    lng: float = Field(..., ge=-180.0, le=180.0)
    accuracy_meters: Optional[float] = Field(default=None, ge=0.0, le=5000.0)


class CoordinateTestResult(BaseModel):
    lat: float
    lng: float
    accuracy_meters: Optional[float] = None
    accuracy_acceptable: bool
    accuracy_warning: Optional[str] = None
    matched_buildings: List[str]
    matched_building_names: List[str]
    inside_any_building: bool
    checked_only_enabled: bool = False
    status_label: str


class GeofenceImportBuilding(BaseModel):
    code: str
    name: str
    color: str = "#2563EB"
    enabled: bool = True
    validation_status: ValidationStatus = ValidationStatus.DRAFT
    coordinates: List[List[float]]
    notes: Optional[str] = None


class GeofenceImportPayload(BaseModel):
    buildings: List[GeofenceImportBuilding]
    replace_existing: bool = False
