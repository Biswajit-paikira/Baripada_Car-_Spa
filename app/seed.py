"""Idempotent initial database seeding for Baripada Car Spa."""

from __future__ import annotations

import json
import secrets
from typing import Dict, List

from sqlalchemy.orm import Session

from app.config import BASE_DIR, get_settings
from app.models import (
    Administrator,
    BusinessSetting,
    Service,
    ServicePrice,
    VehicleCategory,
)
from app.security import hash_password

OFFICIAL_MAPS_URL = "https://maps.app.goo.gl/tSG5uEK2TqWcTmBv6"

DEFAULT_OPENING_HOURS = {
    "monday": {"open": "08:00", "close": "21:00", "is_open": True},
    "tuesday": {"open": "08:00", "close": "21:00", "is_open": True},
    "wednesday": {"open": "08:00", "close": "21:00", "is_open": True},
    "thursday": {"open": "08:00", "close": "21:00", "is_open": True},
    "friday": {"open": "08:00", "close": "21:00", "is_open": True},
    "saturday": {"open": "08:00", "close": "21:00", "is_open": True},
    "sunday": {"open": "08:00", "close": "21:00", "is_open": True},
}

DEFAULT_PICKUP_AREAS = [
    {"area": "Kusta Ashram Chak (Near Shop)", "pin_code": "757002", "active": True},
    {"area": "Bhanjpur", "pin_code": "757002", "active": True},
    {"area": "Takhatpur", "pin_code": "757002", "active": True},
    {"area": "Station Bazar / Baripada Town", "pin_code": "757002", "active": True},
    {"area": "Madhuban", "pin_code": "757002", "active": True},
    {"area": "Baghra Road", "pin_code": "757002", "active": True},
]

DEFAULT_VEHICLE_CATEGORIES = [
    {
        "slug": "hatchback",
        "name": "Hatchback",
        "description": "Compact cars (e.g., Swift, i20, Baleno, Tiago, Alto)",
        "sort_order": 1,
    },
    {
        "slug": "sedan",
        "name": "Sedan",
        "description": "Three-box sedans (e.g., Dzire, City, Verna, Ciaz, Slavia)",
        "sort_order": 2,
    },
    {
        "slug": "suv",
        "name": "SUV / MUV",
        "description": "Compact & full-size SUVs (e.g., Creta, Nexon, Scorpio, Innova, XUV700)",
        "sort_order": 3,
    },
    {
        "slug": "luxury",
        "name": "Luxury Vehicle",
        "description": "Premium & luxury sedans/SUVs (e.g., BMW, Mercedes, Audi, Fortuner)",
        "sort_order": 4,
    },
    {
        "slug": "other",
        "name": "Other / Two-Wheeler",
        "description": "Two-wheelers, bikes, or other vehicles (confirm exact model in notes)",
        "sort_order": 5,
    },
]

