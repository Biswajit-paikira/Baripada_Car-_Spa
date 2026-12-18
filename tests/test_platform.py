"""Comprehensive integration, security, and concurrency tests for Baripada Car Spa."""

from __future__ import annotations

import io
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

# Configure isolated test environment before importing app modules
_TEST_DIR = tempfile.mkdtemp(prefix="bcs_test_")
os.environ["APP_ENV"] = "test"
os.environ["SECRET_KEY"] = "test-secret-key-for-automated-suite-only-0123456789abcdef"
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DIR}/test_bcs.db"
os.environ["ADMIN_INITIAL_EMAIL"] = "owner@test.local"
os.environ["ADMIN_INITIAL_PASSWORD"] = "TestOwner@2026!"

from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed_database  # noqa: E402
from app.services.booking_service import now_ist  # noqa: E402


@pytest.fixture()
def client():
    db_path = os.path.join(_TEST_DIR, "suite.db")
    if os.path.exists(db_path):
        os.remove(db_path)

    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False, "timeout": 30},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _pragmas(conn, _):
        c = conn.cursor()
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA busy_timeout=15000")
        c.close()

    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    seed_database(db)
    db.close()

    def override_get_db():
        s = TestingSessionLocal()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()
    engine.dispose()


def _future_date_str(days_ahead: int = 2) -> str:
    return (now_ist().date() + timedelta(days=days_ahead)).isoformat()


def _admin_login(tc: TestClient) -> str:
    res = tc.post(
        "/api/admin/login",
        json={"email": "owner@test.local", "password": "TestOwner@2026!"},
    )
    assert res.status_code == 200
    return res.json()["csrf_token"]


def test_public_pages_and_seo_routes(client: TestClient):
    for path in ["/", "/services", "/book", "/home-pickup", "/about", "/contact"]:
        r = client.get(path)
        assert r.status_code == 200, f"Failed on {path}"
        assert "Baripada Car Spa" in r.text

    assert client.get("/sitemap.xml").status_code == 200
    assert "User-agent: *" in client.get("/robots.txt").text
    assert client.get("/nonexistent-page-xyz").status_code == 404
    # Unauthenticated /admin redirects to /admin/login
    r_adm = client.get("/admin", follow_redirects=False)
    assert r_adm.status_code == 302
    assert r_adm.headers["location"] == "/admin/login"


def test_catalog_availability_and_quote(client: TestClient):
    cat = client.get("/api/catalog").json()
    assert len(cat["services"]) >= 10
    assert len(cat["vehicle_categories"]) == 5
    biz = cat["business"]
    assert biz["google_maps_url"] == "https://maps.app.goo.gl/tSG5uEK2TqWcTmBv6"
    assert biz["pin_code"] == "757002"
    assert "757002" in biz["full_address"]
    assert biz["phone_primary"] == "9040071761"
    assert biz["whatsapp_number"] == "9040071761"
    assert biz["whatsapp_configured"] is True
    assert biz["email"] == ""
    assert biz["opening_hours_summary"] == "Open All Days | 8:00 AM – 9:00 PM"

    # Initial promotional rates from flyer are configurable and active
    full_wash = next(s for s in cat["services"] if s["slug"] == "full-car-wash")
    bike_wash = next(s for s in cat["services"] if s["slug"] == "bike-wash")
    assert full_wash["starting_price"] == 280
    assert bike_wash["starting_price"] == 70

    # Email hidden on /contact until configured, phone/WhatsApp/hours/757002 visible
    contact_html = client.get("/contact").text
    assert "757002" in contact_html
    assert "757001" not in contact_html
    assert "tel:9040071761" in contact_html
    assert "https://wa.me/919040071761" in contact_html
    assert "Open All Days | 8:00 AM – 9:00 PM" in contact_html
    assert "mailto:" not in contact_html

    target_date = _future_date_str(2)
    avail = client.get(f"/api/availability?date={target_date}").json()
    assert avail["is_open"] is True
    assert len(avail["slots"]) > 0
    assert avail["slots"][0]["start_time"] == "08:00"
    assert avail["slots"][-1]["end_time"] == "21:00"

    past_avail = client.get("/api/availability?date=2020-01-01").json()
    assert past_avail["is_open"] is False

    svc_ids = [full_wash["id"], bike_wash["id"]]
    veh_id = cat["vehicle_categories"][1]["id"]
    quote = client.post(
        "/api/quote",
        json={
            "service_ids": svc_ids,
            "vehicle_category_id": veh_id,
            "service_mode": "shop_visit",
            "appointment_date": target_date,
        },
    ).json()
    assert quote["service_subtotal"] == 350
    assert quote["pickup_charge"] == 0
    assert quote["total_amount"] == 350


