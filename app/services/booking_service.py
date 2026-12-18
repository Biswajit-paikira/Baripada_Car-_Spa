"""Authoritative availability, pricing, booking, and pickup domain logic."""

from __future__ import annotations

import json
import secrets
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session, joinedload

from app.models import (
    AppointmentSlot,
    Booking,
    BookingItem,
    BusinessSetting,
    Customer,
    PaymentRecord,
    PickupRequest,
    Service,
    ServicePrice,
    VehicleCategory,
)
from app.schemas import BookingCreateRequest, StandalonePickupRequest

IST = timezone(timedelta(hours=5, minutes=30))
ACTIVE_BOOKING_STATUSES = {"pending", "confirmed", "in_progress", "completed"}
CANCELLED_OR_REJECTED = {"cancelled", "rejected"}


def now_ist() -> datetime:
    """Current local time in Baripada, Odisha (IST)."""
    return datetime.now(IST)


def get_business_settings(db: Session) -> BusinessSetting:
    """Fetch singleton BusinessSetting row."""
    biz = db.query(BusinessSetting).filter(BusinessSetting.id == 1).first()
    if not biz:
        raise HTTPException(status_code=500, detail="Business settings not initialized.")
    return biz


def _format_12h(hhmm: str) -> str:
    """Format HH:MM into readable 12-hour clock string like 8:00 AM."""
    hh, mm = [int(p) for p in hhmm.split(":", 1)]
    suffix = "AM" if hh < 12 else "PM"
    hour12 = hh % 12 or 12
    return f"{hour12}:{mm:02d} {suffix}"


def _compute_opening_hours_summary(opening_hours: Dict[str, Any]) -> str:
    """Summarize weekly opening hours cleanly."""
    days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
    entries = [opening_hours.get(d, {}) for d in days]
    if all(e.get("is_open") for e in entries):
        opens = {e.get("open") for e in entries}
        closes = {e.get("close") for e in entries}
        if len(opens) == 1 and len(closes) == 1:
            return f"Open All Days | {_format_12h(next(iter(opens)))} – {_format_12h(next(iter(closes)))}"
        return "Open All 7 Days (See daily schedule)"
    open_count = sum(1 for e in entries if e.get("is_open"))
    return f"Open {open_count} Days a Week (See daily schedule)"


def serialize_business_settings(biz: BusinessSetting) -> Dict[str, Any]:
    """Convert BusinessSetting ORM row into clean JSON-serializable dictionary."""
    opening_hours = json.loads(biz.opening_hours_json)
    pin_code = (biz.pin_code or "").strip()
    full_address = (
        biz.address
        if (not pin_code or pin_code in biz.address)
        else f"{biz.address} - {pin_code}"
    )
    return {
        "business_name": biz.business_name,
        "tagline": biz.tagline,
        "address": biz.address,
        "pin_code": pin_code,
        "full_address": full_address,
        "google_maps_url": biz.google_maps_url,
        "latitude": biz.latitude,
        "longitude": biz.longitude,
        "phone_primary": biz.phone_primary,
        "phone_secondary": biz.phone_secondary,
        "whatsapp_number": biz.whatsapp_number,
        "whatsapp_configured": bool(biz.whatsapp_number.strip()),
        "email": biz.email,
        "opening_hours": opening_hours,
        "opening_hours_summary": _compute_opening_hours_summary(opening_hours),
        "holidays": json.loads(biz.holidays_json),
        "slot_duration_minutes": biz.slot_duration_minutes,
        "slot_capacity": biz.slot_capacity,
        "booking_lead_hours": biz.booking_lead_hours,
        "max_advance_days": biz.max_advance_days,
        "allow_multi_service": biz.allow_multi_service,
        "home_pickup_enabled": biz.home_pickup_enabled,
        "pickup_charge": biz.pickup_charge,
        "pickup_charge_is_placeholder": biz.pickup_charge_is_placeholder,
        "pickup_min_order_amount": biz.pickup_min_order_amount,
        "pickup_areas": json.loads(biz.pickup_areas_json),
        "pickup_availability_note": biz.pickup_availability_note,
        "payment_methods": json.loads(biz.payment_methods_json),
        "testimonials": json.loads(biz.testimonials_json),
        "hours_is_placeholder": biz.hours_is_placeholder,
    }


