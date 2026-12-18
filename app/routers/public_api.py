"""Public REST API endpoints for catalog, availability, bookings, pickup, and enquiries."""

from __future__ import annotations

import json
import re
import urllib.parse
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import (
    Booking,
    CustomerEnquiry,
    PickupRequest,
    Service,
    ServicePrice,
    StoredImage,
    VehicleCategory,
)
from app.schemas import (
    BookingCreateRequest,
    EnquiryCreateRequest,
    StandalonePickupRequest,
)
from app.services.booking_service import (
    calculate_quote,
    create_booking_atomic,
    create_standalone_pickup_request,
    get_available_slots_for_date,
    get_business_settings,
    is_area_serviceable,
    serialize_business_settings,
    serialize_service_for_public,
)
from app.services.payment_service import get_enabled_payment_options

router = APIRouter(prefix="/api", tags=["public"])


def _build_whatsapp_url(whatsapp_number: str, message: str) -> Optional[str]:
    digits = "".join(ch for ch in (whatsapp_number or "") if ch.isdigit())
    if not digits:
        return None
    if len(digits) == 10:
        digits = f"91{digits}"
    return f"https://wa.me/{digits}?text={urllib.parse.quote(message)}"


def serialize_booking_detail(booking: Booking, biz_settings_dict: Dict[str, Any]) -> Dict[str, Any]:
    service_names = ", ".join(item.service_name_snapshot for item in booking.items)
    location_label = (
        f"Home Pickup ({booking.pickup_request.area_locality}, {booking.pickup_request.pin_code})"
        if booking.service_mode == "home_pickup" and booking.pickup_request
        else f"Visit Shop — {biz_settings_dict['full_address']}"
    )
    wa_message = (
        "Hello Baripada Car Spa, I would like to confirm my booking.\n\n"
        f"Booking Reference: {booking.booking_reference}\n"
        f"Service: {service_names}\n"
        f"Vehicle: {booking.vehicle_category.name}"
        + (f" ({booking.vehicle_make_model})" if booking.vehicle_make_model else "")
        + f"\nDate: {booking.appointment_date}\n"
        f"Time: {booking.appointment_time}\n"
        f"Location: {location_label}"
    )
    return {
        "id": booking.id,
        "booking_reference": booking.booking_reference,
        "status": booking.status,
        "appointment_date": booking.appointment_date,
        "appointment_time": booking.appointment_time,
        "service_mode": booking.service_mode,
        "vehicle_category": booking.vehicle_category.name if booking.vehicle_category else "",
        "vehicle_make_model": booking.vehicle_make_model,
        "customer_name": booking.customer.full_name if booking.customer else "",
        "customer_phone": booking.customer.phone if booking.customer else "",
        "customer_email": booking.customer.email if booking.customer else None,
        "items": [
            {
                "service_id": item.service_id,
                "service_name": item.service_name_snapshot,
                "unit_price": item.unit_price_snapshot,
                "duration_minutes": item.duration_minutes_snapshot,
            }
            for item in booking.items
        ],
        "service_subtotal": booking.service_subtotal,
        "pickup_charge": booking.pickup_charge,
        "total_amount": booking.total_amount,
        "has_placeholder_pricing": booking.has_placeholder_pricing,
        "payment_method": booking.payment_method,
        "payment_status": booking.payment_status,
        "customer_notes": booking.customer_notes,
        "pickup_request": (
            {
                "pickup_reference": booking.pickup_request.pickup_reference,
                "status": booking.pickup_request.status,
                "address_line": booking.pickup_request.address_line,
                "area_locality": booking.pickup_request.area_locality,
                "landmark": booking.pickup_request.landmark,
                "pin_code": booking.pickup_request.pin_code,
                "preferred_pickup_time": booking.pickup_request.preferred_pickup_time,
                "pickup_instructions": booking.pickup_request.pickup_instructions,
                "contact_phone": booking.pickup_request.contact_phone,
                "drop_off_address": booking.pickup_request.drop_off_address,
            }
            if booking.pickup_request
            else None
        ),
        "whatsapp_message": wa_message,
        "whatsapp_url": _build_whatsapp_url(biz_settings_dict.get("whatsapp_number", ""), wa_message),
        "created_at": booking.created_at.isoformat(),
    }


@router.get("/health")
def health_check(db: Session = Depends(get_db)) -> Dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection unavailable.",
        ) from exc
    return {"status": "ok", "database": "connected", "service": "Baripada Car Spa"}


_SAFE_MEDIA_RE = re.compile(r"^svc-[a-f0-9]{16}\.webp$")


@router.get("/media/{filename}")
def serve_stored_image(filename: str, db: Session = Depends(get_db)) -> Response:
    """Serve database-persisted service images uploaded via the admin dashboard."""
    if not _SAFE_MEDIA_RE.match(filename):
        raise HTTPException(status_code=404, detail="Image not found.")
    img = db.query(StoredImage).filter(StoredImage.filename == filename).first()
    if not img:
        raise HTTPException(status_code=404, detail="Image not found.")
    return Response(
        content=img.data,
        media_type=img.content_type,
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )


@router.get("/catalog")
def get_public_catalog(db: Session = Depends(get_db)) -> Dict[str, Any]:
    biz = serialize_business_settings(get_business_settings(db))
    vehicles = (
        db.query(VehicleCategory)
        .filter(VehicleCategory.is_active.is_(True))
        .order_by(VehicleCategory.sort_order.asc())
        .all()
    )
    services = (
        db.query(Service)
        .options(joinedload(Service.prices).joinedload(ServicePrice.vehicle_category))
        .filter(Service.is_active.is_(True))
        .order_by(Service.sort_order.asc(), Service.id.asc())
        .all()
    )
    return {
        "business": biz,
        "payment_options": get_enabled_payment_options(biz["payment_methods"]),
        "vehicle_categories": [
            {"id": v.id, "slug": v.slug, "name": v.name, "description": v.description}
            for v in vehicles
        ],
        "services": [serialize_service_for_public(s) for s in services],
    }


@router.get("/availability")
def check_date_availability(
    date: str = Query(..., description="Date in YYYY-MM-DD format"),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return get_available_slots_for_date(db, date, include_unavailable=False)


@router.get("/pickup/check-area")
def check_pickup_area(
    area_locality: str = Query(..., min_length=2),
    pin_code: str = Query(..., min_length=6, max_length=12),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    biz = get_business_settings(db)
    if not biz.home_pickup_enabled:
        return {"serviceable": False, "message": "Home pickup is currently disabled."}
    ok, msg = is_area_serviceable(biz, area_locality, pin_code)
    return {
        "serviceable": ok,
        "message": "Area is within our home pickup service zone." if ok else msg,
        "pickup_charge": biz.pickup_charge,
        "pickup_charge_is_placeholder": biz.pickup_charge_is_placeholder,
    }


@router.post("/quote")
def compute_authoritative_quote(
    payload: Dict[str, Any],
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    service_ids = payload.get("service_ids") or []
    vehicle_category_id = int(payload.get("vehicle_category_id") or 0)
    service_mode = str(payload.get("service_mode") or "shop_visit")
    target_date = payload.get("appointment_date")
    if service_mode not in {"shop_visit", "home_pickup"}:
        raise HTTPException(status_code=400, detail="Invalid service_mode.")
    return calculate_quote(
        db,
        [int(x) for x in service_ids],
        vehicle_category_id,
        service_mode,
        target_date=str(target_date).strip() if target_date else None,
    )


@router.post("/bookings", status_code=201)
def submit_booking(
    payload: BookingCreateRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    booking = create_booking_atomic(db, payload)
    loaded = (
        db.query(Booking)
        .options(
            joinedload(Booking.items),
            joinedload(Booking.customer),
            joinedload(Booking.vehicle_category),
            joinedload(Booking.pickup_request),
        )
        .filter(Booking.id == booking.id)
        .first()
    )
    biz = serialize_business_settings(get_business_settings(db))
    return serialize_booking_detail(loaded, biz)


@router.get("/bookings/{booking_reference}")
def lookup_booking_by_reference(
    booking_reference: str,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    booking = (
        db.query(Booking)
        .options(
            joinedload(Booking.items),
            joinedload(Booking.customer),
            joinedload(Booking.vehicle_category),
            joinedload(Booking.pickup_request),
        )
        .filter(Booking.booking_reference == booking_reference.strip().upper())
        .first()
    )
    if not booking:
        raise HTTPException(status_code=404, detail="Booking reference not found.")
    biz = serialize_business_settings(get_business_settings(db))
    return serialize_booking_detail(booking, biz)


@router.post("/pickup-requests", status_code=201)
def submit_standalone_pickup(
    payload: StandalonePickupRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    pickup = create_standalone_pickup_request(db, payload)
    biz = serialize_business_settings(get_business_settings(db))
    wa_msg = (
        "Hello Baripada Car Spa, I have requested Home Pickup & Drop-off.\n\n"
        f"Pickup Reference: {pickup.pickup_reference}\n"
        f"Date: {pickup.pickup_date}\n"
        f"Preferred Time: {pickup.preferred_pickup_time}\n"
        f"Area: {pickup.area_locality} ({pickup.pin_code})\n"
        f"Address: {pickup.address_line}"
    )
    return {
        "pickup_reference": pickup.pickup_reference,
        "status": pickup.status,
        "pickup_date": pickup.pickup_date,
        "preferred_pickup_time": pickup.preferred_pickup_time,
        "area_locality": pickup.area_locality,
        "pin_code": pickup.pin_code,
        "pickup_charge": pickup.pickup_charge,
        "pickup_charge_is_placeholder": biz["pickup_charge_is_placeholder"],
        "whatsapp_url": _build_whatsapp_url(biz.get("whatsapp_number", ""), wa_msg),
    }


@router.post("/enquiries", status_code=201)
def submit_contact_enquiry(
    payload: EnquiryCreateRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    enquiry = CustomerEnquiry(
        full_name=payload.full_name.strip(),
        phone=payload.phone,
        email=payload.email.strip() if payload.email else None,
        subject=payload.subject.strip(),
        message=payload.message.strip(),
        status="new",
    )
    db.add(enquiry)
    db.commit()
    db.refresh(enquiry)
    return {
        "id": enquiry.id,
        "message": "Thank you! Your enquiry has been received by Baripada Car Spa.",
    }