def test_booking_creation_idempotency_capacity_and_pickup(client: TestClient):
    cat = client.get("/api/catalog").json()
    svc_id = cat["services"][0]["id"]
    veh_id = cat["vehicle_categories"][0]["id"]
    target_date = _future_date_str(3)
    slot_time = client.get(f"/api/availability?date={target_date}").json()["slots"][0]["start_time"]

    # 1. Out-of-area home pickup is rejected cleanly
    bad_pickup = client.post(
        "/api/bookings",
        json={
            "service_ids": [svc_id],
            "vehicle_category_id": veh_id,
            "full_name": "Ramesh Das",
            "phone": "9876543210",
            "appointment_date": target_date,
            "appointment_time": slot_time,
            "service_mode": "home_pickup",
            "pickup_details": {
                "address_line": "123 Far Street",
                "area_locality": "Bhubaneswar",
                "pin_code": "751001",
                "preferred_pickup_time": "09:30 AM",
                "contact_phone": "9876543210",
            },
        },
    )
    assert bad_pickup.status_code == 400
    assert "outside our currently configured pickup areas" in bad_pickup.json()["detail"]

    # 2. Valid booking with idempotency key
    payload1 = {
        "service_ids": [svc_id],
        "vehicle_category_id": veh_id,
        "vehicle_make_model": "Maruti Swift",
        "full_name": "Ankit Mohanty",
        "phone": "+91 9876543211",
        "email": "ankit@example.com",
        "appointment_date": target_date,
        "appointment_time": slot_time,
        "service_mode": "home_pickup",
        "payment_method": "pay_after_service",
        "idempotency_key": "idem-unique-1",
        "pickup_details": {
            "address_line": "Plot 12, Lane 2",
            "area_locality": "Takhatpur",
            "landmark": "Near MPC College",
            "pin_code": "757002",
            "preferred_pickup_time": "09:00 AM",
            "pickup_instructions": "Call on arrival",
            "contact_phone": "9876543211",
        },
    }
    b1 = client.post("/api/bookings", json=payload1)
    assert b1.status_code == 201
    ref1 = b1.json()["booking_reference"]
    assert ref1.startswith("BCS-")
    assert b1.json()["pickup_request"]["pickup_reference"].startswith("PKP-")

    # Retry same idempotency key -> same booking, no slot double-consume
    b1_retry = client.post("/api/bookings", json=payload1)
    assert b1_retry.status_code == 201
    assert b1_retry.json()["booking_reference"] == ref1

    # Confirmation page renders booking
    conf_page = client.get(f"/booking/confirmation/{ref1}")
    assert conf_page.status_code == 200
    assert ref1 in conf_page.text

    # 3. Second customer takes 2nd bay (default capacity = 2)
    b2 = client.post(
        "/api/bookings",
        json={
            "service_ids": [svc_id],
            "vehicle_category_id": veh_id,
            "full_name": "Suman Jena",
            "phone": "9876543212",
            "appointment_date": target_date,
            "appointment_time": slot_time,
            "service_mode": "shop_visit",
        },
    )
    assert b2.status_code == 201

    # 4. Third customer for same slot must be blocked (capacity reached) & slot hidden from availability
    b3 = client.post(
        "/api/bookings",
        json={
            "service_ids": [svc_id],
            "vehicle_category_id": veh_id,
            "full_name": "Priya Sahoo",
            "phone": "9876543213",
            "appointment_date": target_date,
            "appointment_time": slot_time,
            "service_mode": "shop_visit",
        },
    )
    assert b3.status_code == 409

    avail_after = client.get(f"/api/availability?date={target_date}").json()
    assert all(s["start_time"] != slot_time for s in avail_after["slots"])


