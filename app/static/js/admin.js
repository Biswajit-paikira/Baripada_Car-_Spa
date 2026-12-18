/* Admin Dashboard Controller for Baripada Car Spa */

document.addEventListener("DOMContentLoaded", () => {
  let csrfToken = window.__ADMIN_CSRF__ || "";
  const toast = document.getElementById("adminToast");
  let cachedVehicles = [];
  let cachedServices = [];
  let cachedSettings = null;

  function showToast(msg, isError = false) {
    toast.className = `alert ${isError ? "alert-error" : "alert-success"}`;
    toast.textContent = msg;
    toast.classList.remove("hidden");
    setTimeout(() => toast.classList.add("hidden"), 5000);
  }

  async function adminFetch(url, options = {}) {
    return window.BCS.apiFetch(url, {
      ...options,
      headers: {
        "X-CSRF-Token": csrfToken,
        ...(options.headers || {}),
      },
    });
  }

  // Tab switching
  const tabBtns = document.querySelectorAll("#adminTabs .step-pill");
  const tabPanes = document.querySelectorAll(".admin-tab-pane");
  tabBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.dataset.tab;
      tabBtns.forEach((b) => b.classList.toggle("active", b === btn));
      tabPanes.forEach((p) => p.classList.toggle("hidden", p.dataset.tab !== target));
      if (target === "overview") loadOverview();
      if (target === "bookings") loadBookings();
      if (target === "pickups") loadPickups();
      if (target === "services") loadServices();
      if (target === "settings") loadSettings();
      if (target === "enquiries") loadEnquiries();
    });
  });

  // Logout
  document.getElementById("adminLogoutBtn").addEventListener("click", async () => {
    try {
      await adminFetch("/api/admin/logout", { method: "POST" });
    } finally {
      window.location.href = "/admin/login";
    }
  });

  // Overview
  async function loadOverview() {
    try {
      const data = await adminFetch("/api/admin/overview");
      const m = data.metrics;
      const cards = [
        ["Total Bookings", m.total_bookings, "badge-gold"],
        ["Today's Bookings", m.todays_bookings, "badge-blue"],
        ["Pending Bookings", m.pending_bookings, "badge-gold"],
        ["Confirmed Bookings", m.confirmed_bookings, "badge-green"],
        ["Completed Services", m.completed_services, "badge-green"],
        ["Active Pickup Requests", m.pickup_requests, "badge-blue"],
        ["Open Enquiries", m.open_enquiries, "badge-gold"],
      ];
      document.getElementById("overviewMetricsGrid").innerHTML = cards
        .map(
          ([label, val, badge]) =>
            `<div class="card" style="padding:1.2rem;"><span class="badge ${badge}" style="width:fit-content;margin-bottom:0.5rem;">${label}</span><div style="font-size:2rem;font-weight:800;font-family:'Outfit',sans-serif;">${val}</div></div>`
        )
        .join("");

      const body = document.getElementById("recentBookingsBody");
      body.innerHTML = data.recent_bookings.length
        ? data.recent_bookings
            .map(
              (b) => `<tr>
              <td><strong>${window.BCS.escapeHtml(b.booking_reference)}</strong></td>
              <td>${window.BCS.escapeHtml(b.customer_name)}<div class="text-muted" style="font-size:0.8rem;">${window.BCS.escapeHtml(b.customer_phone)}</div></td>
              <td>${b.items.map((i) => window.BCS.escapeHtml(i.service_name)).join(", ")}<div class="text-muted" style="font-size:0.8rem;">${window.BCS.escapeHtml(b.vehicle_category)}</div></td>
              <td>${b.appointment_date} ${b.appointment_time}</td>
              <td>${b.service_mode === "home_pickup" ? "Home Pickup" : "Shop Visit"}</td>
              <td>${window.BCS.formatINR(b.total_amount)}</td>
              <td><span class="badge">${window.BCS.escapeHtml(b.status)}</span></td>
            </tr>`
            )
            .join("")
        : `<tr><td colspan="7" class="text-muted">No bookings yet.</td></tr>`;
    } catch (err) {
      showToast(err.message, true);
    }
  }

  // Bookings
  async function loadBookings() {
    const q = document.getElementById("bkSearch").value.trim();
    const d = document.getElementById("bkDateFilter").value;
    const s = document.getElementById("bkStatusFilter").value;
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (d) params.set("date", d);
    if (s) params.set("status", s);
    try {
      const data = await adminFetch(`/api/admin/bookings?${params.toString()}`);
      const body = document.getElementById("allBookingsBody");
      body.innerHTML = data.bookings.length
        ? data.bookings
            .map((b) => {
              const pickupInfo = b.pickup_request
                ? `<div class="text-muted" style="font-size:0.78rem;">Pickup: ${window.BCS.escapeHtml(b.pickup_request.area_locality)} (${window.BCS.escapeHtml(b.pickup_request.pin_code)})</div>`
                : "";
              return `<tr>
                <td><strong>${window.BCS.escapeHtml(b.booking_reference)}</strong></td>
                <td>${window.BCS.escapeHtml(b.customer_name)}<div class="text-muted" style="font-size:0.8rem;">${window.BCS.escapeHtml(b.customer_phone)}</div></td>
                <td>${b.items.map((i) => window.BCS.escapeHtml(i.service_name)).join(", ")}<div class="text-muted" style="font-size:0.8rem;">${window.BCS.escapeHtml(b.vehicle_category)} ${window.BCS.escapeHtml(b.vehicle_make_model)}</div></td>
                <td>${b.appointment_date}<div class="text-muted" style="font-size:0.8rem;">${b.appointment_time}</div></td>
                <td>${b.service_mode === "home_pickup" ? "Home Pickup" : "Shop Visit"}${pickupInfo}</td>
                <td><strong>${window.BCS.formatINR(b.total_amount)}</strong><div class="text-muted" style="font-size:0.78rem;">${window.BCS.escapeHtml(b.payment_method)} (${window.BCS.escapeHtml(b.payment_status)})</div></td>
                <td>
                  <div style="display:flex;gap:0.4rem;flex-wrap:wrap;align-items:center;">
                    <select class="form-select bk-status-sel" data-id="${b.id}" style="min-height:36px;padding:0.35rem 0.5rem;width:auto;">
                      ${["pending", "confirmed", "in_progress", "completed", "cancelled", "rejected"]
                        .map((st) => `<option value="${st}" ${st === b.status ? "selected" : ""}>${st}</option>`)
                        .join("")}
                    </select>
                    <select class="form-select bk-pay-sel" data-id="${b.id}" style="min-height:36px;padding:0.35rem 0.5rem;width:auto;">
                      ${["unpaid", "pending_verification", "paid", "refunded"]
                        .map((pst) => `<option value="${pst}" ${pst === b.payment_status ? "selected" : ""}>${pst}</option>`)
                        .join("")}
                    </select>
                    <button type="button" class="btn btn-primary btn-sm bk-save-btn" data-id="${b.id}">Update</button>
                  </div>
                </td>
              </tr>`;
            })
            .join("")
        : `<tr><td colspan="7" class="text-muted">No matching bookings found.</td></tr>`;

      document.querySelectorAll(".bk-save-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const id = btn.dataset.id;
          const status = document.querySelector(`.bk-status-sel[data-id="${id}"]`).value;
          const payment_status = document.querySelector(`.bk-pay-sel[data-id="${id}"]`).value;
          try {
            await adminFetch(`/api/admin/bookings/${id}`, {
              method: "PATCH",
              body: JSON.stringify({ status, payment_status }),
            });
            showToast("Booking updated.");
            loadBookings();
          } catch (err) {
            showToast(err.message, true);
          }
        });
      });
    } catch (err) {
      showToast(err.message, true);
    }
  }

  document.getElementById("bkFilterBtn").addEventListener("click", loadBookings);
  document.getElementById("bkClearBtn").addEventListener("click", () => {
    document.getElementById("bkSearch").value = "";
    document.getElementById("bkDateFilter").value = "";
    document.getElementById("bkStatusFilter").value = "";
    loadBookings();
  });

  // Pickups
  async function loadPickups() {
    const st = document.getElementById("pkStatusFilter").value;
    const params = st ? `?status=${encodeURIComponent(st)}` : "";
    try {
      const data = await adminFetch(`/api/admin/pickups${params}`);
      const body = document.getElementById("pickupsBody");
      const statuses = [
        "requested",
        "accepted",
        "pickup_scheduled",
        "vehicle_collected",
        "service_in_progress",
        "ready_for_delivery",
        "delivered",
        "cancelled",
      ];
      body.innerHTML = data.pickups.length
        ? data.pickups
            .map(
              (p) => `<tr>
              <td><strong>${window.BCS.escapeHtml(p.pickup_reference)}</strong>${p.booking_reference ? `<div class="text-muted" style="font-size:0.78rem;">Booking: ${window.BCS.escapeHtml(p.booking_reference)}</div>` : ""}</td>
              <td>${window.BCS.escapeHtml(p.customer_name)} (${window.BCS.escapeHtml(p.contact_phone)})<div class="text-muted" style="font-size:0.8rem;">${window.BCS.escapeHtml(p.vehicle_category)} ${window.BCS.escapeHtml(p.vehicle_make_model)}</div></td>
              <td>${window.BCS.escapeHtml(p.address_line)}, ${window.BCS.escapeHtml(p.area_locality)} - ${window.BCS.escapeHtml(p.pin_code)}<div class="text-muted" style="font-size:0.78rem;">${window.BCS.escapeHtml(p.landmark)}</div></td>
              <td>${p.pickup_date}<div class="text-muted" style="font-size:0.8rem;">${window.BCS.escapeHtml(p.preferred_pickup_time)}</div></td>
              <td>
                <div style="display:flex;gap:0.4rem;flex-wrap:wrap;align-items:center;">
                  <select class="form-select pk-status-sel" data-id="${p.id}" style="min-height:36px;padding:0.35rem 0.5rem;width:auto;">
                    ${statuses.map((s) => `<option value="${s}" ${s === p.status ? "selected" : ""}>${s}</option>`).join("")}
                  </select>
                  <input type="text" class="form-control pk-staff-inp" data-id="${p.id}" value="${window.BCS.escapeHtml(p.assigned_staff)}" placeholder="Assign staff" style="min-height:36px;padding:0.35rem 0.5rem;width:135px;" />
                  <button type="button" class="btn btn-primary btn-sm pk-save-btn" data-id="${p.id}">Save</button>
                </div>
              </td>
            </tr>`
            )
            .join("")
        : `<tr><td colspan="5" class="text-muted">No pickup requests found.</td></tr>`;

      document.querySelectorAll(".pk-save-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const id = btn.dataset.id;
          const status = document.querySelector(`.pk-status-sel[data-id="${id}"]`).value;
          const assigned_staff = document.querySelector(`.pk-staff-inp[data-id="${id}"]`).value;
          try {
            await adminFetch(`/api/admin/pickups/${id}`, {
              method: "PATCH",
              body: JSON.stringify({ status, assigned_staff }),
            });
            showToast("Pickup request updated.");
          } catch (err) {
            showToast(err.message, true);
          }
        });
      });
    } catch (err) {
      showToast(err.message, true);
    }
  }
  document.getElementById("pkStatusFilter").addEventListener("change", loadPickups);

  // Services
  const svcModal = document.getElementById("serviceModal");
  function openServiceModal(svc = null) {
    document.getElementById("serviceModalTitle").textContent = svc ? `Edit: ${svc.name}` : "Add New Service";
    document.getElementById("svcId").value = svc ? svc.id : "";
    document.getElementById("svcName").value = svc ? svc.name : "";
    document.getElementById("svcCategory").value = svc ? svc.category : "Car Wash";
    document.getElementById("svcShortDesc").value = svc ? svc.short_description : "";
    document.getElementById("svcDesc").value = svc ? svc.description : "";
    document.getElementById("svcInclusions").value = svc ? (svc.inclusions || []).join("\n") : "";
    document.getElementById("svcDuration").value = svc ? svc.estimated_duration_minutes : 45;
    document.getElementById("svcSort").value = svc ? svc.sort_order : 10;
    document.getElementById("svcImageUrl").value = svc ? svc.image_url : "/static/assets/services/foam-wash.webp";
    document.getElementById("svcActive").checked = svc ? svc.is_active : true;
    document.getElementById("svcFeatured").checked = svc ? svc.is_featured : false;
    document.getElementById("svcPlaceholder").checked = svc ? svc.is_price_placeholder : true;
    document.getElementById("svcPromoEnabled").checked = svc ? Boolean(svc.promo_enabled) : false;
    document.getElementById("svcPromoLabel").value = svc ? svc.promo_label || "" : "";
    document.getElementById("svcPromoFrom").value = svc ? svc.promo_valid_from || "" : "";
    document.getElementById("svcPromoUntil").value = svc ? svc.promo_valid_until || "" : "";

    const pricesEditor = document.getElementById("svcVehiclePricesEditor");
    pricesEditor.innerHTML = cachedVehicles
      .map((v) => {
        const val = svc && svc.prices_by_category_id ? svc.prices_by_category_id[v.id] ?? 0 : 0;
        const pval =
          svc && svc.promo_prices_by_category_id && svc.promo_prices_by_category_id[v.id] != null
            ? svc.promo_prices_by_category_id[v.id]
            : "";
        return `<div class="card" style="padding:0.75rem;">
          <div style="font-weight:600;margin-bottom:0.45rem;font-size:0.88rem;">${window.BCS.escapeHtml(v.name)}</div>
          <div class="grid-2" style="gap:0.5rem;">
            <div class="form-group" style="margin-bottom:0;">
              <label class="form-label" style="font-size:0.76rem;">Regular (₹)</label>
              <input type="number" min="0" class="form-control svc-cat-price" data-cat-id="${v.id}" value="${val}" style="min-height:38px;" />
            </div>
            <div class="form-group" style="margin-bottom:0;">
              <label class="form-label" style="font-size:0.76rem;">Promo (₹)</label>
              <input type="number" min="0" class="form-control svc-cat-promo-price" data-cat-id="${v.id}" value="${pval}" placeholder="Optional" style="min-height:38px;" />
            </div>
          </div>
        </div>`;
      })
      .join("");
    svcModal.classList.add("open");
  }

  document.getElementById("closeServiceModal").addEventListener("click", () => svcModal.classList.remove("open"));
  document.getElementById("newServiceBtn").addEventListener("click", () => openServiceModal(null));

  document.getElementById("svcImageUpload").addEventListener("change", async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    try {
      const res = await fetch("/api/admin/services/upload-image", {
        method: "POST",
        credentials: "same-origin",
        headers: { "X-CSRF-Token": csrfToken },
        body: fd,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Upload failed");
      document.getElementById("svcImageUrl").value = data.image_url;
      showToast("Service photo uploaded.");
    } catch (err) {
      showToast(err.message, true);
    }
  });

  document.getElementById("serviceUpsertForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = document.getElementById("svcId").value;
    const prices_by_category_id = {};
    const promo_prices_by_category_id = {};
    document.querySelectorAll(".svc-cat-price").forEach((inp) => {
      prices_by_category_id[Number(inp.dataset.catId)] = Number(inp.value || 0);
    });
    document.querySelectorAll(".svc-cat-promo-price").forEach((inp) => {
      const raw = inp.value.trim();
      promo_prices_by_category_id[Number(inp.dataset.catId)] = raw === "" ? null : Number(raw);
    });
    const payload = {
      name: document.getElementById("svcName").value.trim(),
      category: document.getElementById("svcCategory").value.trim(),
      short_description: document.getElementById("svcShortDesc").value.trim(),
      description: document.getElementById("svcDesc").value.trim(),
      inclusions: document
        .getElementById("svcInclusions")
        .value.split("\n")
        .map((s) => s.trim())
        .filter(Boolean),
      image_url: document.getElementById("svcImageUrl").value.trim(),
      estimated_duration_minutes: Number(document.getElementById("svcDuration").value),
      sort_order: Number(document.getElementById("svcSort").value),
      is_active: document.getElementById("svcActive").checked,
      is_featured: document.getElementById("svcFeatured").checked,
      is_price_placeholder: document.getElementById("svcPlaceholder").checked,
      promo_enabled: document.getElementById("svcPromoEnabled").checked,
      promo_label: document.getElementById("svcPromoLabel").value.trim(),
      promo_valid_from: document.getElementById("svcPromoFrom").value || null,
      promo_valid_until: document.getElementById("svcPromoUntil").value || null,
      prices_by_category_id,
      promo_prices_by_category_id,
    };
    try {
      if (id) {
        await adminFetch(`/api/admin/services/${id}`, { method: "PUT", body: JSON.stringify(payload) });
        showToast("Service updated.");
      } else {
        await adminFetch("/api/admin/services", { method: "POST", body: JSON.stringify(payload) });
        showToast("Service created.");
      }
      svcModal.classList.remove("open");
      loadServices();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  async function loadServices() {
    try {
      const data = await adminFetch("/api/admin/services");
      cachedVehicles = data.vehicle_categories;
      cachedServices = data.services;
      const body = document.getElementById("servicesAdminBody");
      body.innerHTML = cachedServices
        .map((s) => {
          const priceSummary = cachedVehicles
            .map((v) => {
              const reg = s.prices_by_category_id[v.id] ?? 0;
              const pr = s.promo_prices_by_category_id?.[v.id];
              return s.promo_enabled && pr != null
                ? `${v.name.split(" ")[0]}: ₹${pr} (reg ₹${reg})`
                : `${v.name.split(" ")[0]}: ₹${reg}`;
            })
            .join(" | ");
          const promoBadge = s.promo_enabled
            ? `<span class="badge badge-gold" style="margin-left:0.35rem;">${window.BCS.escapeHtml(s.promo_label || "Promo")}</span>`
            : "";
          return `<tr>
            <td><strong>${window.BCS.escapeHtml(s.name)}</strong>${promoBadge}<div class="text-muted" style="font-size:0.8rem;">${window.BCS.escapeHtml(s.category)}</div></td>
            <td>${s.estimated_duration_minutes} mins</td>
            <td style="font-size:0.82rem;">${priceSummary}</td>
            <td>${s.is_active ? '<span class="badge badge-green">Active</span>' : '<span class="badge badge-red">Inactive</span>'}</td>
            <td>
              <button type="button" class="btn btn-outline btn-sm svc-edit-btn" data-id="${s.id}">Edit</button>
              ${s.is_active ? `<button type="button" class="btn btn-outline btn-sm svc-deact-btn" data-id="${s.id}">Disable</button>` : ""}
            </td>
          </tr>`;
        })
        .join("");

      document.querySelectorAll(".svc-edit-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          const svc = cachedServices.find((x) => x.id === Number(btn.dataset.id));
          if (svc) openServiceModal(svc);
        });
      });
      document.querySelectorAll(".svc-deact-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            await adminFetch(`/api/admin/services/${btn.dataset.id}`, { method: "DELETE" });
            showToast("Service disabled.");
            loadServices();
          } catch (err) {
            showToast(err.message, true);
          }
        });
      });
    } catch (err) {
      showToast(err.message, true);
    }
  }

  // Slots
  const slotDateInp = document.getElementById("adminSlotDate");
  slotDateInp.value = new Date().toISOString().split("T")[0];
  async function loadAdminSlots() {
    const container = document.getElementById("adminSlotsContainer");
    try {
      const data = await adminFetch(`/api/admin/slots?date=${encodeURIComponent(slotDateInp.value)}`);
      if (!data.is_open) {
        container.innerHTML = `<div class="alert alert-warning">${window.BCS.escapeHtml(data.reason)}</div>`;
        return;
      }
      container.innerHTML = data.slots
        .map(
          (sl) => `<div class="card" style="padding:0.9rem;">
            <strong>${sl.start_time} - ${sl.end_time}</strong>
            <div class="text-muted" style="font-size:0.8rem;margin:0.35rem 0;">Booked: ${sl.booked_count} / ${sl.capacity}</div>
            <button type="button" class="btn btn-sm ${sl.is_blocked ? "btn-primary" : "btn-outline"} slot-toggle-btn" data-time="${sl.start_time}" data-blocked="${sl.is_blocked ? "1" : "0"}">
              ${sl.is_blocked ? "Unblock Slot" : "Block Slot"}
            </button>
          </div>`
        )
        .join("");

      document.querySelectorAll(".slot-toggle-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const isBlocked = btn.dataset.blocked === "1";
          try {
            await adminFetch("/api/admin/slots/toggle", {
              method: "POST",
              body: JSON.stringify({
                slot_date: slotDateInp.value,
                start_time: btn.dataset.time,
                is_blocked: !isBlocked,
              }),
            });
            loadAdminSlots();
          } catch (err) {
            showToast(err.message, true);
          }
        });
      });
    } catch (err) {
      showToast(err.message, true);
    }
  }
  document.getElementById("loadAdminSlotsBtn").addEventListener("click", loadAdminSlots);

  // Business Settings
  const daysOrder = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];
  async function loadSettings() {
    try {
      const s = await adminFetch("/api/admin/settings");
      cachedSettings = s;
      document.getElementById("setBizName").value = s.business_name;
      document.getElementById("setTagline").value = s.tagline;
      document.getElementById("setAddress").value = s.address;
      document.getElementById("setPinCode").value = s.pin_code || "757002";
      document.getElementById("setMapsUrl").value = s.google_maps_url;
      document.getElementById("setLat").value = s.latitude ?? "";
      document.getElementById("setLng").value = s.longitude ?? "";
      document.getElementById("setPhone1").value = s.phone_primary;
      document.getElementById("setPhone2").value = s.phone_secondary;
      document.getElementById("setWhatsapp").value = s.whatsapp_number;
      document.getElementById("setEmail").value = s.email;
      document.getElementById("setSlotDur").value = s.slot_duration_minutes;
      document.getElementById("setSlotCap").value = s.slot_capacity;
      document.getElementById("setLeadHrs").value = s.booking_lead_hours;
      document.getElementById("setMaxDays").value = s.max_advance_days;
      document.getElementById("setAllowMulti").checked = s.allow_multi_service;
      document.getElementById("setPickupEnabled").checked = s.home_pickup_enabled;
      document.getElementById("setPickupPlaceholder").checked = s.pickup_charge_is_placeholder;
      document.getElementById("setHoursPlaceholder").checked = s.hours_is_placeholder;
      document.getElementById("setPickupCharge").value = s.pickup_charge;
      document.getElementById("setPickupMinOrder").value = s.pickup_min_order_amount;
      document.getElementById("setHolidays").value = (s.holidays || []).join(", ");
      document.getElementById("setPickupAreas").value = (s.pickup_areas || [])
        .map((a) => `${a.area} | ${a.pin_code} | ${a.active ? "active" : "inactive"}`)
        .join("\n");
      document.getElementById("setPayShop").checked = Boolean(s.payment_methods?.pay_at_shop);
      document.getElementById("setPayAfter").checked = Boolean(s.payment_methods?.pay_after_service);
      document.getElementById("setPayAdvance").checked = Boolean(s.payment_methods?.advance_payment);

      document.getElementById("openingHoursEditor").innerHTML = daysOrder
        .map((day) => {
          const cfg = s.opening_hours[day] || { open: "08:00", close: "21:00", is_open: true };
          return `<div style="display:flex;flex-wrap:wrap;gap:0.75rem;align-items:center;">
            <strong style="width:105px;text-transform:capitalize;">${day}</strong>
            <label><input type="checkbox" class="hr-open-chk" data-day="${day}" ${cfg.is_open ? "checked" : ""} /> Open</label>
            <input type="time" class="form-control hr-open-time" data-day="${day}" value="${cfg.open || "08:00"}" style="width:140px;min-height:38px;" />
            <span>to</span>
            <input type="time" class="form-control hr-close-time" data-day="${day}" value="${cfg.close || "21:00"}" style="width:140px;min-height:38px;" />
          </div>`;
        })
        .join("");
    } catch (err) {
      showToast(err.message, true);
    }
  }

  document.getElementById("businessSettingsForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const opening_hours = {};
    daysOrder.forEach((day) => {
      opening_hours[day] = {
        is_open: document.querySelector(`.hr-open-chk[data-day="${day}"]`).checked,
        open: document.querySelector(`.hr-open-time[data-day="${day}"]`).value,
        close: document.querySelector(`.hr-close-time[data-day="${day}"]`).value,
      };
    });
    const pickup_areas = document
      .getElementById("setPickupAreas")
      .value.split("\n")
      .map((line) => line.trim())
      .filter(Boolean)
      .map((line) => {
        const [area, pin_code, state] = line.split("|").map((p) => p.trim());
        return { area: area || "", pin_code: pin_code || "", active: (state || "active") !== "inactive" };
      });
    const holidays = document
      .getElementById("setHolidays")
      .value.split(",")
      .map((x) => x.trim())
      .filter(Boolean);

    const payload = {
      business_name: document.getElementById("setBizName").value.trim(),
      tagline: document.getElementById("setTagline").value.trim(),
      address: document.getElementById("setAddress").value.trim(),
      pin_code: document.getElementById("setPinCode").value.trim(),
      google_maps_url: document.getElementById("setMapsUrl").value.trim(),
      latitude: document.getElementById("setLat").value ? Number(document.getElementById("setLat").value) : null,
      longitude: document.getElementById("setLng").value ? Number(document.getElementById("setLng").value) : null,
      phone_primary: document.getElementById("setPhone1").value.trim(),
      phone_secondary: document.getElementById("setPhone2").value.trim(),
      whatsapp_number: document.getElementById("setWhatsapp").value.trim(),
      email: document.getElementById("setEmail").value.trim(),
      opening_hours,
      holidays,
      slot_duration_minutes: Number(document.getElementById("setSlotDur").value),
      slot_capacity: Number(document.getElementById("setSlotCap").value),
      booking_lead_hours: Number(document.getElementById("setLeadHrs").value),
      max_advance_days: Number(document.getElementById("setMaxDays").value),
      allow_multi_service: document.getElementById("setAllowMulti").checked,
      home_pickup_enabled: document.getElementById("setPickupEnabled").checked,
      pickup_charge: Number(document.getElementById("setPickupCharge").value),
      pickup_charge_is_placeholder: document.getElementById("setPickupPlaceholder").checked,
      pickup_min_order_amount: Number(document.getElementById("setPickupMinOrder").value),
      pickup_areas,
      pickup_availability_note: cachedSettings?.pickup_availability_note || "",
      payment_methods: {
        pay_at_shop: document.getElementById("setPayShop").checked,
        pay_after_service: document.getElementById("setPayAfter").checked,
        advance_payment: document.getElementById("setPayAdvance").checked,
      },
      hours_is_placeholder: document.getElementById("setHoursPlaceholder").checked,
    };

    try {
      await adminFetch("/api/admin/settings", { method: "PUT", body: JSON.stringify(payload) });
      showToast("Business settings saved.");
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // Enquiries
  async function loadEnquiries() {
    try {
      const data = await adminFetch("/api/admin/enquiries");
      const body = document.getElementById("enquiriesBody");
      body.innerHTML = data.enquiries.length
        ? data.enquiries
            .map(
              (eq) => `<tr>
              <td><strong>${window.BCS.escapeHtml(eq.full_name)}</strong><div class="text-muted" style="font-size:0.8rem;">${window.BCS.escapeHtml(eq.phone)}</div></td>
              <td><strong>${window.BCS.escapeHtml(eq.subject)}</strong><div class="text-muted" style="font-size:0.84rem;">${window.BCS.escapeHtml(eq.message)}</div></td>
              <td style="font-size:0.82rem;">${eq.created_at.slice(0, 10)}</td>
              <td>
                <select class="form-select eq-status-sel" data-id="${eq.id}" style="min-height:36px;width:auto;">
                  ${["new", "contacted", "resolved"].map((s) => `<option value="${s}" ${s === eq.status ? "selected" : ""}>${s}</option>`).join("")}
                </select>
              </td>
            </tr>`
            )
            .join("")
        : `<tr><td colspan="4" class="text-muted">No enquiries yet.</td></tr>`;

      document.querySelectorAll(".eq-status-sel").forEach((sel) => {
        sel.addEventListener("change", async () => {
          try {
            await adminFetch(`/api/admin/enquiries/${sel.dataset.id}`, {
              method: "PATCH",
              body: JSON.stringify({ status: sel.value }),
            });
            showToast("Enquiry status updated.");
          } catch (err) {
            showToast(err.message, true);
          }
        });
      });
    } catch (err) {
      showToast(err.message, true);
    }
  }

  // Change Password
  const cpForm = document.getElementById("changePasswordForm");
  if (cpForm) {
    cpForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const alertEl = document.getElementById("changePasswordAlert");
      const btn = document.getElementById("cpSubmitBtn");
      const currentPassword = document.getElementById("cpCurrentPassword").value;
      const newPassword = document.getElementById("cpNewPassword").value;
      const confirmPassword = document.getElementById("cpConfirmPassword").value;

      alertEl.classList.add("hidden");
      if (newPassword.trim().length < 12) {
        alertEl.className = "alert alert-error";
        alertEl.textContent = "New password must be at least 12 characters long.";
        alertEl.classList.remove("hidden");
        return;
      }
      if (newPassword !== confirmPassword) {
        alertEl.className = "alert alert-error";
        alertEl.textContent = "New password and confirmation password do not match.";
        alertEl.classList.remove("hidden");
        return;
      }

      btn.disabled = true;
      btn.textContent = "Updating Password...";
      try {
        const res = await adminFetch("/api/admin/change-password", {
          method: "POST",
          body: JSON.stringify({
            current_password: currentPassword,
            new_password: newPassword,
            confirm_new_password: confirmPassword,
          }),
        });
        if (res.csrf_token) {
          csrfToken = res.csrf_token;
        }
        cpForm.reset();
        alertEl.className = "alert alert-success";
        alertEl.textContent = res.message || "Password updated successfully.";
        alertEl.classList.remove("hidden");
        showToast("Admin password updated.");
      } catch (err) {
        alertEl.className = "alert alert-error";
        alertEl.textContent = err.message;
        alertEl.classList.remove("hidden");
      } finally {
        btn.disabled = false;
        btn.textContent = "Update Password";
      }
    });
  }

  loadOverview();
});