def is_promo_active(svc: Service, check_date_str: Optional[str] = None) -> bool:
    """Return True if a service promotional offer is enabled and valid on check_date_str."""
    if not svc.promo_enabled:
        return False
    ref_date = check_date_str or now_ist().strftime("%Y-%m-%d")
    if svc.promo_valid_from and ref_date < svc.promo_valid_from:
        return False
    if svc.promo_valid_until and ref_date > svc.promo_valid_until:
        return False
    return True


def resolve_service_price(
    svc: Service, price_row: ServicePrice, check_date_str: Optional[str] = None
) -> Tuple[int, int, bool]:
    """Return (effective_price, regular_price, is_promo_applied) for a service price row."""
    regular = price_row.price
    if is_promo_active(svc, check_date_str) and price_row.promo_price is not None:
        effective = price_row.promo_price
        return effective, regular, effective < regular
    return regular, regular, False


def serialize_service_for_public(
    svc: Service, check_date_str: Optional[str] = None
) -> Dict[str, Any]:
    """Serialize an active Service including effective and promotional pricing."""
    promo_active = is_promo_active(svc, check_date_str)
    prices_by_slug: Dict[str, int] = {}
    prices_by_cat_id: Dict[int, int] = {}
    regular_by_cat_id: Dict[int, int] = {}
    promo_by_cat_id: Dict[int, Optional[int]] = {}
    effective_vals: List[int] = []
    regular_vals: List[int] = []

    for sp in svc.prices:
        if sp.is_active and sp.vehicle_category:
            eff, reg, _ = resolve_service_price(svc, sp, check_date_str)
            prices_by_slug[sp.vehicle_category.slug] = eff
            prices_by_cat_id[sp.vehicle_category_id] = eff
            regular_by_cat_id[sp.vehicle_category_id] = reg
            promo_by_cat_id[sp.vehicle_category_id] = sp.promo_price
            effective_vals.append(eff)
            regular_vals.append(reg)

    return {
        "id": svc.id,
        "slug": svc.slug,
        "name": svc.name,
        "category": svc.category,
        "short_description": svc.short_description,
        "description": svc.description,
        "inclusions": json.loads(svc.inclusions_json),
        "image_url": svc.image_url,
        "estimated_duration_minutes": svc.estimated_duration_minutes,
        "is_active": svc.is_active,
        "is_featured": svc.is_featured,
        "is_price_placeholder": svc.is_price_placeholder,
        "promo_enabled": svc.promo_enabled,
        "promo_active": promo_active and any(
            promo_by_cat_id[cid] is not None for cid in promo_by_cat_id
        ),
        "promo_label": svc.promo_label,
        "promo_valid_from": svc.promo_valid_from,
        "promo_valid_until": svc.promo_valid_until,
        "sort_order": svc.sort_order,
        "starting_price": min(effective_vals) if effective_vals else 0,
        "regular_starting_price": min(regular_vals) if regular_vals else 0,
        "prices_by_slug": prices_by_slug,
        "prices_by_category_id": prices_by_cat_id,
        "regular_prices_by_category_id": regular_by_cat_id,
        "promo_prices_by_category_id": promo_by_cat_id,
    }


def _parse_hhmm(value: str) -> time:
    hh, mm = value.strip().split(":", 1)
    return time(int(hh), int(mm))


def _generate_candidate_slots(
    open_str: str, close_str: str, duration_minutes: int
) -> List[Tuple[str, str]]:
    start_t = _parse_hhmm(open_str)
    end_t = _parse_hhmm(close_str)
    dummy_day = date(2026, 1, 1)
    cur = datetime.combine(dummy_day, start_t)
    end_dt = datetime.combine(dummy_day, end_t)
    delta = timedelta(minutes=duration_minutes)
    slots: List[Tuple[str, str]] = []
    while cur + delta <= end_dt:
        nxt = cur + delta
        slots.append((cur.strftime("%H:%M"), nxt.strftime("%H:%M")))
        cur = nxt
    return slots


