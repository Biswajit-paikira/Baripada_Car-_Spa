"""Protected Administrator API endpoints."""

from __future__ import annotations

import json
import re
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile
from PIL import Image
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.config import BASE_DIR, get_settings
from app.database import get_db
from app.models import (
    Administrator,
    AppointmentSlot,
    Booking,
    BusinessSetting,
    Customer,
    CustomerEnquiry,
    PickupRequest,
    Service,
    ServicePrice,
    StoredImage,
    VehicleCategory,
)
from app.schemas import (
    AdminChangePasswordRequest,
    AdminLoginRequest,
    BookingStatusUpdateRequest,
    BusinessSettingsUpdateRequest,
    PickupStatusUpdateRequest,
    ServiceUpsertRequest,
    SlotBlockToggleRequest,
)
from app.security import (
    create_session_token,
    decode_session_token,
    hash_password,
    require_admin_api,
    verify_password,
)
from app.services.booking_service import (
    CANCELLED_OR_REJECTED,
    get_available_slots_for_date,
    get_business_settings,
    now_ist,
    serialize_business_settings,
    sync_slot_booked_count,
)

router = APIRouter(prefix="/api/admin", tags=["admin"])

UPLOAD_DIR = BASE_DIR / "app" / "static" / "assets" / "services" / "uploads"

_LOGIN_FAILURES: Dict[str, deque] = defaultdict(deque)
_LOGIN_WINDOW_SECONDS = 300
_LOGIN_MAX_FAILURES = 10


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return forwarded or (request.client.host if request.client else "unknown")


def _slugify(text_val: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text_val.lower()).strip("-")
    return slug or f"service-{secrets.token_hex(3)}"


@router.post("/login")
def admin_login(
    payload: AdminLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    ip = _client_ip(request)
    now_ts = time.monotonic()
    history = _LOGIN_FAILURES[ip]
    while history and now_ts - history[0] > _LOGIN_WINDOW_SECONDS:
        history.popleft()
    if len(history) >= _LOGIN_MAX_FAILURES:
        raise HTTPException(
            status_code=429,
            detail="Too many failed login attempts. Please wait a few minutes and try again.",
        )

    email = payload.email.lower().strip()
    admin = (
        db.query(Administrator)
        .filter(Administrator.email == email, Administrator.is_active.is_(True))
        .first()
    )
    if not admin or not verify_password(payload.password, admin.password_hash):
        history.append(now_ts)
        raise HTTPException(status_code=401, detail="Invalid administrator credentials.")

    history.clear()

    admin.last_login_at = datetime.now(timezone.utc)
    db.commit()

    settings = get_settings()
    token = create_session_token(admin.id, admin.email, admin.session_version)
    decoded = decode_session_token(token) or {}
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        httponly=True,
        samesite="lax",
        secure=(settings.app_env == "production"),
        max_age=settings.session_max_age_seconds,
        path="/",
    )
    return {
        "admin": {"id": admin.id, "name": admin.name, "email": admin.email},
        "csrf_token": decoded.get("csrf", ""),
    }


