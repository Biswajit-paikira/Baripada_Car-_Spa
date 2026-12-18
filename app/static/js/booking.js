/* 9-Step Interactive Online Booking Engine for Baripada Car Spa */

document.addEventListener("DOMContentLoaded", () => {
  const boot = window.__BOOKING_BOOTSTRAP__ || {};
  const panes = document.querySelectorAll(".wizard-pane");
  const pills = document.querySelectorAll("#bookingStepper .step-pill");
  const alertBox = document.getElementById("bookingAlert");
  const prevBtn = document.getElementById("wizardPrevBtn");
  const nextBtn = document.getElementById("wizardNextBtn");
  const submitBtn = document.getElementById("wizardSubmitBtn");

  const dateInput = document.getElementById("appointmentDate");
  const dateStatusInfo = document.getElementById("dateStatusInfo");
  const slotsContainer = document.getElementById("slotsContainer");
  const slotsLoading = document.getElementById("slotsLoading");
  const slotsEmptyAlert = document.getElementById("slotsEmptyAlert");
  const selectedDateLabel = document.getElementById("selectedDateLabel");

  const pickupArea = document.getElementById("pickupArea");
  const pickupPin = document.getElementById("pickupPin");
  const pickupPhone = document.getElementById("pickupPhone");
  const pickupAreaCheckResult = document.getElementById("pickupAreaCheckResult");
  const summaryContent = document.getElementById("summaryContent");

  let currentStep = 1;
  let selectedSlotTime = "";
  let cachedQuote = null;
  let idempotencyKey =
    (window.crypto && crypto.randomUUID ? crypto.randomUUID() : "bcs-" + Date.now() + "-" + Math.random().toString(16).slice(2));

  // Configure date picker bounds (today to maxAdvanceDays)
  const now = new Date();
  const fmtDate = (d) => {
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, "0");
    const day = String(d.getDate()).padStart(2, "0");
    return `${y}-${m}-${day}`;
  };
  const maxDate = new Date(now);
  maxDate.setDate(now.getDate() + (boot.maxAdvanceDays || 30));
  if (dateInput) {
    dateInput.min = fmtDate(now);
    dateInput.max = fmtDate(maxDate);
    dateInput.value = fmtDate(now);
  }

  // Preselect service / vehicle / mode from query params
  if (boot.preselectService) {
    const card = document.querySelector(`.wizard-service-card[data-slug="${CSS.escape(boot.preselectService)}"]`);
    if (card) {
      const inp = card.querySelector("input");
      if (inp) inp.checked = true;
    }
  }
  if (boot.preselectVehicle) {
    const vehInput = document.querySelector(`input[name="vehicle_category"][value="${CSS.escape(boot.preselectVehicle)}"]`);
    if (vehInput) vehInput.checked = true;
  }
  if (boot.preselectMode === "home_pickup" && boot.homePickupEnabled) {
    const modeInput = document.querySelector('input[name="service_mode"][value="home_pickup"]');
    if (modeInput) modeInput.checked = true;
  }

  function showError(msg) {
    alertBox.textContent = msg;
    alertBox.classList.remove("hidden");
    alertBox.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function clearError() {
    alertBox.classList.add("hidden");
    alertBox.textContent = "";
  }

  function getSelectedServiceIds() {
    return Array.from(document.querySelectorAll('input[name="selected_service"]:checked')).map((el) =>
      Number(el.value)
    );
  }

  function getSelectedVehicleId() {
    const el = document.querySelector('input[name="vehicle_category"]:checked');
    return el ? Number(el.value) : 0;
  }

  function getServiceMode() {
    const el = document.querySelector('input[name="service_mode"]:checked');
    return el ? el.value : "shop_visit";
  }

  function syncSelectableStyles() {
    document.querySelectorAll(".selectable-card").forEach((card) => {
      const inp = card.querySelector("input");
      if (inp) card.classList.toggle("selected", inp.checked);
    });
  }
  document.addEventListener("change", syncSelectableStyles);
  syncSelectableStyles();

  async function loadSlotsForDate() {
    const targetDate = dateInput.value;
    selectedSlotTime = "";
    slotsContainer.innerHTML = "";
    slotsEmptyAlert.classList.add("hidden");
    dateStatusInfo.classList.add("hidden");
    if (!targetDate) return;

    selectedDateLabel.textContent = targetDate;
    slotsLoading.classList.remove("hidden");
    try {
      const data = await window.BCS.apiFetch(`/api/availability?date=${encodeURIComponent(targetDate)}`);
      slotsLoading.classList.add("hidden");
      if (!data.is_open || !data.slots || data.slots.length === 0) {
        const reason = data.reason || "No available appointment slots for this date.";
        slotsEmptyAlert.textContent = reason;
        slotsEmptyAlert.classList.remove("hidden");
        dateStatusInfo.textContent = reason;
        dateStatusInfo.classList.remove("hidden");
        return false;
      }
      data.slots.forEach((slot) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "slot-btn";
        btn.innerHTML = `<div>${slot.start_time} - ${slot.end_time}</div><div style="font-size:0.74rem;opacity:0.8;margin-top:0.2rem;">${slot.remaining} bay(s) left</div>`;
        btn.addEventListener("click", () => {
          document.querySelectorAll(".slot-btn").forEach((b) => b.classList.remove("selected"));
          btn.classList.add("selected");
          selectedSlotTime = slot.start_time;
          clearError();
        });
        slotsContainer.appendChild(btn);
      });
      return true;
    } catch (err) {
      slotsLoading.classList.add("hidden");
      slotsEmptyAlert.textContent = err.message;
      slotsEmptyAlert.classList.remove("hidden");
      return false;
    }
  }

  async function checkPickupZone() {
    const area = (pickupArea.value || "").trim();
    const pin = (pickupPin.value || "").trim();
    if (!area || pin.length !== 6) return true;
    try {
      const res = await window.BCS.apiFetch(
        `/api/pickup/check-area?area_locality=${encodeURIComponent(area)}&pin_code=${encodeURIComponent(pin)}`
      );
      pickupAreaCheckResult.classList.remove("hidden", "alert-success", "alert-error");
      if (res.serviceable) {
        pickupAreaCheckResult.classList.add("alert-success");
        pickupAreaCheckResult.textContent = res.message;
      } else {
        pickupAreaCheckResult.classList.add("alert-error");
        pickupAreaCheckResult.textContent = res.message;
      }
      return res.serviceable;
    } catch {
      return false;
    }
  }

  if (pickupArea) pickupArea.addEventListener("blur", checkPickupZone);
  if (pickupPin) pickupPin.addEventListener("blur", checkPickupZone);

  async function renderSummary() {
    const svcIds = getSelectedServiceIds();
    const vehId = getSelectedVehicleId();
    const mode = getServiceMode();
    summaryContent.innerHTML = "<p class='text-muted'>Calculating authoritative pricing...</p>";
    const quote = await window.BCS.apiFetch("/api/quote", {
      method: "POST",
      body: JSON.stringify({
        service_ids: svcIds,
        vehicle_category_id: vehId,
        service_mode: mode,
        appointment_date: dateInput.value,
      }),
    });
    cachedQuote = quote;

    const fullName = window.BCS.escapeHtml(document.getElementById("custFullName").value.trim());
    const phone = window.BCS.escapeHtml(document.getElementById("custPhone").value.trim());
    const makeModel = window.BCS.escapeHtml(document.getElementById("vehicleMakeModel").value.trim());
    const itemsHtml = quote.items
      .map(
        (it) =>
          `<li style="display:flex;justify-content:space-between;gap:1rem;padding:0.3rem 0;"><span>${window.BCS.escapeHtml(
            it.service_name
          )} (~${it.duration_minutes} mins)${
            it.promo_applied
              ? ` <span class="badge badge-gold" style="font-size:0.7rem;padding:0.1rem 0.45rem;">${window.BCS.escapeHtml(
                  it.promo_label || "Promo"
                )}</span>`
              : ""
          }</span><strong>${window.BCS.formatINR(it.unit_price)}${
            it.promo_applied && it.regular_price > it.unit_price
              ? ` <span class="text-muted" style="font-size:0.8rem;text-decoration:line-through;font-weight:400;">${window.BCS.formatINR(
                  it.regular_price
                )}</span>`
              : ""
          }</strong></li>`
      )
      .join("");

    const pickupHtml =
      mode === "home_pickup"
        ? `<div style="margin-top:0.85rem;padding-top:0.85rem;border-top:1px solid var(--border-subtle);font-size:0.9rem;">
            <strong>Home Pickup Details:</strong><br/>
            ${window.BCS.escapeHtml(document.getElementById("pickupAddress").value.trim())},
            ${window.BCS.escapeHtml(pickupArea.value.trim())} - ${window.BCS.escapeHtml(pickupPin.value.trim())}
            <br/>Preferred Pickup Time: ${window.BCS.escapeHtml(document.getElementById("pickupPrefTime").value.trim())}
           </div>`
        : `<div style="margin-top:0.85rem;padding-top:0.85rem;border-top:1px solid var(--border-subtle);font-size:0.9rem;">
            <strong>Service Location:</strong> Visit Baripada Car Spa
           </div>`;

    summaryContent.innerHTML = `
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:0.75rem;margin-bottom:1rem;font-size:0.92rem;">
        <div><span class="text-muted">Customer:</span> <strong>${fullName}</strong> (${phone})</div>
        <div><span class="text-muted">Vehicle:</span> <strong>${window.BCS.escapeHtml(quote.vehicle.name)}</strong>${makeModel ? ` (${makeModel})` : ""}</div>
        <div><span class="text-muted">Date &amp; Time:</span> <strong>${dateInput.value} at ${selectedSlotTime}</strong></div>
        <div><span class="text-muted">Mode:</span> <strong>${mode === "home_pickup" ? "Home Pickup & Drop-Off" : "Shop Visit"}</strong></div>
      </div>
      <div style="border-top:1px solid var(--border-subtle);padding-top:0.85rem;">
        <ul style="list-style:none;margin:0;padding:0;">${itemsHtml}</ul>
        <div style="display:flex;justify-content:space-between;padding:0.45rem 0;border-top:1px dashed var(--border-subtle);margin-top:0.45rem;">
          <span class="text-muted">Service Subtotal</span>
          <span>${window.BCS.formatINR(quote.service_subtotal)}</span>
        </div>
        <div style="display:flex;justify-content:space-between;padding:0.3rem 0;">
          <span class="text-muted">Home Pickup Charge</span>
          <span>${window.BCS.formatINR(quote.pickup_charge)}</span>
        </div>
        <div style="display:flex;justify-content:space-between;padding:0.65rem 0 0;font-size:1.18rem;color:var(--gold);font-weight:700;">
          <span>Total Estimated Amount</span>
          <span>${window.BCS.formatINR(quote.total_amount)}</span>
        </div>
        ${
          quote.has_placeholder_pricing
            ? `<div class="text-muted" style="font-size:0.8rem;margin-top:0.4rem;">Note: Includes editable placeholder rates pending final owner confirmation.</div>`
            : ""
        }
      </div>
      ${pickupHtml}
    `;
  }

  async function validateStep(step) {
    clearError();
    if (step === 1) {
      if (getSelectedServiceIds().length === 0) {
        showError("Please select at least one service to continue.");
        return false;
      }
      return true;
    }
    if (step === 2) {
      if (!getSelectedVehicleId()) {
        showError("Please select a vehicle category.");
        return false;
      }
      return true;
    }
    if (step === 3) {
      const name = document.getElementById("custFullName").value.trim();
      const phone = document.getElementById("custPhone").value.replace(/\D/g, "");
      if (name.length < 2) {
        showError("Please enter your full name.");
        return false;
      }
      const norm = phone.length === 12 && phone.startsWith("91") ? phone.slice(2) : phone.length === 11 && phone.startsWith("0") ? phone.slice(1) : phone;
      if (!/^[6-9]\d{9}$/.test(norm)) {
        showError("Please enter a valid 10-digit Indian mobile number.");
        return false;
      }
      if (pickupPhone && !pickupPhone.value.trim()) {
        pickupPhone.value = norm;
      }
      return true;
    }
    if (step === 4) {
      if (!dateInput.value) {
        showError("Please choose an appointment date.");
        return false;
      }
      const avail = await window.BCS.apiFetch(`/api/availability?date=${encodeURIComponent(dateInput.value)}`);
      if (!avail.is_open || !avail.slots.length) {
        const reason = avail.reason || "No available slots on this date.";
        dateStatusInfo.textContent = reason;
        dateStatusInfo.classList.remove("hidden");
        showError(reason);
        return false;
      }
      return true;
    }
    if (step === 5) {
      if (!selectedSlotTime) {
        showError("Please select an available time slot.");
        return false;
      }
      return true;
    }
    if (step === 7 && getServiceMode() === "home_pickup") {
      const addr = document.getElementById("pickupAddress").value.trim();
      const area = pickupArea.value.trim();
      const pin = pickupPin.value.trim();
      const prefTime = document.getElementById("pickupPrefTime").value.trim();
      const pPhone = pickupPhone.value.replace(/\D/g, "");
      if (area.length < 2 || !/^\d{6}$/.test(pin) || addr.length < 5 || prefTime.length < 3 || pPhone.length < 10) {
        showError("Please fill all required pickup address, area, 6-digit PIN code, time, and contact details.");
        return false;
      }
      const serviceable = await checkPickupZone();
      if (!serviceable) {
        showError("The entered pickup area/PIN is outside our configured pickup zones.");
        return false;
      }
      return true;
    }
    return true;
  }

  async function goToStep(step) {
    currentStep = step;
    panes.forEach((p) => p.classList.toggle("hidden", Number(p.dataset.step) !== step));
    pills.forEach((pill) => {
      const s = Number(pill.dataset.step);
      pill.classList.toggle("active", s === step);
      pill.classList.toggle("done", s < step);
    });
    prevBtn.classList.toggle("hidden", step === 1);
    nextBtn.classList.toggle("hidden", step === 9);
    submitBtn.classList.toggle("hidden", step !== 9);

    if (step === 5) await loadSlotsForDate();
    if (step === 8) await renderSummary();
  }

  nextBtn.addEventListener("click", async () => {
    nextBtn.disabled = true;
    try {
      const ok = await validateStep(currentStep);
      if (!ok) return;
      let target = currentStep + 1;
      if (currentStep === 6 && getServiceMode() !== "home_pickup") {
        target = 8; // Skip Home Pickup form when visiting shop
      }
      await goToStep(target);
    } catch (err) {
      showError(err.message);
    } finally {
      nextBtn.disabled = false;
    }
  });

  prevBtn.addEventListener("click", async () => {
    clearError();
    let target = currentStep - 1;
    if (currentStep === 8 && getServiceMode() !== "home_pickup") {
      target = 6;
    }
    await goToStep(Math.max(1, target));
  });

  submitBtn.addEventListener("click", async () => {
    clearError();
    submitBtn.disabled = true;
    submitBtn.textContent = "Confirming Booking...";
    try {
      const mode = getServiceMode();
      const payload = {
        service_ids: getSelectedServiceIds(),
        vehicle_category_id: getSelectedVehicleId(),
        vehicle_make_model: document.getElementById("vehicleMakeModel").value.trim(),
        full_name: document.getElementById("custFullName").value.trim(),
        phone: document.getElementById("custPhone").value.trim(),
        email: document.getElementById("custEmail").value.trim() || null,
        appointment_date: dateInput.value,
        appointment_time: selectedSlotTime,
        service_mode: mode,
        payment_method: document.getElementById("paymentMethodSelect").value,
        customer_notes: document.getElementById("custNotes").value.trim(),
        idempotency_key: idempotencyKey,
        pickup_details:
          mode === "home_pickup"
            ? {
                address_line: document.getElementById("pickupAddress").value.trim(),
                area_locality: pickupArea.value.trim(),
                landmark: document.getElementById("pickupLandmark").value.trim(),
                pin_code: pickupPin.value.trim(),
                preferred_pickup_time: document.getElementById("pickupPrefTime").value.trim(),
                pickup_instructions: document.getElementById("pickupInstructions").value.trim(),
                contact_phone: pickupPhone.value.trim(),
                drop_off_same_as_pickup: true,
              }
            : null,
      };

      const created = await window.BCS.apiFetch("/api/bookings", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      window.location.href = `/booking/confirmation/${encodeURIComponent(created.booking_reference)}`;
    } catch (err) {
      showError(err.message);
      submitBtn.disabled = false;
      submitBtn.textContent = "Confirm & Submit Booking";
    }
  });

  goToStep(1);
});