def get_available_slots_for_date(
    db: Session, target_date_str: str, include_unavailable: bool = False
) -> Dict[str, Any]:
    """Compute available appointment slots for a given YYYY-MM-DD date."""
    biz = get_business_settings(db)
    try:
        target_date = date.fromisoformat(target_date_str)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD.") from exc

    today = now_ist().date()
    if target_date < today:
        return {
            "date": target_date_str,
            "is_open": False,
            "reason": "Past dates cannot be booked.",
            "slots": [],
        }

    max_date = today + timedelta(days=biz.max_advance_days)
    if target_date > max_date:
        return {
            "date": target_date_str,
            "is_open": False,
            "reason": f"Bookings are open up to {biz.max_advance_days} days in advance.",
            "slots": [],
        }

    holidays = set(json.loads(biz.holidays_json))
    if target_date_str in holidays:
        return {
            "date": target_date_str,
            "is_open": False,
            "reason": "Shop is closed on this configured holiday.",
            "slots": [],
        }

    opening_hours = json.loads(biz.opening_hours_json)
    weekday_key = target_date.strftime("%A").lower()
    day_cfg = opening_hours.get(weekday_key, {"is_open": False})
    if not day_cfg.get("is_open", False):
        return {
            "date": target_date_str,
            "is_open": False,
            "reason": f"Closed on {target_date.strftime('%A')}s.",
            "slots": [],
        }

    candidates = _generate_candidate_slots(
        day_cfg["open"], day_cfg["close"], biz.slot_duration_minutes
    )
    existing_slots = {
        s.start_time: s
        for s in db.query(AppointmentSlot).filter(AppointmentSlot.slot_date == target_date_str).all()
    }

    # Count active bookings directly as truth guard against any stale count
    active_bookings = (
        db.query(Booking)
        .filter(
            Booking.appointment_date == target_date_str,
            Booking.status.notin_(list(CANCELLED_OR_REJECTED)),
        )
        .all()
    )
    counts_by_time: Dict[str, int] = {}
    for b in active_bookings:
        counts_by_time[b.appointment_time] = counts_by_time.get(b.appointment_time, 0) + 1

    cutoff_dt = now_ist() + timedelta(hours=biz.booking_lead_hours)
    results: List[Dict[str, Any]] = []

    for start_str, end_str in candidates:
        slot_dt = datetime.combine(target_date, _parse_hhmm(start_str), tzinfo=IST)
        slot_row = existing_slots.get(start_str)
        capacity = slot_row.capacity if slot_row else biz.slot_capacity
        is_blocked = slot_row.is_blocked if slot_row else False
        booked = counts_by_time.get(start_str, 0)
        remaining = max(0, capacity - booked)
        too_soon = slot_dt < cutoff_dt
        available = (not is_blocked) and (not too_soon) and remaining > 0

        if available or include_unavailable:
            results.append(
                {
                    "start_time": start_str,
                    "end_time": end_str,
                    "capacity": capacity,
                    "booked_count": booked,
                    "remaining": remaining,
                    "is_blocked": is_blocked,
                    "too_soon": too_soon,
                    "available": available,
                }
            )

    return {
        "date": target_date_str,
        "is_open": True,
        "reason": None if any(s["available"] for s in results) else "No open slots remaining for this date.",
        "slots": results,
    }


def is_area_serviceable(biz: BusinessSetting, area_locality: str, pin_code: str) -> Tuple[bool, str]:
    """Validate whether requested pickup area/PIN is inside configured active service zones."""
    areas = json.loads(biz.pickup_areas_json)
    active_areas = [a for a in areas if a.get("active", True)]
    if not active_areas:
        return False, "Home pickup zones are not currently active. Please contact Baripada Car Spa directly."

    norm_area = area_locality.strip().lower()
    norm_pin = pin_code.strip()

    for entry in active_areas:
        entry_area = str(entry.get("area", "")).strip().lower()
        entry_pin = str(entry.get("pin_code", "")).strip()
        if entry_pin and entry_pin == norm_pin:
            return True, ""
        if entry_area and (entry_area in norm_area or norm_area in entry_area):
            return True, ""

    configured_list = ", ".join(
        f"{a.get('area')} ({a.get('pin_code')})" for a in active_areas if a.get("area")
    )
    return (
        False,
        f"Sorry, '{area_locality} ({pin_code})' is outside our currently configured pickup areas ({configured_list}). Please select 'Visit Baripada Car Spa' or contact us directly.",
    )


def _upsert_customer(db: Session, full_name: str, phone: str, email: Optional[str]) -> Customer:
    cust = db.query(Customer).filter(Customer.phone == phone).first()
    if cust:
        cust.full_name = full_name.strip()
        if email:
            cust.email = email
        return cust
    cust = Customer(full_name=full_name.strip(), phone=phone, email=email)
    db.add(cust)
    db.flush()
    return cust