@router.post("/change-password")
def admin_change_password(
    payload: AdminChangePasswordRequest,
    response: Response,
    db: Session = Depends(get_db),
    admin: Administrator = Depends(require_admin_api),
) -> Dict[str, Any]:
    if not verify_password(payload.current_password, admin.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    if payload.new_password == payload.current_password:
        raise HTTPException(
            status_code=400,
            detail="New password must be different from your current password.",
        )

    admin.password_hash = hash_password(payload.new_password)
    admin.session_version += 1
    db.commit()
    db.refresh(admin)

    # Issue a fresh session for the active browser while invalidating all prior sessions.
    settings = get_settings()
    new_token = create_session_token(admin.id, admin.email, admin.session_version)
    decoded = decode_session_token(new_token) or {}
    response.set_cookie(
        key=settings.session_cookie_name,
        value=new_token,
        httponly=True,
        samesite="lax",
        secure=(settings.app_env == "production"),
        max_age=settings.session_max_age_seconds,
        path="/",
    )
    return {
        "message": "Password changed successfully. Other active admin sessions have been invalidated.",
        "csrf_token": decoded.get("csrf", ""),
    }


@router.post("/logout")
def admin_logout(response: Response, admin: Administrator = Depends(require_admin_api)) -> Dict[str, str]:
    settings = get_settings()
    response.delete_cookie(key=settings.session_cookie_name, path="/")
    return {"message": "Logged out successfully."}


@router.get("/me")
def admin_me(request: Request, admin: Administrator = Depends(require_admin_api)) -> Dict[str, Any]:
    return {
        "admin": {"id": admin.id, "name": admin.name, "email": admin.email},
        "csrf_token": getattr(request.state, "csrf_token", ""),
    }


@router.get("/overview")
def admin_overview(
    db: Session = Depends(get_db),
    admin: Administrator = Depends(require_admin_api),
) -> Dict[str, Any]:
    today_str = now_ist().strftime("%Y-%m-%d")
    total_bookings = db.query(Booking).count()
    todays_bookings = db.query(Booking).filter(Booking.appointment_date == today_str).count()
    pending_bookings = db.query(Booking).filter(Booking.status == "pending").count()
    confirmed_bookings = db.query(Booking).filter(Booking.status == "confirmed").count()
    completed_services = db.query(Booking).filter(Booking.status == "completed").count()
    pickup_requests = (
        db.query(PickupRequest)
        .filter(PickupRequest.status.notin_(["delivered", "cancelled"]))
        .count()
    )
    open_enquiries = db.query(CustomerEnquiry).filter(CustomerEnquiry.status == "new").count()

    recent = (
        db.query(Booking)
        .options(
            joinedload(Booking.customer),
            joinedload(Booking.vehicle_category),
            joinedload(Booking.items),
            joinedload(Booking.pickup_request),
        )
        .order_by(Booking.created_at.desc())
        .limit(10)
        .all()
    )
    return {
        "metrics": {
            "total_bookings": total_bookings,
            "todays_bookings": todays_bookings,
            "pending_bookings": pending_bookings,
            "confirmed_bookings": confirmed_bookings,
            "completed_services": completed_services,
            "pickup_requests": pickup_requests,
            "open_enquiries": open_enquiries,
        },
        "recent_bookings": [_serialize_admin_booking(b) for b in recent],
    }


def _serialize_admin_booking(b: Booking) -> Dict[str, Any]:
    return {
        "id": b.id,
        "booking_reference": b.booking_reference,
        "status": b.status,
        "appointment_date": b.appointment_date,
        "appointment_time": b.appointment_time,
        "service_mode": b.service_mode,
        "customer_name": b.customer.full_name if b.customer else "",
        "customer_phone": b.customer.phone if b.customer else "",
        "customer_email": b.customer.email if b.customer else None,
        "vehicle_category": b.vehicle_category.name if b.vehicle_category else "",
        "vehicle_make_model": b.vehicle_make_model,
        "items": [
            {
                "service_name": item.service_name_snapshot,
                "unit_price": item.unit_price_snapshot,
                "duration_minutes": item.duration_minutes_snapshot,
            }
            for item in b.items
        ],
        "service_subtotal": b.service_subtotal,
        "pickup_charge": b.pickup_charge,
        "total_amount": b.total_amount,
        "has_placeholder_pricing": b.has_placeholder_pricing,
        "payment_method": b.payment_method,
        "payment_status": b.payment_status,
        "customer_notes": b.customer_notes,
        "admin_notes": b.admin_notes,
        "pickup_request": (
            {
                "id": b.pickup_request.id,
                "pickup_reference": b.pickup_request.pickup_reference,
                "status": b.pickup_request.status,
                "address_line": b.pickup_request.address_line,
                "area_locality": b.pickup_request.area_locality,
                "landmark": b.pickup_request.landmark,
                "pin_code": b.pickup_request.pin_code,
                "preferred_pickup_time": b.pickup_request.preferred_pickup_time,
                "contact_phone": b.pickup_request.contact_phone,
                "pickup_instructions": b.pickup_request.pickup_instructions,
                "assigned_staff": b.pickup_request.assigned_staff,
            }
            if b.pickup_request
            else None
        ),
        "created_at": b.created_at.isoformat(),
    }


@router.get("/bookings")
def list_admin_bookings(
    q: Optional[str] = Query(default=None),
    date_filter: Optional[str] = Query(default=None, alias="date"),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    admin: Administrator = Depends(require_admin_api),
) -> Dict[str, Any]:
    query = (
        db.query(Booking)
        .join(Customer, Booking.customer_id == Customer.id)
        .options(
            joinedload(Booking.customer),
            joinedload(Booking.vehicle_category),
            joinedload(Booking.items),
            joinedload(Booking.pickup_request),
        )
    )
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Booking.booking_reference.ilike(term),
                Customer.full_name.ilike(term),
                Customer.phone.ilike(term),
            )
        )
    if date_filter and date_filter.strip():
        query = query.filter(Booking.appointment_date == date_filter.strip())
    if status_filter and status_filter.strip():
        query = query.filter(Booking.status == status_filter.strip())

    rows = query.order_by(Booking.appointment_date.desc(), Booking.created_at.desc()).all()
    return {"bookings": [_serialize_admin_booking(b) for b in rows]}


