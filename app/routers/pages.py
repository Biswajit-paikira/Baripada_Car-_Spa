"""Server-rendered HTML page routes, SEO sitemap, robots.txt, and custom 404."""

from __future__ import annotations

import json
import urllib.parse
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session, joinedload

from app.config import BASE_DIR, get_settings
from app.database import get_db
from app.models import Administrator, Booking, Service, ServicePrice, VehicleCategory
from app.security import get_current_admin_optional
from app.services.booking_service import (
    get_business_settings,
    serialize_business_settings,
    serialize_service_for_public,
)
from app.services.payment_service import get_enabled_payment_options

templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))
router = APIRouter(tags=["pages"])


def _common_ctx(request: Request, db: Session, page_title: str, meta_description: str) -> Dict[str, Any]:
    biz = serialize_business_settings(get_business_settings(db))
    services = (
        db.query(Service)
        .options(joinedload(Service.prices).joinedload(ServicePrice.vehicle_category))
        .filter(Service.is_active.is_(True))
        .order_by(Service.sort_order.asc(), Service.id.asc())
        .all()
    )
    vehicles = (
        db.query(VehicleCategory)
        .filter(VehicleCategory.is_active.is_(True))
        .order_by(VehicleCategory.sort_order.asc())
        .all()
    )
    wa_digits = "".join(c for c in (biz.get("whatsapp_number") or "") if c.isdigit())
    if len(wa_digits) == 10:
        wa_digits = f"91{wa_digits}"
    wa_general_url = (
        f"https://wa.me/{wa_digits}?text={urllib.parse.quote('Hello Baripada Car Spa, I have an enquiry regarding car wash / detailing services.')}"
        if wa_digits
        else None
    )

    serialized_services = [serialize_service_for_public(s) for s in services]

    settings = get_settings()
    return {
        "request": request,
        "biz": biz,
        "services": serialized_services,
        "vehicles": [
            {"id": v.id, "slug": v.slug, "name": v.name, "description": v.description}
            for v in vehicles
        ],
        "payment_options": get_enabled_payment_options(biz["payment_methods"]),
        "wa_general_url": wa_general_url,
        "page_title": page_title,
        "meta_description": meta_description,
        "site_base_url": settings.site_base_url,
        "canonical_url": f"{settings.site_base_url}{request.url.path}",
    }


@router.get("/", response_class=HTMLResponse)
def home_page(request: Request, db: Session = Depends(get_db)):
    ctx = _common_ctx(
        request,
        db,
        "Baripada Car Spa | Professional Car Wash, Detailing & Home Pickup",
        "Give your car the care it deserves at Baripada Car Spa. Explore car wash, snow foam, interior cleaning, polishing, detailing and doorstep home pickup in Baripada.",
    )
    ctx["active_nav"] = "home"
    return templates.TemplateResponse(request, "pages/home.html", ctx)


@router.get("/services", response_class=HTMLResponse)
def services_page(request: Request, db: Session = Depends(get_db)):
    ctx = _common_ctx(
        request,
        db,
        "Services & Pricing | Baripada Car Spa",
        "Browse configurable car wash and detailing packages by vehicle category — Hatchback, Sedan, SUV and Luxury vehicles at Baripada Car Spa.",
    )
    ctx["active_nav"] = "services"
    return templates.TemplateResponse(request, "pages/services.html", ctx)


@router.get("/book", response_class=HTMLResponse)
def book_page(request: Request, db: Session = Depends(get_db)):
    ctx = _common_ctx(
        request,
        db,
        "Book Appointment Online | Baripada Car Spa",
        "Book your car wash or detailing appointment online at Baripada Car Spa. Choose real-time slots for shop visit or home pickup and drop-off.",
    )
    ctx["active_nav"] = "book"
    ctx["preselect_service"] = request.query_params.get("service", "")
    ctx["preselect_mode"] = request.query_params.get("mode", "shop_visit")
    return templates.TemplateResponse(request, "pages/book.html", ctx)