def test_concurrent_last_slot_prevention(client: TestClient):
    cat = client.get("/api/catalog").json()
    svc_id = cat["services"][0]["id"]
    veh_id = cat["vehicle_categories"][0]["id"]
    target_date = _future_date_str(4)
    slot_time = client.get(f"/api/availability?date={target_date}").json()["slots"][0]["start_time"]

    # Fill 1 of 2 bays first
    r0 = client.post(
        "/api/bookings",
        json={
            "service_ids": [svc_id],
            "vehicle_category_id": veh_id,
            "full_name": "First Driver",
            "phone": "9123456780",
            "appointment_date": target_date,
            "appointment_time": slot_time,
            "service_mode": "shop_visit",
        },
    )
    assert r0.status_code == 201

    # Race 4 concurrent bookings for the 1 remaining bay
    def attempt(idx: int):
        return client.post(
            "/api/bookings",
            json={
                "service_ids": [svc_id],
                "vehicle_category_id": veh_id,
                "full_name": f"Racer {idx}",
                "phone": f"912345678{idx}",
                "appointment_date": target_date,
                "appointment_time": slot_time,
                "service_mode": "shop_visit",
            },
        ).status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        codes = list(pool.map(attempt, [1, 2, 3, 4]))

    assert codes.count(201) == 1
    assert codes.count(409) == 3


def test_standalone_pickup_and_contact_enquiry(client: TestClient):
    cat = client.get("/api/catalog").json()
    veh_id = cat["vehicle_categories"][0]["id"]
    target_date = _future_date_str(2)

    pk = client.post(
        "/api/pickup-requests",
        json={
            "full_name": "Bikash Panda",
            "contact_phone": "9988776655",
            "vehicle_category_id": veh_id,
            "vehicle_make_model": "Hyundai i20",
            "pickup_date": target_date,
            "preferred_pickup_time": "10:30 AM",
            "address_line": "Ward 14, Station Bazar",
            "area_locality": "Station Bazar",
            "pin_code": "757002",
        },
    )
    assert pk.status_code == 201
    assert pk.json()["pickup_reference"].startswith("PKP-")

    enq = client.post(
        "/api/enquiries",
        json={
            "full_name": "Deepak Rout",
            "phone": "9876501234",
            "subject": "Detailing Question",
            "message": "Do you offer interior deep cleaning on Sundays?",
        },
    )
    assert enq.status_code == 201