@router.patch("/bookings/{booking_id}")
def update_booking_status(
    booking_id: int,
    payload: BookingStatusUpdateRequest,
    db: Session = Depends(get_db),
    admin: Administrator = Depends(require_admin_api),
) -> Dict[str, Any]:
    booking = (
        db.query(Booking)
        .options(
            joinedload(Booking.customer),
            joinedload(Booking.vehicle_category),
            joinedload(Booking.items),
            joinedload(Booking.pickup_request),
        )
        .filter(Booking.id == booking_id)
        .first()
    )
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found.")

    old_status = booking.status
    new_status = payload.status

    # Re-activating a cancelled/rejected booking requires checking slot capacity
    if old_status in CANCELLED_OR_REJECTED and new_status not in CANCELLED_OR_REJECTED:
        avail = get_available_slots_for_date(db, booking.appointment_date, include_unavailable=True)
        slot_info = next(
            (s for s in avail["slots"] if s["start_time"] == booking.appointment_time), None
        )
        if not slot_info or slot_info["remaining"] <= 0:
            raise HTTPException(
                status_code=409,
                detail="Cannot re-activate booking: time slot has reached full capacity.",
            )

    booking.status = new_status
    if payload.payment_status is not None:
        booking.payment_status = payload.payment_status
    if payload.admin_notes is not None:
        booking.admin_notes = payload.admin_notes.strip()

    if booking.pickup_request and new_status in {"cancelled", "rejected"}:
        booking.pickup_request.status = "cancelled"

    db.flush()
    sync_slot_booked_count(db, booking.appointment_date, booking.appointment_time)
    db.commit()
    db.refresh(booking)
    return {"booking": _serialize_admin_booking(booking)}


@router.get("/services")
def list_admin_services(
    db: Session = Depends(get_db),
    admin: Administrator = Depends(require_admin_api),
) -> Dict[str, Any]:
    vehicles = db.query(VehicleCategory).order_by(VehicleCategory.sort_order.asc()).all()
    services = (
        db.query(Service)
        .options(joinedload(Service.prices))
        .order_by(Service.sort_order.asc(), Service.id.asc())
        .all()
    )
    return {
        "vehicle_categories": [
            {"id": v.id, "slug": v.slug, "name": v.name} for v in vehicles
        ],
        "services": [
            {
                "id": s.id,
                "slug": s.slug,
                "name": s.name,
                "category": s.category,
                "short_description": s.short_description,
                "description": s.description,
                "inclusions": json.loads(s.inclusions_json),
                "image_url": s.image_url,
                "estimated_duration_minutes": s.estimated_duration_minutes,
                "is_active": s.is_active,
                "is_featured": s.is_featured,
                "is_price_placeholder": s.is_price_placeholder,
                "promo_enabled": s.promo_enabled,
                "promo_label": s.promo_label,
                "promo_valid_from": s.promo_valid_from,
                "promo_valid_until": s.promo_valid_until,
                "sort_order": s.sort_order,
                "prices_by_category_id": {
                    p.vehicle_category_id: p.price for p in s.prices
                },
                "promo_prices_by_category_id": {
                    p.vehicle_category_id: p.promo_price for p in s.prices
                },
            }
            for s in services
        ],
    }


def _validate_promo_dates(valid_from: Optional[str], valid_until: Optional[str]) -> None:
    if valid_from and valid_until and valid_until < valid_from:
        raise HTTPException(
            status_code=400, detail="Offer end date cannot be earlier than start date."
        )