def _generate_ref(prefix: str, db: Session, model_cls, field_name: str) -> str:
    stamp = now_ist().strftime("%y%m%d")
    for _ in range(12):
        code = f"{prefix}-{stamp}-{secrets.token_hex(2).upper()}"
        exists = db.query(model_cls).filter(getattr(model_cls, field_name) == code).first()
        if not exists:
            return code
    return f"{prefix}-{stamp}-{secrets.token_hex(4).upper()}"


def calculate_quote(
    db: Session,
    service_ids: List[int],
    vehicle_category_id: int,
    service_mode: str,
    target_date: Optional[str] = None,
) -> Dict[str, Any]:
    """Compute authoritative backend pricing breakdown for selected services and vehicle."""
    biz = get_business_settings(db)
    unique_ids = list(dict.fromkeys(service_ids))
    if not unique_ids:
        raise HTTPException(status_code=400, detail="Select at least one service.")
    if not biz.allow_multi_service and len(unique_ids) > 1:
        raise HTTPException(
            status_code=400, detail="Selecting multiple services in one booking is currently disabled."
        )

    vehicle = (
        db.query(VehicleCategory)
        .filter(VehicleCategory.id == vehicle_category_id, VehicleCategory.is_active.is_(True))
        .first()
    )
    if not vehicle:
        raise HTTPException(status_code=400, detail="Invalid or inactive vehicle category.")

    services = (
        db.query(Service)
        .options(joinedload(Service.prices))
        .filter(Service.id.in_(unique_ids), Service.is_active.is_(True))
        .all()
    )
    if len(services) != len(unique_ids):
        raise HTTPException(status_code=400, detail="One or more selected services are unavailable.")

    items = []
    subtotal = 0
    total_duration = 0
    has_placeholder = False

    svc_by_id = {s.id: s for s in services}
    for sid in unique_ids:
        svc = svc_by_id[sid]
        price_row = next(
            (p for p in svc.prices if p.vehicle_category_id == vehicle.id and p.is_active), None
        )
        if not price_row:
            raise HTTPException(
                status_code=400,
                detail=f"Service '{svc.name}' is not configured for {vehicle.name}.",
            )
        effective_price, regular_price, promo_applied = resolve_service_price(
            svc, price_row, target_date
        )
        subtotal += effective_price
        total_duration += svc.estimated_duration_minutes
        if svc.is_price_placeholder and not promo_applied:
            has_placeholder = True
        items.append(
            {
                "service_id": svc.id,
                "service_name": svc.name,
                "unit_price": effective_price,
                "regular_price": regular_price,
                "promo_applied": promo_applied,
                "promo_label": svc.promo_label if promo_applied else "",
                "duration_minutes": svc.estimated_duration_minutes,
                "is_price_placeholder": svc.is_price_placeholder,
            }
        )

    pickup_charge = 0
    if service_mode == "home_pickup":
        if not biz.home_pickup_enabled:
            raise HTTPException(
                status_code=400, detail="Home pickup and drop-off is currently disabled."
            )
        if biz.pickup_min_order_amount > 0 and subtotal < biz.pickup_min_order_amount:
            raise HTTPException(
                status_code=400,
                detail=f"Home pickup requires a minimum service order of ₹{biz.pickup_min_order_amount}.",
            )
        pickup_charge = biz.pickup_charge
        if biz.pickup_charge_is_placeholder:
            has_placeholder = True

    return {
        "vehicle": {"id": vehicle.id, "name": vehicle.name, "slug": vehicle.slug},
        "items": items,
        "service_subtotal": subtotal,
        "pickup_charge": pickup_charge,
        "total_amount": subtotal + pickup_charge,
        "total_duration_minutes": total_duration,
        "has_placeholder_pricing": has_placeholder,
    }