# Editable service catalog. Initial flyer promotional rates (Full Car Wash ₹280,
# Bike Wash ₹70) are configured as toggleable promotional offers and remain fully
# editable from the Admin Dashboard.
DEFAULT_SERVICES: List[dict] = [
    {
        "slug": "full-car-wash",
        "name": "Full Car Wash",
        "category": "Complete Wash",
        "short_description": "Complete exterior high-pressure wash, interior vacuuming, mat wash and spotless microfiber finish.",
        "description": "Full inside-and-out car wash covering pressurized exterior wash, wheel & arch cleaning, interior cabin vacuuming, floor mat wash and dashboard wipe-down.",
        "inclusions": [
            "High-pressure exterior body & wheel rinse",
            "Shampoo wash & microfiber dry",
            "Interior cabin & mat vacuuming",
            "Dashboard & glass wipe-down",
        ],
        "image_url": "/static/assets/services/exterior-wash.webp",
        "estimated_duration_minutes": 45,
        "is_featured": True,
        "is_price_placeholder": False,
        "promo_enabled": True,
        "promo_label": "Initial Promotional Offer",
        "sort_order": 1,
        "prices": {"hatchback": 450, "sedan": 500, "suv": 600, "luxury": 800, "other": 350},
        "promo_prices": {"hatchback": 280, "sedan": 280, "suv": 280, "luxury": 280, "other": 280},
    },
    {
        "slug": "bike-wash",
        "name": "Bike Wash",
        "category": "Two-Wheeler Care",
        "short_description": "High-pressure rinse, foam shampoo wash, chain-area degrease rinse and dry finish for bikes & scooters.",
        "description": "Focused two-wheeler wash designed to safely clean fairings, tank, engine fins, alloys and mudguards without harming electricals.",
        "inclusions": [
            "Pre-wash mud & grime rinse",
            "Foam shampoo body wash",
            "Alloy, rim & mudguard clean",
            "Air & microfiber dry",
        ],
        "image_url": "/static/assets/services/foam-wash.webp",
        "estimated_duration_minutes": 20,
        "is_featured": True,
        "is_price_placeholder": False,
        "promo_enabled": True,
        "promo_label": "Initial Promotional Offer",
        "sort_order": 2,
        "prices": {"hatchback": 120, "sedan": 120, "suv": 120, "luxury": 120, "other": 120},
        "promo_prices": {"hatchback": 70, "sedan": 70, "suv": 70, "luxury": 70, "other": 70},
    },
    {
        "slug": "basic-exterior-wash",
        "name": "Basic Exterior Wash",
        "category": "Exterior Wash",
        "short_description": "High-pressure rinse, exterior shampoo wash, wheel cleaning and spotless microfiber dry.",
        "description": "Thorough exterior body rinse to loosen mud and road grime, followed by pH-balanced wash shampoo, alloy & tyre wash, and streak-free microfiber drying.",
        "inclusions": [
            "High-pressure underbody & wheel arch rinse",
            "pH-neutral body shampoo wash",
            "Tyre & rim degreasing rinse",
            "Microfiber towel hand dry",
        ],
        "image_url": "/static/assets/services/exterior-wash.webp",
        "estimated_duration_minutes": 30,
        "is_featured": True,
        "is_price_placeholder": True,
        "promo_enabled": False,
        "promo_label": "",
        "sort_order": 3,
        "prices": {"hatchback": 249, "sedan": 299, "suv": 349, "luxury": 499, "other": 199},
        "promo_prices": {},
    },
    {
        "slug": "foam-wash",
        "name": "Snow Foam Wash",
        "category": "Foam Wash",
        "short_description": "Dense snow-foam blanket to lift stubborn dirt gently without swirl marks.",
        "description": "Rich high-lubricity snow foam applied via pressurized foam cannon to safely encapsulate dust and road film before soft-mitt contact wash and hydro-rinse.",
        "inclusions": [
            "Pre-wash pressure dirt release",
            "Thick snow-foam cannon blanket",
            "Two-bucket microfiber mitt wash",
            "Tyre dressing & glass wipe",
        ],
        "image_url": "/static/assets/services/foam-wash.webp",
        "estimated_duration_minutes": 45,
        "is_featured": True,
        "is_price_placeholder": True,
        "promo_enabled": False,
        "promo_label": "",
        "sort_order": 4,
        "prices": {"hatchback": 349, "sedan": 399, "suv": 499, "luxury": 699, "other": 249},
        "promo_prices": {},
    },
    {
        "slug": "complete-car-cleaning",
        "name": "Complete Car Cleaning",
        "category": "Complete Care",
        "short_description": "End-to-end exterior foam wash, underbody rinse, deep vacuum and interior sanitization.",
        "description": "Comprehensive inside-out car spa treatment designed for dusty highways and monsoon driving, leaving exterior paintwork gleaming and the cabin fresh.",
        "inclusions": [
            "Snow foam exterior wash & underbody rinse",
            "Detailed interior vacuum & mat wash",
            "AC vent & dashboard detailing",
            "Door jambs & boot cavity cleaning",
            "Tyre & exterior plastic trim dressing",
        ],
        "image_url": "/static/assets/services/foam-wash.webp",
        "estimated_duration_minutes": 75,
        "is_featured": True,
        "is_price_placeholder": True,
        "promo_enabled": False,
        "promo_label": "",
        "sort_order": 5,
        "prices": {"hatchback": 599, "sedan": 699, "suv": 849, "luxury": 1099, "other": 499},
        "promo_prices": {},
    },
    {
        "slug": "interior-deep-cleaning",
        "name": "Interior Deep Cleaning",
        "category": "Interior Care",
        "short_description": "Intensive upholstery, roof liner, carpet, leather/fabric seat and trim restoration.",
        "description": "Deep-extraction interior spa targeting stains, odors and embedded dust across seats, carpets, headliner, door panels, AC vents and steering surfaces.",
        "inclusions": [
            "Deep seat & upholstery stain treatment",
            "Roof liner & carpet cleaning",
            "Leather conditioning / fabric refresh",
            "AC vent brush detailing & odor neutralization",
        ],
        "image_url": "/static/assets/services/interior-care.webp",
        "estimated_duration_minutes": 90,
        "is_featured": True,
        "is_price_placeholder": True,
        "promo_enabled": False,
        "promo_label": "",
        "sort_order": 6,
        "prices": {"hatchback": 799, "sedan": 899, "suv": 1099, "luxury": 1499, "other": 699},
        "promo_prices": {},
    },
    {
        "slug": "interior-vacuum-cleaning",
        "name": "Interior Vacuum Cleaning",
        "category": "Interior Care",
        "short_description": "Fast, thorough cabin dry-vacuuming, mat dusting and dashboard surface refresh.",
        "description": "Focused interior refresh for busy weekdays: high-suction crevice vacuuming across seats, footwells, rails and boot space with glass and dash wipe-down.",
        "inclusions": [
            "High-suction cabin & crevice vacuum",
            "Boot space vacuuming",
            "Floor mat dusting & wipe",
            "Dashboard & mirror wipe-down",
        ],
        "image_url": "/static/assets/services/interior-care.webp",
        "estimated_duration_minutes": 25,
        "is_featured": False,
        "is_price_placeholder": True,
        "promo_enabled": False,
        "promo_label": "",
        "sort_order": 7,
        "prices": {"hatchback": 199, "sedan": 229, "suv": 279, "luxury": 349, "other": 149},
        "promo_prices": {},
    },
    {
        "slug": "car-polishing",
        "name": "Car Polishing & Wax",
        "category": "Polishing",
        "short_description": "Machine-assisted rubbing polish and protective wax for deep gloss and swirl reduction.",
        "description": "Multi-stage paint cleansing, rubbing polish to reduce light oxidation and minor swirl marks, finished with high-gloss protective wax.",
        "inclusions": [
            "Pre-polish exterior foam wash & clay prep",
            "Machine rubbing polish for swirl reduction",
            "High-gloss protective wax application",
            "Chrome & headlight clarity buff",
        ],
        "image_url": "/static/assets/services/polishing.webp",
        "estimated_duration_minutes": 120,
        "is_featured": False,
        "is_price_placeholder": True,
        "promo_enabled": False,
        "promo_label": "",
        "sort_order": 8,
        "prices": {"hatchback": 1199, "sedan": 1399, "suv": 1699, "luxury": 2199, "other": 999},
        "promo_prices": {},
    },
    {
        "slug": "premium-car-detailing",
        "name": "Premium Car Detailing",
        "category": "Detailing",
        "short_description": "Full exterior paint correction, interior deep spa, engine bay dressing and gloss protection.",
        "description": "Our flagship studio detailing package combining multi-step exterior restoration, thorough interior deep cleaning, engine bay dressing and durable paint sealant.",
        "inclusions": [
            "Snow foam wash & paint decontamination",
            "Multi-stage machine polish & sealant",
            "Complete interior deep cleaning",
            "Engine bay safe cleaning & dressing",
            "Alloy wheel, glass & trim restoration",
        ],
        "image_url": "/static/assets/services/polishing.webp",
        "estimated_duration_minutes": 180,
        "is_featured": False,
        "is_price_placeholder": True,
        "promo_enabled": False,
        "promo_label": "",
        "sort_order": 9,
        "prices": {"hatchback": 2199, "sedan": 2499, "suv": 2999, "luxury": 3799, "other": 1799},
        "promo_prices": {},
    },
    {
        "slug": "steam-wash-custom-care",
        "name": "Steam Car Wash & Add-On Care",
        "category": "Custom Services",
        "short_description": "High-temperature steam sanitization for cabin surfaces, AC vents and exterior detailing.",
        "description": "Eco-conscious water-saving steam treatment ideal for sanitizing upholstery, child seats, AC ducts and tough grime. Fully customizable per owner configuration.",
        "inclusions": [
            "Water-saving pressurized steam clean",
            "AC duct & cabin sanitization",
            "Targeted grime & grease removal",
        ],
        "image_url": "/static/assets/services/hero-bay.webp",
        "estimated_duration_minutes": 45,
        "is_featured": False,
        "is_price_placeholder": True,
        "promo_enabled": False,
        "promo_label": "",
        "sort_order": 10,
        "prices": {"hatchback": 499, "sedan": 549, "suv": 649, "luxury": 899, "other": 399},
        "promo_prices": {},
    },
]