@router.post("/services", status_code=201)
def create_service(
    payload: ServiceUpsertRequest,
    db: Session = Depends(get_db),
    admin: Administrator = Depends(require_admin_api),
) -> Dict[str, Any]:
    _validate_promo_dates(payload.promo_valid_from, payload.promo_valid_until)
    base_slug = _slugify(payload.name)
    slug = base_slug
    if db.query(Service).filter(Service.slug == slug).first():
        slug = f"{base_slug}-{secrets.token_hex(2)}"

    svc = Service(
        slug=slug,
        name=payload.name.strip(),
        category=payload.category.strip(),
        short_description=payload.short_description.strip(),
        description=payload.description.strip(),
        inclusions_json=json.dumps([i.strip() for i in payload.inclusions if i.strip()]),
        image_url=payload.image_url.strip() or "/static/assets/services/foam-wash.webp",
        estimated_duration_minutes=payload.estimated_duration_minutes,
        is_active=payload.is_active,
        is_featured=payload.is_featured,
        is_price_placeholder=payload.is_price_placeholder,
        promo_enabled=payload.promo_enabled,
        promo_label=payload.promo_label.strip(),
        promo_valid_from=payload.promo_valid_from,
        promo_valid_until=payload.promo_valid_until,
        sort_order=payload.sort_order,
    )
    db.add(svc)
    db.flush()

    vehicles = db.query(VehicleCategory).all()
    for v in vehicles:
        price_val = int(payload.prices_by_category_id.get(v.id, 0))
        promo_val = payload.promo_prices_by_category_id.get(v.id)
        if price_val < 0 or (promo_val is not None and promo_val < 0):
            raise HTTPException(status_code=400, detail="Service price cannot be negative.")
        db.add(
            ServicePrice(
                service_id=svc.id,
                vehicle_category_id=v.id,
                price=price_val,
                promo_price=int(promo_val) if promo_val is not None else None,
                is_active=True,
            )
        )
    db.commit()
    return {"id": svc.id, "slug": svc.slug, "message": "Service created."}


@router.put("/services/{service_id}")
def update_service(
    service_id: int,
    payload: ServiceUpsertRequest,
    db: Session = Depends(get_db),
    admin: Administrator = Depends(require_admin_api),
) -> Dict[str, Any]:
    _validate_promo_dates(payload.promo_valid_from, payload.promo_valid_until)
    svc = db.query(Service).options(joinedload(Service.prices)).filter(Service.id == service_id).first()
    if not svc:
        raise HTTPException(status_code=404, detail="Service not found.")

    svc.name = payload.name.strip()
    svc.category = payload.category.strip()
    svc.short_description = payload.short_description.strip()
    svc.description = payload.description.strip()
    svc.inclusions_json = json.dumps([i.strip() for i in payload.inclusions if i.strip()])
    svc.image_url = payload.image_url.strip() or svc.image_url
    svc.estimated_duration_minutes = payload.estimated_duration_minutes
    svc.is_active = payload.is_active
    svc.is_featured = payload.is_featured
    svc.is_price_placeholder = payload.is_price_placeholder
    svc.promo_enabled = payload.promo_enabled
    svc.promo_label = payload.promo_label.strip()
    svc.promo_valid_from = payload.promo_valid_from
    svc.promo_valid_until = payload.promo_valid_until
    svc.sort_order = payload.sort_order

    existing_prices = {p.vehicle_category_id: p for p in svc.prices}
    for cat_id, price_val in payload.prices_by_category_id.items():
        promo_val = payload.promo_prices_by_category_id.get(cat_id)
        if price_val < 0 or (promo_val is not None and promo_val < 0):
            raise HTTPException(status_code=400, detail="Service price cannot be negative.")
        if cat_id in existing_prices:
            existing_prices[cat_id].price = int(price_val)
            existing_prices[cat_id].promo_price = int(promo_val) if promo_val is not None else None
            existing_prices[cat_id].is_active = True
        else:
            db.add(
                ServicePrice(
                    service_id=svc.id,
                    vehicle_category_id=cat_id,
                    price=int(price_val),
                    promo_price=int(promo_val) if promo_val is not None else None,
                    is_active=True,
                )
            )
    db.commit()
    return {"id": svc.id, "message": "Service updated."}


@router.delete("/services/{service_id}")
def delete_or_deactivate_service(
    service_id: int,
    db: Session = Depends(get_db),
    admin: Administrator = Depends(require_admin_api),
) -> Dict[str, Any]:
    svc = db.query(Service).filter(Service.id == service_id).first()
    if not svc:
        raise HTTPException(status_code=404, detail="Service not found.")
    svc.is_active = False
    db.commit()
    return {"id": svc.id, "message": "Service deactivated."}