def test_admin_auth_csrf_crud_and_settings(client: TestClient):
    # Unauthenticated blocked
    assert client.get("/api/admin/overview").status_code == 401
    assert client.post(
        "/api/admin/login", json={"email": "owner@test.local", "password": "wrong"}
    ).status_code == 401

    csrf = _admin_login(client)

    # CSRF enforced on mutations
    assert client.delete("/api/admin/services/1").status_code == 403

    # Create service + upload image
    img_buf = io.BytesIO()
    Image.new("RGB", (120, 80), color=(245, 184, 0)).save(img_buf, format="PNG")
    img_buf.seek(0)
    up = client.post(
        "/api/admin/services/upload-image",
        headers={"X-CSRF-Token": csrf},
        files={"file": ("test.png", img_buf, "image/png")},
    )
    assert up.status_code == 200
    uploaded_url = up.json()["image_url"]
    assert uploaded_url.startswith("/api/media/svc-")
    media_res = client.get(uploaded_url)
    assert media_res.status_code == 200
    assert media_res.headers.get("content-type") == "image/webp"

    cat = client.get("/api/catalog").json()
    prices = {v["id"]: 500 for v in cat["vehicle_categories"]}
    create_svc = client.post(
        "/api/admin/services",
        headers={"X-CSRF-Token": csrf},
        json={
            "name": "Headlight Restoration",
            "category": "Custom Services",
            "short_description": "Restore yellowed headlights for crisp night clarity.",
            "description": "Wet sanding, multi-stage buffing and UV sealant coat.",
            "inclusions": ["Wet sanding", "Clarity polish", "UV coat"],
            "image_url": uploaded_url,
            "estimated_duration_minutes": 40,
            "is_active": True,
            "is_featured": False,
            "is_price_placeholder": False,
            "sort_order": 20,
            "prices_by_category_id": prices,
        },
    )
    assert create_svc.status_code == 201

    # Configure business email, pickup charge & PIN via Business Settings & verify live propagation
    cur_settings = client.get("/api/admin/settings").json()
    cur_settings["email"] = "baripadacarspa@gmail.com"
    cur_settings["pickup_charge"] = 99
    cur_settings["pickup_charge_is_placeholder"] = False
    upd = client.put(
        "/api/admin/settings",
        headers={"X-CSRF-Token": csrf},
        json=cur_settings,
    )
    assert upd.status_code == 200
    assert upd.json()["settings"]["email"] == "baripadacarspa@gmail.com"
    assert "mailto:baripadacarspa@gmail.com" in client.get("/contact").text

    # Edit Full Car Wash pricing & promotional offer dates via Admin -> verify quote updates
    admin_svcs = client.get("/api/admin/services").json()
    full_svc = next(s for s in admin_svcs["services"] if s["slug"] == "full-car-wash")
    veh_id_0 = cat["vehicle_categories"][0]["id"]
    full_svc["prices_by_category_id"][str(veh_id_0)] = 480
    full_svc["promo_prices_by_category_id"][str(veh_id_0)] = 320
    full_svc["promo_valid_from"] = _future_date_str(0)
    full_svc["promo_valid_until"] = _future_date_str(10)
    upd_svc = client.put(
        f"/api/admin/services/{full_svc['id']}",
        headers={"X-CSRF-Token": csrf},
        json={
            "name": full_svc["name"],
            "category": full_svc["category"],
            "short_description": full_svc["short_description"],
            "description": full_svc["description"],
            "inclusions": full_svc["inclusions"],
            "image_url": full_svc["image_url"],
            "estimated_duration_minutes": full_svc["estimated_duration_minutes"],
            "is_active": full_svc["is_active"],
            "is_featured": full_svc["is_featured"],
            "is_price_placeholder": full_svc["is_price_placeholder"],
            "promo_enabled": True,
            "promo_label": "Weekend Special",
            "promo_valid_from": full_svc["promo_valid_from"],
            "promo_valid_until": full_svc["promo_valid_until"],
            "sort_order": full_svc["sort_order"],
            "prices_by_category_id": {int(k): v for k, v in full_svc["prices_by_category_id"].items()},
            "promo_prices_by_category_id": {int(k): v for k, v in full_svc["promo_prices_by_category_id"].items()},
        },
    )
    assert upd_svc.status_code == 200
    new_quote = client.post(
        "/api/quote",
        json={
            "service_ids": [full_svc["id"]],
            "vehicle_category_id": veh_id_0,
            "service_mode": "shop_visit",
            "appointment_date": _future_date_str(2),
        },
    ).json()
    assert new_quote["total_amount"] == 320
    # After offer expires, regular price applies automatically
    expired_quote = client.post(
        "/api/quote",
        json={
            "service_ids": [full_svc["id"]],
            "vehicle_category_id": veh_id_0,
            "service_mode": "shop_visit",
            "appointment_date": _future_date_str(15),
        },
    ).json()
    assert expired_quote["total_amount"] == 480

    # Create a booking and cancel it as admin -> verify slot reopens
    target_date = _future_date_str(5)
    slot_time = client.get(f"/api/availability?date={target_date}").json()["slots"][0]["start_time"]
    svc_id = cat["services"][0]["id"]
    veh_id = cat["vehicle_categories"][0]["id"]
    bk = client.post(
        "/api/bookings",
        json={
            "service_ids": [svc_id],
            "vehicle_category_id": veh_id,
            "full_name": "Cancel Test",
            "phone": "9000011111",
            "appointment_date": target_date,
            "appointment_time": slot_time,
            "service_mode": "shop_visit",
        },
    ).json()

    patch_bk = client.patch(
        f"/api/admin/bookings/{bk['id']}",
        headers={"X-CSRF-Token": csrf},
        json={"status": "cancelled", "admin_notes": "Customer rescheduled"},
    )
    assert patch_bk.status_code == 200
    assert patch_bk.json()["booking"]["status"] == "cancelled"

    slots_now = client.get(f"/api/availability?date={target_date}").json()["slots"]
    match_slot = next(s for s in slots_now if s["start_time"] == slot_time)
    assert match_slot["booked_count"] == 0