@router.get("/home-pickup", response_class=HTMLResponse)
def home_pickup_page(request: Request, db: Session = Depends(get_db)):
    ctx = _common_ctx(
        request,
        db,
        "Doorstep Home Pickup & Drop-Off | Baripada Car Spa",
        "Professional car care right from your doorstep. Request convenient vehicle pickup and drop-off across configured Baripada areas.",
    )
    ctx["active_nav"] = "pickup"
    return templates.TemplateResponse(request, "pages/home_pickup.html", ctx)


@router.get("/about", response_class=HTMLResponse)
def about_page(request: Request, db: Session = Depends(get_db)):
    ctx = _common_ctx(
        request,
        db,
        "About Us | Baripada Car Spa",
        "Learn about Baripada Car Spa, our automotive detailing approach, verified Baripada location, and commitment to clean, reliable vehicle care.",
    )
    ctx["active_nav"] = "about"
    return templates.TemplateResponse(request, "pages/about.html", ctx)


@router.get("/contact", response_class=HTMLResponse)
def contact_page(request: Request, db: Session = Depends(get_db)):
    ctx = _common_ctx(
        request,
        db,
        "Contact & Directions | Baripada Car Spa",
        "Find Baripada Car Spa on Google Maps, view business hours, get directions, or send an enquiry online.",
    )
    ctx["active_nav"] = "contact"
    return templates.TemplateResponse(request, "pages/contact.html", ctx)


@router.get("/booking/confirmation/{booking_reference}", response_class=HTMLResponse)
def booking_confirmation_page(
    booking_reference: str, request: Request, db: Session = Depends(get_db)
):
    ctx = _common_ctx(
        request,
        db,
        f"Booking Confirmation {booking_reference} | Baripada Car Spa",
        "View your confirmed appointment summary, booking reference, and next steps for Baripada Car Spa.",
    )
    ctx["active_nav"] = "book"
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
        return templates.TemplateResponse(
            request, "pages/404.html", ctx, status_code=404
        )
    from app.routers.public_api import serialize_booking_detail

    ctx["booking"] = serialize_booking_detail(booking, ctx["biz"])
    return templates.TemplateResponse(request, "pages/confirmation.html", ctx)


@router.get("/admin/login", response_class=HTMLResponse)
def admin_login_page(
    request: Request,
    db: Session = Depends(get_db),
    admin: Optional[Administrator] = Depends(get_current_admin_optional),
):
    if admin:
        return RedirectResponse(url="/admin", status_code=302)
    ctx = _common_ctx(
        request,
        db,
        "Admin Login | Baripada Car Spa",
        "Protected owner dashboard login for Baripada Car Spa.",
    )
    ctx["active_nav"] = ""
    return templates.TemplateResponse(request, "admin/login.html", ctx)


@router.get("/admin", response_class=HTMLResponse)
def admin_dashboard_page(
    request: Request,
    db: Session = Depends(get_db),
    admin: Optional[Administrator] = Depends(get_current_admin_optional),
):
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=302)
    ctx = _common_ctx(
        request,
        db,
        "Admin Dashboard | Baripada Car Spa",
        "Manage bookings, services, pickup requests and business settings.",
    )
    ctx["active_nav"] = ""
    ctx["admin_user"] = {"id": admin.id, "name": admin.name, "email": admin.email}
    ctx["csrf_token"] = getattr(request.state, "csrf_token", "")
    return templates.TemplateResponse(request, "admin/dashboard.html", ctx)


@router.get("/sitemap.xml")
def sitemap_xml(request: Request) -> Response:
    base = get_settings().site_base_url
    urls = ["/", "/services", "/book", "/home-pickup", "/about", "/contact"]
    xml_items = "".join(
        f"<url><loc>{base}{path}</loc><changefreq>weekly</changefreq></url>"
        for path in urls
    )
    body = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        f"{xml_items}</urlset>"
    )
    return Response(content=body, media_type="application/xml")


@router.get("/robots.txt")
def robots_txt() -> Response:
    base = get_settings().site_base_url
    body = (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /admin\n"
        "Disallow: /api/admin\n"
        f"Sitemap: {base}/sitemap.xml\n"
    )
    return Response(content=body, media_type="text/plain")