@router.post("/services/upload-image")
async def upload_service_image(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    admin: Administrator = Depends(require_admin_api),
) -> Dict[str, str]:
    raw = await file.read()
    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image size must be under 5 MB.")
    try:
        img = Image.open(BytesIO(raw)).convert("RGB")
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid image.") from exc

    max_w = 960
    if img.width > max_w:
        img = img.resize((max_w, int(max_w * img.height / img.width)), Image.Resampling.LANCZOS)

    out_buf = BytesIO()
    img.save(out_buf, "WEBP", quality=82, method=6)
    webp_bytes = out_buf.getvalue()
    filename = f"svc-{secrets.token_hex(8)}.webp"

    db.add(
        StoredImage(
            filename=filename,
            content_type="image/webp",
            data=webp_bytes,
            size_bytes=len(webp_bytes),
        )
    )
    db.commit()
    return {"image_url": f"/api/media/{filename}"}


@router.get("/pickups")
def list_pickup_requests(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    admin: Administrator = Depends(require_admin_api),
) -> Dict[str, Any]:
    query = (
        db.query(PickupRequest)
        .options(
            joinedload(PickupRequest.customer),
            joinedload(PickupRequest.vehicle_category),
            joinedload(PickupRequest.booking),
        )
    )
    if status_filter and status_filter.strip():
        query = query.filter(PickupRequest.status == status_filter.strip())
    rows = query.order_by(PickupRequest.pickup_date.desc(), PickupRequest.created_at.desc()).all()
    return {
        "pickups": [
            {
                "id": p.id,
                "pickup_reference": p.pickup_reference,
                "booking_reference": p.booking.booking_reference if p.booking else None,
                "customer_name": p.customer.full_name if p.customer else "",
                "contact_phone": p.contact_phone,
                "vehicle_category": p.vehicle_category.name if p.vehicle_category else "",
                "vehicle_make_model": p.vehicle_make_model,
                "pickup_date": p.pickup_date,
                "preferred_pickup_time": p.preferred_pickup_time,
                "address_line": p.address_line,
                "area_locality": p.area_locality,
                "landmark": p.landmark,
                "pin_code": p.pin_code,
                "drop_off_address": p.drop_off_address,
                "pickup_instructions": p.pickup_instructions,
                "pickup_charge": p.pickup_charge,
                "status": p.status,
                "assigned_staff": p.assigned_staff,
                "admin_notes": p.admin_notes,
                "created_at": p.created_at.isoformat(),
            }
            for p in rows
        ]
    }