def test_production_config_health_and_security_headers(client: TestClient):
    from app.config import Settings, normalize_database_url

    assert (
        normalize_database_url("postgres://user:pass@db.internal:5432/bcs")
        == "postgresql+psycopg://user:pass@db.internal:5432/bcs"
    )
    assert (
        normalize_database_url("postgresql://user:pass@db.internal:5432/bcs")
        == "postgresql+psycopg://user:pass@db.internal:5432/bcs"
    )
    assert (
        normalize_database_url(
            "postgresql://neondb_owner:pass@ep-cool-pooler.aws.neon.tech/neondb?sslmode=require"
        )
        == "postgresql+psycopg://neondb_owner:pass@ep-cool-pooler.aws.neon.tech/neondb?sslmode=require"
    )

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["database"] == "connected"

    login_page = client.get("/admin/login")
    assert login_page.headers.get("x-content-type-options") == "nosniff"
    assert login_page.headers.get("x-frame-options") == "SAMEORIGIN"
    assert login_page.headers.get("cache-control") == "no-store"

    # Production settings enforce non-debug and require SECRET_KEY
    old_env = os.environ.get("APP_ENV")
    old_debug = os.environ.get("DEBUG")
    old_secret = os.environ.get("SECRET_KEY")
    try:
        os.environ["APP_ENV"] = "production"
        os.environ["DEBUG"] = "true"
        os.environ["SECRET_KEY"] = "a" * 64
        prod_cfg = Settings()
        assert prod_cfg.debug is False

        os.environ["SECRET_KEY"] = ""
        with pytest.raises(RuntimeError):
            Settings()
    finally:
        if old_env is not None:
            os.environ["APP_ENV"] = old_env
        if old_debug is not None:
            os.environ["DEBUG"] = old_debug
        if old_secret is not None:
            os.environ["SECRET_KEY"] = old_secret