def create_booking_atomic(db: Session, payload: BookingCreateRequest) -> Booking:
    """Create a booking inside an atomic database transaction with double-booking prevention."""
    # 1. Idempotency check before locking
    if payload.idempotency_key:
        existing = (
            db.query(Booking)
            .options(joinedload(Booking.items), joinedload(Booking.pickup_request))
            .filter(Booking.idempotency_key == payload.idempotency_key)
            .first()
        )
        if existing:
            return existing

    biz = get_business_settings(db)
    payment_methods = json.loads(biz.payment_methods_json)
    if not payment_methods.get(payload.payment_method, False):
        raise HTTPException(
            status_code=400,
            detail=f"Payment method '{payload.payment_method}' is not currently enabled.",
        )

    if payload.service_mode == "home_pickup":
        if not payload.pickup_details:
            raise HTTPException(
                status_code=400, detail="Pickup address details are required for home pickup."
            )
        ok_area, area_msg = is_area_serviceable(
            biz, payload.pickup_details.area_locality, payload.pickup_details.pin_code
        )
        if not ok_area:
            raise HTTPException(status_code=400, detail=area_msg)

    quote = calculate_quote(
        db,
        payload.service_ids,
        payload.vehicle_category_id,
        payload.service_mode,
        target_date=payload.appointment_date,
    )

    # 2. Acquire database write/row lock cleanly to prevent slot race conditions
    if db.bind and db.bind.dialect.name == "sqlite":
        db.commit()  # close implicit read transaction if open
        db.execute(text("BEGIN IMMEDIATE"))
    elif db.bind:
        # On PostgreSQL/MVCC backends, serialize slot reservation against BusinessSetting row lock
        db.query(BusinessSetting).filter(BusinessSetting.id == 1).with_for_update().first()

    try:
        availability = get_available_slots_for_date(db, payload.appointment_date, include_unavailable=True)
        if not availability["is_open"]:
            raise HTTPException(status_code=409, detail=availability["reason"])

        matching = next(
            (s for s in availability["slots"] if s["start_time"] == payload.appointment_time), None
        )
        if not matching:
            raise HTTPException(
                status_code=400, detail="Selected appointment time is not a valid slot."
            )
        if not matching["available"]:
            raise HTTPException(
                status_code=409,
                detail="Selected time slot is no longer available. Please choose another slot.",
            )

        # Duplicate booking guard for same phone + date + time
        customer = _upsert_customer(db, payload.full_name, payload.phone, payload.email)
        duplicate = (
            db.query(Booking)
            .filter(
                Booking.customer_id == customer.id,
                Booking.appointment_date == payload.appointment_date,
                Booking.appointment_time == payload.appointment_time,
                Booking.status.notin_(list(CANCELLED_OR_REJECTED)),
            )
            .first()
        )
        if duplicate:
            raise HTTPException(
                status_code=409,
                detail=f"You already have an active booking ({duplicate.booking_reference}) for this date and time.",
            )

        # Materialize / update slot row
        slot_row = (
            db.query(AppointmentSlot)
            .filter(
                AppointmentSlot.slot_date == payload.appointment_date,
                AppointmentSlot.start_time == payload.appointment_time,
            )
            .first()
        )
        if not slot_row:
            slot_row = AppointmentSlot(
                slot_date=payload.appointment_date,
                start_time=matching["start_time"],
                end_time=matching["end_time"],
                capacity=matching["capacity"],
                booked_count=1,
                is_blocked=False,
            )
            db.add(slot_row)
            db.flush()
        else:
            slot_row.booked_count = matching["booked_count"] + 1

        booking_ref = _generate_ref("BCS", db, Booking, "booking_reference")
        booking = Booking(
            booking_reference=booking_ref,
            customer_id=customer.id,
            vehicle_category_id=payload.vehicle_category_id,
            vehicle_make_model=payload.vehicle_make_model.strip(),
            slot_id=slot_row.id,
            appointment_date=payload.appointment_date,
            appointment_time=payload.appointment_time,
            service_mode=payload.service_mode,
            status="pending",
            service_subtotal=quote["service_subtotal"],
            pickup_charge=quote["pickup_charge"],
            total_amount=quote["total_amount"],
            has_placeholder_pricing=quote["has_placeholder_pricing"],
            payment_method=payload.payment_method,
            payment_status="unpaid",
            customer_notes=payload.customer_notes.strip(),
            idempotency_key=payload.idempotency_key,
        )
        db.add(booking)
        db.flush()

        for item in quote["items"]:
            db.add(
                BookingItem(
                    booking_id=booking.id,
                    service_id=item["service_id"],
                    service_name_snapshot=item["service_name"],
                    unit_price_snapshot=item["unit_price"],
                    duration_minutes_snapshot=item["duration_minutes"],
                )
            )

        if payload.service_mode == "home_pickup" and payload.pickup_details:
            pd = payload.pickup_details
            pickup_ref = _generate_ref("PKP", db, PickupRequest, "pickup_reference")
            db.add(
                PickupRequest(
                    pickup_reference=pickup_ref,
                    booking_id=booking.id,
                    customer_id=customer.id,
                    vehicle_category_id=payload.vehicle_category_id,
                    vehicle_make_model=payload.vehicle_make_model.strip(),
                    pickup_date=payload.appointment_date,
                    preferred_pickup_time=pd.preferred_pickup_time.strip(),
                    address_line=pd.address_line.strip(),
                    area_locality=pd.area_locality.strip(),
                    landmark=pd.landmark.strip(),
                    pin_code=pd.pin_code.strip(),
                    contact_phone=pd.contact_phone,
                    pickup_instructions=pd.pickup_instructions.strip(),
                    drop_off_same_as_pickup=pd.drop_off_same_as_pickup,
                    drop_off_address=(
                        pd.address_line.strip()
                        if pd.drop_off_same_as_pickup
                        else pd.drop_off_address.strip() or pd.address_line.strip()
                    ),
                    pickup_charge=quote["pickup_charge"],
                    status="requested",
                )
            )

        db.add(
            PaymentRecord(
                booking_id=booking.id,
                method=payload.payment_method,
                amount=quote["total_amount"],
                status="unpaid",
                provider="offline",
                notes="Selected during online booking.",
            )
        )

        db.commit()
        db.refresh(booking)
        return booking
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