def seed_database(db: Session) -> None:
    """Seed business settings, vehicle categories, default services, and initial admin if missing."""
    settings = get_settings()

    # 1. Business Settings
    biz = db.query(BusinessSetting).filter(BusinessSetting.id == 1).first()
    if not biz:
        biz = BusinessSetting(
            id=1,
            business_name="Baripada Car Spa",
            tagline="Drive Clean, Drive Elite!",
            address="Kusta Ashram Chak, Baripada, Odisha",
            pin_code="757002",
            google_maps_url=OFFICIAL_MAPS_URL,
            latitude=21.9583181,
            longitude=86.7488477,
            phone_primary="9040071761",
            phone_secondary="",
            whatsapp_number="9040071761",
            email="",
            opening_hours_json=json.dumps(DEFAULT_OPENING_HOURS),
            holidays_json=json.dumps([]),
            slot_duration_minutes=60,
            slot_capacity=2,
            booking_lead_hours=1,
            max_advance_days=30,
            allow_multi_service=True,
            home_pickup_enabled=True,
            pickup_charge=0,
            pickup_charge_is_placeholder=True,
            pickup_min_order_amount=0,
            pickup_areas_json=json.dumps(DEFAULT_PICKUP_AREAS),
            pickup_availability_note=(
                "Configurable Baripada service areas (PIN 757002). Pickup charge & zones can be updated in Admin Settings."
            ),
            payment_methods_json=json.dumps(
                {
                    "pay_at_shop": True,
                    "pay_after_service": True,
                    "advance_payment": False,
                }
            ),
            testimonials_json=json.dumps([]),
            hours_is_placeholder=False,
        )
        db.add(biz)
        db.flush()

    # 2. Vehicle Categories
    categories_by_slug: Dict[str, VehicleCategory] = {
        c.slug: c for c in db.query(VehicleCategory).all()
    }
    for cat_data in DEFAULT_VEHICLE_CATEGORIES:
        if cat_data["slug"] not in categories_by_slug:
            cat = VehicleCategory(**cat_data, is_active=True)
            db.add(cat)
            db.flush()
            categories_by_slug[cat.slug] = cat

    # 3. Services & Per-Vehicle Prices (only seed if services table is empty)
    if db.query(Service).count() == 0:
        for svc_data in DEFAULT_SERVICES:
            svc = Service(
                slug=svc_data["slug"],
                name=svc_data["name"],
                category=svc_data["category"],
                short_description=svc_data["short_description"],
                description=svc_data["description"],
                inclusions_json=json.dumps(svc_data["inclusions"]),
                image_url=svc_data["image_url"],
                estimated_duration_minutes=svc_data["estimated_duration_minutes"],
                is_active=True,
                is_featured=svc_data["is_featured"],
                is_price_placeholder=svc_data["is_price_placeholder"],
                promo_enabled=svc_data.get("promo_enabled", False),
                promo_label=svc_data.get("promo_label", ""),
                sort_order=svc_data["sort_order"],
            )
            db.add(svc)
            db.flush()
            promo_map = svc_data.get("promo_prices", {})
            for v_slug, price_val in svc_data["prices"].items():
                v_cat = categories_by_slug.get(v_slug)
                if v_cat:
                    db.add(
                        ServicePrice(
                            service_id=svc.id,
                            vehicle_category_id=v_cat.id,
                            price=price_val,
                            promo_price=promo_map.get(v_slug),
                            is_active=True,
                        )
                    )

    # 4. Initial Administrator (only when zero admins exist)
    if db.query(Administrator).count() == 0:
        password = settings.admin_initial_password.strip()
        generated = False
        if settings.app_env == "production":
            if not password or password == "ChangeMe@2026!":
                raise RuntimeError(
                    "ADMIN_INITIAL_PASSWORD must be set to a strong unique password in production before first boot."
                )
        elif not password:
            password = secrets.token_urlsafe(14)
            generated = True
        admin = Administrator(
            name=settings.admin_initial_name,
            email=settings.admin_initial_email.lower().strip(),
            password_hash=hash_password(password),
            is_active=True,
        )
        db.add(admin)
        db.flush()
        if generated and settings.app_env != "production":
            cred_file = BASE_DIR / "data" / "initial_admin_credentials.txt"
            cred_file.parent.mkdir(parents=True, exist_ok=True)
            cred_file.write_text(
                f"Initial Admin Email: {admin.email}\nInitial Admin Password: {password}\n",
                encoding="utf-8",
            )
            cred_file.chmod(0o600)

    db.commit()