def test_admin_change_password_and_session_invalidation(client: TestClient):
    # 1. Unauthenticated access blocked
    unauth = client.post(
        "/api/admin/change-password",
        json={
            "current_password": "TestOwner@2026!",
            "new_password": "NewStrongPassword#2026",
            "confirm_new_password": "NewStrongPassword#2026",
        },
    )
    assert unauth.status_code == 401

    # Create a second independent admin session representing another browser/device
    with TestClient(app) as other_client:
        other_login = other_client.post(
            "/api/admin/login",
            json={"email": "owner@test.local", "password": "TestOwner@2026!"},
        )
        assert other_login.status_code == 200
        assert other_client.get("/api/admin/overview").status_code == 200

        csrf = _admin_login(client)

        # Dashboard HTML includes Change Password section
        dash_html = client.get("/admin").text
        assert "Change Password" in dash_html
        assert 'id="changePasswordForm"' in dash_html

        # 2. Missing CSRF blocked
        no_csrf = client.post(
            "/api/admin/change-password",
            json={
                "current_password": "TestOwner@2026!",
                "new_password": "NewStrongPassword#2026",
                "confirm_new_password": "NewStrongPassword#2026",
            },
        )
        assert no_csrf.status_code == 403

        # 3. Password shorter than 12 characters rejected
        too_short = client.post(
            "/api/admin/change-password",
            headers={"X-CSRF-Token": csrf},
            json={
                "current_password": "TestOwner@2026!",
                "new_password": "Short123!",
                "confirm_new_password": "Short123!",
            },
        )
        assert too_short.status_code == 422

        # 4. Mismatched confirmation password rejected
        mismatch = client.post(
            "/api/admin/change-password",
            headers={"X-CSRF-Token": csrf},
            json={
                "current_password": "TestOwner@2026!",
                "new_password": "NewStrongPassword#2026",
                "confirm_new_password": "DifferentPassword#2026",
            },
        )
        assert mismatch.status_code == 422

        # 5. Incorrect current password rejected
        wrong_cur = client.post(
            "/api/admin/change-password",
            headers={"X-CSRF-Token": csrf},
            json={
                "current_password": "WrongCurrentPassword!",
                "new_password": "NewStrongPassword#2026",
                "confirm_new_password": "NewStrongPassword#2026",
            },
        )
        assert wrong_cur.status_code == 400
        assert "incorrect" in wrong_cur.json()["detail"].lower()

        # 6. Successful password change
        changed = client.post(
            "/api/admin/change-password",
            headers={"X-CSRF-Token": csrf},
            json={
                "current_password": "TestOwner@2026!",
                "new_password": "NewStrongPassword#2026",
                "confirm_new_password": "NewStrongPassword#2026",
            },
        )
        assert changed.status_code == 200
        new_csrf = changed.json()["csrf_token"]
        assert new_csrf

        # Active session remains valid with preserved email and works with refreshed CSRF
        me = client.get("/api/admin/me")
        assert me.status_code == 200
        assert me.json()["admin"]["email"] == "owner@test.local"
        assert me.json()["csrf_token"] == new_csrf

        # Other pre-existing admin session is immediately invalidated
        assert other_client.get("/api/admin/overview").status_code == 401
        redir = other_client.get("/admin", follow_redirects=False)
        assert redir.status_code == 302
        assert redir.headers["location"] == "/admin/login"

        # Old password rejected, new password accepted
        assert (
            other_client.post(
                "/api/admin/login",
                json={"email": "owner@test.local", "password": "TestOwner@2026!"},
            ).status_code
            == 401
        )
        assert (
            other_client.post(
                "/api/admin/login",
                json={"email": "owner@test.local", "password": "NewStrongPassword#2026"},
            ).status_code
            == 200
        )