def create_standalone_pickup_request(
    db: Session, payload: StandalonePickupRequest
) -> PickupRequest:
    """Create a standalone home pickup & drop-off request from the Home Pickup page."""
    biz = get_business_settings(db)
    if not biz.home_pickup_enabled:
        raise HTTPException(status_code=400, detail="Home pickup is currently disabled.")

    try:
        pickup_dt = date.fromisoformat(payload.pickup_date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid pickup date.") from exc

    today = now_ist().date()
    if pickup_dt < today:
        raise HTTPException(status_code=400, detail="Pickup date cannot be in the past.")

    holidays = set(json.loads(biz.holidays_json))
    if payload.pickup_date in holidays:
        raise HTTPException(status_code=400, detail="Shop is closed on the selected holiday.")

    ok_area, area_msg = is_area_serviceable(biz, payload.area_locality, payload.pin_code)
    if not ok_area:
        raise HTTPException(status_code=400, detail=area_msg)

    vehicle = (
        db.query(VehicleCategory)
        .filter(
            VehicleCategory.id == payload.vehicle_category_id,
            VehicleCategory.is_active.is_(True),
        )
        .first()
    )
    if not vehicle:
        raise HTTPException(status_code=400, detail="Invalid vehicle category.")

    customer = _upsert_customer(db, payload.full_name, payload.contact_phone, payload.email)
    pickup_ref = _generate_ref("PKP", db, PickupRequest, "pickup_reference")
    pickup = PickupRequest(
        pickup_reference=pickup_ref,
        booking_id=None,
        customer_id=customer.id,
        vehicle_category_id=vehicle.id,
        vehicle_make_model=payload.vehicle_make_model.strip(),
        pickup_date=payload.pickup_date,
        preferred_pickup_time=payload.preferred_pickup_time.strip(),
        address_line=payload.address_line.strip(),
        area_locality=payload.area_locality.strip(),
        landmark=payload.landmark.strip(),
        pin_code=payload.pin_code.strip(),
        contact_phone=payload.contact_phone,
        pickup_instructions=payload.pickup_instructions.strip(),
        drop_off_same_as_pickup=payload.drop_off_same_as_pickup,
        drop_off_address=(
            payload.address_line.strip()
            if payload.drop_off_same_as_pickup
            else payload.drop_off_address.strip() or payload.address_line.strip()
        ),
        pickup_charge=biz.pickup_charge,
        status="requested",
    )
    db.add(pickup)
    db.commit()
    db.refresh(pickup)
    return pickup


def sync_slot_booked_count(db: Session, appointment_date: str, appointment_time: str) -> None:
    """Recompute slot.booked_count cleanly from non-cancelled bookings."""
    slot = (
        db.query(AppointmentSlot)
        .filter(
            AppointmentSlot.slot_date == appointment_date,
            AppointmentSlot.start_time == appointment_time,
        )
        .first()
    )
    if not slot:
        return
    active_count = (
        db.query(Booking)
        .filter(
            Booking.appointment_date == appointment_date,
            Booking.appointment_time == appointment_time,
            Booking.status.notin_(list(CANCELLED_OR_REJECTED)),
        )
        .count()
    )
    slot.booked_count = active_count