@router.patch("/pickups/{pickup_id}")
def update_pickup_status(
    pickup_id: int,
    payload: PickupStatusUpdateRequest,
    db: Session = Depends(get_db),
    admin: Administrator = Depends(require_admin_api),
) -> Dict[str, Any]:
    p = db.query(PickupRequest).filter(PickupRequest.id == pickup_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Pickup request not found.")
    p.status = payload.status
    if payload.assigned_staff is not None:
        p.assigned_staff = payload.assigned_staff.strip()
    if payload.admin_notes is not None:
        p.admin_notes = payload.admin_notes.strip()
    db.commit()
    return {"id": p.id, "status": p.status, "assigned_staff": p.assigned_staff}


@router.get("/slots")
def get_admin_slots(
    date: str = Query(...),
    db: Session = Depends(get_db),
    admin: Administrator = Depends(require_admin_api),
) -> Dict[str, Any]:
    return get_available_slots_for_date(db, date, include_unavailable=True)


@router.post("/slots/toggle")
def toggle_slot_block(
    payload: SlotBlockToggleRequest,
    db: Session = Depends(get_db),
    admin: Administrator = Depends(require_admin_api),
) -> Dict[str, Any]:
    biz = get_business_settings(db)
    slot = (
        db.query(AppointmentSlot)
        .filter(
            AppointmentSlot.slot_date == payload.slot_date,
            AppointmentSlot.start_time == payload.start_time,
        )
        .first()
    )
    if not slot:
        avail = get_available_slots_for_date(db, payload.slot_date, include_unavailable=True)
        match = next((s for s in avail["slots"] if s["start_time"] == payload.start_time), None)
        if not match:
            raise HTTPException(status_code=400, detail="Invalid slot date/time for configured hours.")
        slot = AppointmentSlot(
            slot_date=payload.slot_date,
            start_time=match["start_time"],
            end_time=match["end_time"],
            capacity=payload.capacity or biz.slot_capacity,
            booked_count=match["booked_count"],
            is_blocked=payload.is_blocked,
            notes=payload.notes.strip(),
        )
        db.add(slot)
    else:
        slot.is_blocked = payload.is_blocked
        if payload.capacity is not None:
            slot.capacity = payload.capacity
        slot.notes = payload.notes.strip()
    db.commit()
    return {"message": "Slot updated."}


@router.get("/settings")
def get_admin_settings(
    db: Session = Depends(get_db),
    admin: Administrator = Depends(require_admin_api),
) -> Dict[str, Any]:
    return serialize_business_settings(get_business_settings(db))


@router.put("/settings")
def update_admin_settings(
    payload: BusinessSettingsUpdateRequest,
    db: Session = Depends(get_db),
    admin: Administrator = Depends(require_admin_api),
) -> Dict[str, Any]:
    biz = get_business_settings(db)
    biz.business_name = payload.business_name.strip()
    biz.tagline = payload.tagline.strip()
    biz.address = payload.address.strip()
    biz.pin_code = payload.pin_code.strip()
    biz.google_maps_url = payload.google_maps_url.strip()
    biz.latitude = payload.latitude
    biz.longitude = payload.longitude
    biz.phone_primary = payload.phone_primary.strip()
    biz.phone_secondary = payload.phone_secondary.strip()
    biz.whatsapp_number = payload.whatsapp_number.strip()
    biz.email = payload.email.strip()
    biz.opening_hours_json = json.dumps(payload.opening_hours)
    biz.holidays_json = json.dumps(payload.holidays)
    biz.slot_duration_minutes = payload.slot_duration_minutes
    biz.slot_capacity = payload.slot_capacity
    biz.booking_lead_hours = payload.booking_lead_hours
    biz.max_advance_days = payload.max_advance_days
    biz.allow_multi_service = payload.allow_multi_service
    biz.home_pickup_enabled = payload.home_pickup_enabled
    biz.pickup_charge = payload.pickup_charge
    biz.pickup_charge_is_placeholder = payload.pickup_charge_is_placeholder
    biz.pickup_min_order_amount = payload.pickup_min_order_amount
    biz.pickup_areas_json = json.dumps(payload.pickup_areas)
    biz.pickup_availability_note = payload.pickup_availability_note.strip()
    biz.payment_methods_json = json.dumps(payload.payment_methods)
    biz.hours_is_placeholder = payload.hours_is_placeholder
    db.commit()
    db.refresh(biz)
    return {"settings": serialize_business_settings(biz), "message": "Business settings saved."}


@router.get("/enquiries")
def list_enquiries(
    db: Session = Depends(get_db),
    admin: Administrator = Depends(require_admin_api),
) -> Dict[str, Any]:
    rows = db.query(CustomerEnquiry).order_by(CustomerEnquiry.created_at.desc()).all()
    return {
        "enquiries": [
            {
                "id": e.id,
                "full_name": e.full_name,
                "phone": e.phone,
                "email": e.email,
                "subject": e.subject,
                "message": e.message,
                "status": e.status,
                "admin_notes": e.admin_notes,
                "created_at": e.created_at.isoformat(),
            }
            for e in rows
        ]
    }


@router.patch("/enquiries/{enquiry_id}")
def update_enquiry_status(
    enquiry_id: int,
    payload: Dict[str, str],
    db: Session = Depends(get_db),
    admin: Administrator = Depends(require_admin_api),
) -> Dict[str, Any]:
    e = db.query(CustomerEnquiry).filter(CustomerEnquiry.id == enquiry_id).first()
    if not e:
        raise HTTPException(status_code=404, detail="Enquiry not found.")
    new_status = payload.get("status", e.status)
    if new_status not in {"new", "contacted", "resolved"}:
        raise HTTPException(status_code=400, detail="Invalid enquiry status.")
    e.status = new_status
    if "admin_notes" in payload:
        e.admin_notes = payload["admin_notes"].strip()
    db.commit()
    return {"id": e.id, "status": e.status}
