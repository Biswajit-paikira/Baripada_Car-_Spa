"""Relational SQLAlchemy ORM models for Baripada Car Spa."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class Administrator(Base):
    """Protected administrator accounts for the owner dashboard."""

    __tablename__ = "administrators"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(180), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    session_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class BusinessSetting(Base):
    """Single-row business configuration editable from the admin dashboard."""

    __tablename__ = "business_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    business_name: Mapped[str] = mapped_column(String(160), default="Baripada Car Spa", nullable=False)
    tagline: Mapped[str] = mapped_column(String(200), default="Drive Clean, Drive Elite!", nullable=False)
    address: Mapped[str] = mapped_column(String(350), nullable=False)
    pin_code: Mapped[str] = mapped_column(String(12), default="757002", nullable=False)
    google_maps_url: Mapped[str] = mapped_column(String(400), nullable=False)
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    phone_primary: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    phone_secondary: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    whatsapp_number: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    email: Mapped[str] = mapped_column(String(180), default="", nullable=False)
    opening_hours_json: Mapped[str] = mapped_column(Text, nullable=False)
    holidays_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    slot_duration_minutes: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    slot_capacity: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    booking_lead_hours: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    max_advance_days: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    allow_multi_service: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    home_pickup_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    pickup_charge: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    pickup_charge_is_placeholder: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    pickup_min_order_amount: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    pickup_areas_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    pickup_availability_note: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    payment_methods_json: Mapped[str] = mapped_column(Text, nullable=False)
    testimonials_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    hours_is_placeholder: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class VehicleCategory(Base):
    """Supported vehicle categories for pricing and bookings."""

    __tablename__ = "vehicle_categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(String(220), default="", nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    service_prices: Mapped[List["ServicePrice"]] = relationship(back_populates="vehicle_category")


class Service(Base):
    """Configurable car wash and detailing services."""

    __tablename__ = "services"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    category: Mapped[str] = mapped_column(String(80), default="Car Wash", nullable=False)
    short_description: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    inclusions_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    image_url: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    estimated_duration_minutes: Mapped[int] = mapped_column(Integer, default=45, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_price_placeholder: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    promo_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    promo_label: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    promo_valid_from: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    promo_valid_until: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    prices: Mapped[List["ServicePrice"]] = relationship(
        back_populates="service", cascade="all, delete-orphan"
    )


class ServicePrice(Base):
    """Per-vehicle-category service pricing (authoritative backend source)."""

    __tablename__ = "service_prices"
    __table_args__ = (
        UniqueConstraint("service_id", "vehicle_category_id", name="uq_service_vehicle_price"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    service_id: Mapped[int] = mapped_column(ForeignKey("services.id", ondelete="CASCADE"), nullable=False)
    vehicle_category_id: Mapped[int] = mapped_column(
        ForeignKey("vehicle_categories.id", ondelete="CASCADE"), nullable=False
    )
    price: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    promo_price: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    service: Mapped["Service"] = relationship(back_populates="prices")
    vehicle_category: Mapped["VehicleCategory"] = relationship(back_populates="service_prices")


class Customer(Base):
    """Customer contact records linked to bookings and pickup requests."""

    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    email: Mapped[Optional[str]] = mapped_column(String(180), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    bookings: Mapped[List["Booking"]] = relationship(back_populates="customer")
    pickup_requests: Mapped[List["PickupRequest"]] = relationship(back_populates="customer")


class AppointmentSlot(Base):
    """Materialized appointment time slots tracking capacity and blocks."""

    __tablename__ = "appointment_slots"
    __table_args__ = (UniqueConstraint("slot_date", "start_time", name="uq_slot_date_time"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slot_date: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    start_time: Mapped[str] = mapped_column(String(5), nullable=False)
    end_time: Mapped[str] = mapped_column(String(5), nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    booked_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str] = mapped_column(String(200), default="", nullable=False)


class Booking(Base):
    """Customer appointment bookings with authoritative server-calculated totals."""

    __tablename__ = "bookings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    booking_reference: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False)
    vehicle_category_id: Mapped[int] = mapped_column(
        ForeignKey("vehicle_categories.id", ondelete="RESTRICT"), nullable=False
    )
    vehicle_make_model: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    slot_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("appointment_slots.id", ondelete="SET NULL"), nullable=True
    )
    appointment_date: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    appointment_time: Mapped[str] = mapped_column(String(5), nullable=False)
    service_mode: Mapped[str] = mapped_column(String(20), nullable=False)  # shop_visit | home_pickup
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False, index=True)
    service_subtotal: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    pickup_charge: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_amount: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    has_placeholder_pricing: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    payment_method: Mapped[str] = mapped_column(String(30), default="pay_at_shop", nullable=False)
    payment_status: Mapped[str] = mapped_column(String(30), default="unpaid", nullable=False)
    customer_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    admin_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(80), unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    customer: Mapped["Customer"] = relationship(back_populates="bookings")
    vehicle_category: Mapped["VehicleCategory"] = relationship()
    items: Mapped[List["BookingItem"]] = relationship(
        back_populates="booking", cascade="all, delete-orphan"
    )
    pickup_request: Mapped[Optional["PickupRequest"]] = relationship(
        back_populates="booking", uselist=False, cascade="all, delete-orphan"
    )
    payment_records: Mapped[List["PaymentRecord"]] = relationship(
        back_populates="booking", cascade="all, delete-orphan"
    )


class BookingItem(Base):
    """Line-item snapshots of selected services inside a booking."""

    __tablename__ = "booking_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False)
    service_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("services.id", ondelete="SET NULL"), nullable=True
    )
    service_name_snapshot: Mapped[str] = mapped_column(String(140), nullable=False)
    unit_price_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_minutes_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)

    booking: Mapped["Booking"] = relationship(back_populates="items")


class PickupRequest(Base):
    """Doorstep pickup & drop-off requests (linked to a booking or standalone)."""

    __tablename__ = "pickup_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pickup_reference: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    booking_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), unique=True, nullable=True
    )
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False)
    vehicle_category_id: Mapped[int] = mapped_column(
        ForeignKey("vehicle_categories.id", ondelete="RESTRICT"), nullable=False
    )
    vehicle_make_model: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    pickup_date: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    preferred_pickup_time: Mapped[str] = mapped_column(String(20), nullable=False)
    address_line: Mapped[str] = mapped_column(String(300), nullable=False)
    area_locality: Mapped[str] = mapped_column(String(140), nullable=False)
    landmark: Mapped[str] = mapped_column(String(180), default="", nullable=False)
    pin_code: Mapped[str] = mapped_column(String(12), nullable=False)
    contact_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    pickup_instructions: Mapped[str] = mapped_column(Text, default="", nullable=False)
    drop_off_same_as_pickup: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    drop_off_address: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    pickup_charge: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="requested", nullable=False, index=True)
    assigned_staff: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    admin_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    booking: Mapped[Optional["Booking"]] = relationship(back_populates="pickup_request")
    customer: Mapped["Customer"] = relationship(back_populates="pickup_requests")
    vehicle_category: Mapped["VehicleCategory"] = relationship()


class PaymentRecord(Base):
    """Modular payment records ready for future online payment gateway integration."""

    __tablename__ = "payment_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False)
    method: Mapped[str] = mapped_column(String(30), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="unpaid", nullable=False)
    provider: Mapped[str] = mapped_column(String(40), default="offline", nullable=False)
    reference_id: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    notes: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    booking: Mapped["Booking"] = relationship(back_populates="payment_records")


class CustomerEnquiry(Base):
    """Contact page enquiries stored in database for admin follow-up."""

    __tablename__ = "customer_enquiries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), nullable=False)
    email: Mapped[Optional[str]] = mapped_column(String(180), nullable=True)
    subject: Mapped[str] = mapped_column(String(160), default="General Enquiry", nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="new", nullable=False, index=True)
    admin_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class StoredImage(Base):
    """Persistent binary storage for admin-uploaded service images (survives ephemeral deploys)."""

    __tablename__ = "stored_images"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    filename: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    content_type: Mapped[str] = mapped_column(String(60), default="image/webp", nullable=False)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
