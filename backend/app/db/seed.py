"""Initial bootstrap seed for BVRIT campus buildings, seminar halls, and provisioned accounts."""

from datetime import datetime, timezone
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.geofence import ValidationStatus
from app.models.user import UserRole

# Provisional BVRIT Campus Building Polygons ([latitude, longitude] Leaflet convention)
# Supplied by project owner. Do NOT silently alter, discard, or invent coordinates.
BVRIT_SEED_BUILDINGS = [
    {
        "code": "ELN",
        "name": "ELN Block",
        "color": "#2563EB",
        "enabled": True,
        "validation_status": ValidationStatus.NEEDS_VALIDATION.value,
        "coordinates": [
            [17.7249100356177, 78.25341116305985],
            [17.724906106238656, 78.25384604080995],
            [17.72448455014072, 78.25383397086925],
            [17.724489838294694, 78.25341061486031],
        ],
        "notes": "Provisional owner-supplied coordinates. Contains ELN Seminar Hall 1 and ELN Seminar Hall 2.",
    },
    {
        "code": "VISHWESHWARAYYA",
        "name": "Vishweshwarayya Block",
        "color": "#0EA5E9",
        "enabled": True,
        "validation_status": ValidationStatus.NEEDS_VALIDATION.value,
        "coordinates": [
            [17.72487278450003, 78.25402155163124],
            [17.72487242413467, 78.25437913589418],
            [17.724347075386213, 78.25437147880885],
            [17.72436170405711, 78.25400780376684],
        ],
        "notes": "Provisional owner-supplied coordinates.",
    },
    {
        "code": "APJ_ABDUL_KALAM",
        "name": "APJ Abdul Kalam Block",
        "color": "#10B981",
        "enabled": True,
        "validation_status": ValidationStatus.NEEDS_VALIDATION.value,
        "coordinates": [
            [17.724790051337816, 78.25456574752849],
            [17.72478092567601, 78.25494187280104],
            [17.72443244098472, 78.25492680313063],
            [17.72447331299493, 78.25456816361404],
        ],
        "notes": "Provisional owner-supplied coordinates.",
    },
    {
        "code": "ARYABHATTA",
        "name": "Aryabhatta Block",
        "color": "#F59E0B",
        "enabled": True,
        "validation_status": ValidationStatus.NEEDS_VALIDATION.value,
        "coordinates": [
            [17.724870057950202, 78.25513926413262],
            [17.724870057950202, 78.25549063683077],
            [17.724339791391838, 78.25547336885553],
            [17.724355759456802, 78.25512937556594],
        ],
        "notes": "Provisional owner-supplied coordinates. Contains Aryabhatta Seminar Hall 1 and Aryabhatta Seminar Hall 2.",
    },
    {
        "code": "BHASKARA",
        "name": "Bhaskara Block",
        "color": "#8B5CF6",
        "enabled": True,
        "validation_status": ValidationStatus.NEEDS_VALIDATION.value,
        "coordinates": [
            [17.724126862897165, 78.25537351386303],
            [17.724129699288923, 78.25554771134475],
            [17.723722676612784, 78.25555962228367],
            [17.72371416741806, 78.25539733574088],
        ],
        "notes": "Provisional owner-supplied coordinates.",
    },
    {
        "code": "CIVIL",
        "name": "Civil Block",
        "color": "#EF4444",
        "enabled": True,
        "validation_status": ValidationStatus.NEEDS_VALIDATION.value,
        "coordinates": [
            [17.725778255500803, 78.25728762497081],
            [17.725786764597554, 78.25743948944205],
            [17.725494361811375, 78.25745381653473],
            [17.72548797462611, 78.25730428338937],
        ],
        "notes": "Provisional owner-supplied coordinates.",
    },
]

BVRIT_SEED_SEMINAR_HALLS = {
    "ELN": ["ELN Seminar Hall 1", "ELN Seminar Hall 2"],
    "ARYABHATTA": ["Aryabhatta Seminar Hall 1", "Aryabhatta Seminar Hall 2"],
}


async def seed_initial_data(db: AsyncIOMotorDatabase) -> None:
    """Idempotently seed provisioned HOD/Admin accounts and the 6 BVRIT campus buildings."""
    settings = get_settings()
    now = datetime.now(timezone.utc)

    # 1. Provisioned HOD & System Admin accounts (never public student registration)
    provisioned_users = [
        {
            "email": settings.BOOTSTRAP_ADMIN_EMAIL.lower(),
            "full_name": "BVRIT System Administrator",
            "role": UserRole.ADMIN.value,
            "branch": None,
            "password_hash": hash_password(settings.BOOTSTRAP_ADMIN_PASSWORD),
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        },
        {
            "email": settings.BOOTSTRAP_HOD_EMAIL.lower(),
            "full_name": f"HOD - {settings.BOOTSTRAP_HOD_BRANCH}",
            "role": UserRole.HOD.value,
            "branch": settings.BOOTSTRAP_HOD_BRANCH,
            "password_hash": hash_password(settings.BOOTSTRAP_HOD_PASSWORD),
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        },
    ]

    for user in provisioned_users:
        existing = await db["users"].find_one({"email": user["email"]})
        if not existing:
            await db["users"].insert_one(user)

    # 2. Seed BVRIT campus buildings if collection is empty
    existing_count = await db["buildings"].count_documents({})
    if existing_count == 0:
        for b in BVRIT_SEED_BUILDINGS:
            doc = {
                **b,
                "created_at": now,
                "updated_at": now,
            }
            res = await db["buildings"].insert_one(doc)
            building_id = str(res.inserted_id)

            for hall_name in BVRIT_SEED_SEMINAR_HALLS.get(b["code"], []):
                await db["seminar_halls"].insert_one(
                    {
                        "building_id": building_id,
                        "name": hall_name,
                        "floor": None,
                        "capacity": None,
                        "polygon": [],
                        "beacon_uuids": [],
                        "wifi_bssids": [],
                        "indoor_hardware_configured": False,
                        "notes": "Indoor seminar hall coordinates/BLE/Wi-Fi metadata to be supplied later.",
                        "created_at": now,
                        "updated_at": now,
                    }
                )