def test_cli_password_recovery_and_data_preservation(client: TestClient):
    from app.models import Administrator, Booking, BusinessSetting, Customer, Service
    from app.recover_admin import (
        AdminRecoveryError,
        recover_admin_password_in_db,
        run_interactive_recovery,
        sanitize_database_target,
    )

    # Credential masking check
    masked = sanitize_database_target(
        "postgres://supersecretuser:supersecretpass@prod-db.render.com:5432/baripada_car_spa"
    )
    assert "supersecretuser" not in masked
    assert "supersecretpass" not in masked
    assert "prod-db.render.com:5432/baripada_car_spa" in masked

    # Seed realistic customer + booking + service data to verify preservation
    cat = client.get("/api/catalog").json()
    svc_id = cat["services"][0]["id"]
    veh_id = cat["vehicle_categories"][0]["id"]
    target_date = _future_date_str(6)
    slot_time = client.get(f"/api/availability?date={target_date}").json()["slots"][0]["start_time"]
    bk = client.post(
        "/api/bookings",
        json={
            "service_ids": [svc_id],
            "vehicle_category_id": veh_id,
            "full_name": "Recovery Test Customer",
            "phone": "9876543299",
            "appointment_date": target_date,
            "appointment_time": slot_time,
            "service_mode": "shop_visit",
        },
    )
    assert bk.status_code == 201
    booking_ref = bk.json()["booking_reference"]

    # Log in an admin session before recovery to verify invalidation afterward
    pre_csrf = _admin_login(client)
    assert client.get("/api/admin/overview").status_code == 200

    # Grab underlying session override from FastAPI dependency
    from sqlalchemy.orm import Session as _SASession

    db_gen = app.dependency_overrides[get_db]()
    db = next(db_gen)
    try:
        test_engine = db.get_bind()
        before_admin = db.query(Administrator).filter(Administrator.email == "owner@test.local").first()
        orig_id = before_admin.id
        orig_email = before_admin.email
        orig_sv = before_admin.session_version
        bookings_before = db.query(Booking).count()
        customers_before = db.query(Customer).count()
        services_before = db.query(Service).count()
        biz_before = db.query(BusinessSetting).filter(BusinessSetting.id == 1).first().address

        # 1. Refuses to create missing admin
        with pytest.raises(AdminRecoveryError):
            recover_admin_password_in_db(
                db,
                "missing-admin@test.local",
                "RecoveredPassword#2026",
                "RecoveredPassword#2026",
            )
        assert db.query(Administrator).count() == 1

        # 2. Refuses weak password or mismatch
        with pytest.raises(AdminRecoveryError):
            recover_admin_password_in_db(db, orig_email, "short", "short")
        with pytest.raises(AdminRecoveryError):
            recover_admin_password_in_db(
                db, orig_email, "RecoveredPassword#2026", "MismatchPassword#2026"
            )

        # 3. Interactive recovery aborts when confirmation != RESET
        rc_abort = run_interactive_recovery(
            email_arg=orig_email,
            input_fn=lambda _prompt: "NOPE",
            secret_input_fn=lambda _prompt: "RecoveredPassword#2026",
            db_session_factory=lambda: _SASession(bind=test_engine),
            target_engine=test_engine,
        )
        assert rc_abort == 1

        # 4. Interactive recovery succeeds with hidden input + RESET confirmation
        rc_ok = run_interactive_recovery(
            email_arg=orig_email,
            input_fn=lambda _prompt: "RESET",
            secret_input_fn=lambda _prompt: "RecoveredPassword#2026",
            db_session_factory=lambda: _SASession(bind=test_engine),
            target_engine=test_engine,
        )
        assert rc_ok == 0

        db.expire_all()
        after_admin = db.query(Administrator).filter(Administrator.id == orig_id).first()
        assert after_admin.email == orig_email
        assert after_admin.session_version == orig_sv + 1
        assert db.query(Booking).count() == bookings_before
        assert db.query(Customer).count() == customers_before
        assert db.query(Service).count() == services_before
        assert db.query(BusinessSetting).filter(BusinessSetting.id == 1).first().address == biz_before
    finally:
        try:
            next(db_gen)
        except StopIteration:
            pass

    # 5. Pre-recovery admin session is invalidated
    assert client.get("/api/admin/overview").status_code == 401
    assert client.post(
        "/api/admin/change-password",
        headers={"X-CSRF-Token": pre_csrf},
        json={
            "current_password": "TestOwner@2026!",
            "new_password": "AnotherPassword#2026",
            "confirm_new_password": "AnotherPassword#2026",
        },
    ).status_code == 401

    # 6. Previous password rejected, recovered password succeeds
    assert (
        client.post(
            "/api/admin/login",
            json={"email": "owner@test.local", "password": "TestOwner@2026!"},
        ).status_code
        == 401
    )
    rec_login = client.post(
        "/api/admin/login",
        json={"email": "owner@test.local", "password": "RecoveredPassword#2026"},
    )
    assert rec_login.status_code == 200
    # Booking preserved
    assert client.get(f"/api/bookings/{booking_ref}").status_code == 200
