"""Pydantic request and response schemas for public and admin APIs."""

from __future__ import annotations

import re
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from app.security import MIN_ADMIN_PASSWORD_LENGTH, validate_new_password_policy

PHONE_RE = re.compile(r"^[6-9]\d{9}$")
PIN_RE = re.compile(r"^\d{6}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_RE = re.compile(r"^\d{2}:\d{2}$")


def normalize_indian_phone(raw: str) -> str:
    """Normalize +91 / 0-prefixed Indian mobile numbers to 10 digits and validate."""
    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    elif digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]
    if not PHONE_RE.match(digits):
        raise ValueError("Please enter a valid 10-digit Indian mobile number.")
    return digits


class PickupDetailsInput(BaseModel):
    address_line: str = Field(..., min_length=5, max_length=300)
    area_locality: str = Field(..., min_length=2, max_length=140)
    landmark: str = Field(default="", max_length=180)
    pin_code: str = Field(..., min_length=6, max_length=12)
    preferred_pickup_time: str = Field(..., min_length=3, max_length=20)
    pickup_instructions: str = Field(default="", max_length=500)
    contact_phone: str = Field(..., min_length=10, max_length=20)
    drop_off_same_as_pickup: bool = True
    drop_off_address: str = Field(default="", max_length=300)

    @field_validator("pin_code")
    @classmethod
    def check_pin(cls, v: str) -> str:
        clean = v.strip()
        if not PIN_RE.match(clean):
            raise ValueError("PIN code must be a 6-digit number.")
        return clean

    @field_validator("contact_phone")
    @classmethod
    def check_phone(cls, v: str) -> str:
        return normalize_indian_phone(v)


class BookingCreateRequest(BaseModel):
    service_ids: List[int] = Field(..., min_length=1)
    vehicle_category_id: int = Field(..., gt=0)
    vehicle_make_model: str = Field(default="", max_length=120)
    full_name: str = Field(..., min_length=2, max_length=120)
    phone: str = Field(..., min_length=10, max_length=20)
    email: Optional[str] = Field(default=None, max_length=180)
    appointment_date: str = Field(...)
    appointment_time: str = Field(...)
    service_mode: Literal["shop_visit", "home_pickup"]
    payment_method: Literal["pay_at_shop", "pay_after_service", "advance_payment"] = "pay_at_shop"
    customer_notes: str = Field(default="", max_length=600)
    pickup_details: Optional[PickupDetailsInput] = None
    idempotency_key: Optional[str] = Field(default=None, max_length=80)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        return normalize_indian_phone(v)

    @field_validator("appointment_date")
    @classmethod
    def validate_date(cls, v: str) -> str:
        if not DATE_RE.match(v.strip()):
            raise ValueError("Date must be in YYYY-MM-DD format.")
        return v.strip()

    @field_validator("appointment_time")
    @classmethod
    def validate_time(cls, v: str) -> str:
        if not TIME_RE.match(v.strip()):
            raise ValueError("Time must be in HH:MM format.")
        return v.strip()

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        clean = v.strip()
        if "@" not in clean or "." not in clean.split("@")[-1]:
            raise ValueError("Please provide a valid email address.")
        return clean


class StandalonePickupRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    contact_phone: str = Field(..., min_length=10, max_length=20)
    email: Optional[str] = Field(default=None, max_length=180)
    vehicle_category_id: int = Field(..., gt=0)
    vehicle_make_model: str = Field(default="", max_length=120)
    pickup_date: str = Field(...)
    preferred_pickup_time: str = Field(..., min_length=3, max_length=20)
    address_line: str = Field(..., min_length=5, max_length=300)
    area_locality: str = Field(..., min_length=2, max_length=140)
    landmark: str = Field(default="", max_length=180)
    pin_code: str = Field(..., min_length=6, max_length=12)
    drop_off_same_as_pickup: bool = True
    drop_off_address: str = Field(default="", max_length=300)
    pickup_instructions: str = Field(default="", max_length=500)

    @field_validator("contact_phone")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        return normalize_indian_phone(v)

    @field_validator("pickup_date")
    @classmethod
    def validate_date(cls, v: str) -> str:
        if not DATE_RE.match(v.strip()):
            raise ValueError("Pickup date must be in YYYY-MM-DD format.")
        return v.strip()

    @field_validator("pin_code")
    @classmethod
    def validate_pin(cls, v: str) -> str:
        clean = v.strip()
        if not PIN_RE.match(clean):
            raise ValueError("PIN code must be a 6-digit number.")
        return clean


class EnquiryCreateRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    phone: str = Field(..., min_length=10, max_length=20)
    email: Optional[str] = Field(default=None, max_length=180)
    subject: str = Field(default="General Enquiry", min_length=2, max_length=160)
    message: str = Field(..., min_length=5, max_length=2000)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        return normalize_indian_phone(v)


class AdminLoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=180)
    password: str = Field(..., min_length=4, max_length=200)


class AdminChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=200)
    new_password: str = Field(..., min_length=MIN_ADMIN_PASSWORD_LENGTH, max_length=200)
    confirm_new_password: str = Field(..., min_length=MIN_ADMIN_PASSWORD_LENGTH, max_length=200)

    @field_validator("new_password")
    @classmethod
    def check_new_password_strength(cls, v: str) -> str:
        if len(v.strip()) < MIN_ADMIN_PASSWORD_LENGTH:
            raise ValueError(
                f"New password must contain at least {MIN_ADMIN_PASSWORD_LENGTH} non-whitespace characters."
            )
        return v

    @field_validator("confirm_new_password")
    @classmethod
    def check_passwords_match(cls, v: str, info) -> str:
        if "new_password" in info.data:
            validate_new_password_policy(info.data["new_password"], v)
        return v


class BookingStatusUpdateRequest(BaseModel):
    status: Literal["pending", "confirmed", "in_progress", "completed", "cancelled", "rejected"]
    payment_status: Optional[Literal["unpaid", "pending_verification", "paid", "refunded"]] = None
    admin_notes: Optional[str] = Field(default=None, max_length=1000)


class PickupStatusUpdateRequest(BaseModel):
    status: Literal[
        "requested",
        "accepted",
        "pickup_scheduled",
        "vehicle_collected",
        "service_in_progress",
        "ready_for_delivery",
        "delivered",
        "cancelled",
    ]
    assigned_staff: Optional[str] = Field(default=None, max_length=120)
    admin_notes: Optional[str] = Field(default=None, max_length=1000)


class ServiceUpsertRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=140)
    category: str = Field(default="Car Wash", min_length=2, max_length=80)
    short_description: str = Field(..., min_length=5, max_length=240)
    description: str = Field(..., min_length=5, max_length=3000)
    inclusions: List[str] = Field(default_factory=list)
    image_url: str = Field(default="/static/assets/services/foam-wash.webp", max_length=300)
    estimated_duration_minutes: int = Field(default=45, ge=10, le=720)
    is_active: bool = True
    is_featured: bool = False
    is_price_placeholder: bool = True
    promo_enabled: bool = False
    promo_label: str = Field(default="", max_length=80)
    promo_valid_from: Optional[str] = Field(default=None, max_length=10)
    promo_valid_until: Optional[str] = Field(default=None, max_length=10)
    sort_order: int = Field(default=0, ge=0, le=999)
    prices_by_category_id: Dict[int, int] = Field(default_factory=dict)
    promo_prices_by_category_id: Dict[int, Optional[int]] = Field(default_factory=dict)

    @field_validator("promo_valid_from", "promo_valid_until")
    @classmethod
    def check_promo_date(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        clean = v.strip()
        if not DATE_RE.match(clean):
            raise ValueError("Offer validity date must be in YYYY-MM-DD format.")
        return clean


class BusinessSettingsUpdateRequest(BaseModel):
    business_name: str = Field(..., min_length=2, max_length=160)
    tagline: str = Field(default="", max_length=200)
    address: str = Field(..., min_length=4, max_length=350)
    pin_code: str = Field(default="757002", min_length=6, max_length=12)
    google_maps_url: str = Field(..., min_length=8, max_length=400)

    @field_validator("pin_code")
    @classmethod
    def check_biz_pin(cls, v: str) -> str:
        clean = v.strip()
        if not PIN_RE.match(clean):
            raise ValueError("Business PIN code must be a 6-digit number.")
        return clean
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    phone_primary: str = Field(default="", max_length=40)
    phone_secondary: str = Field(default="", max_length=40)
    whatsapp_number: str = Field(default="", max_length=40)
    email: str = Field(default="", max_length=180)
    opening_hours: dict
    holidays: List[str] = Field(default_factory=list)
    slot_duration_minutes: int = Field(default=60, ge=15, le=240)
    slot_capacity: int = Field(default=2, ge=1, le=20)
    booking_lead_hours: int = Field(default=1, ge=0, le=72)
    max_advance_days: int = Field(default=30, ge=1, le=180)
    allow_multi_service: bool = True
    home_pickup_enabled: bool = True
    pickup_charge: int = Field(default=0, ge=0, le=5000)
    pickup_charge_is_placeholder: bool = True
    pickup_min_order_amount: int = Field(default=0, ge=0, le=50000)
    pickup_areas: List[dict] = Field(default_factory=list)
    pickup_availability_note: str = Field(default="", max_length=300)
    payment_methods: dict
    hours_is_placeholder: bool = True


class SlotBlockToggleRequest(BaseModel):
    slot_date: str
    start_time: str
    is_blocked: bool
    capacity: Optional[int] = Field(default=None, ge=1, le=20)
    notes: str = Field(default="", max_length=200)
