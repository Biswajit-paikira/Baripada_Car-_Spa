/* Shared UI utilities for Baripada Car Spa */

document.addEventListener("DOMContentLoaded", () => {
  const toggleBtn = document.getElementById("mobileNavToggle");
  const drawer = document.getElementById("mobileNavDrawer");
  if (toggleBtn && drawer) {
    toggleBtn.addEventListener("click", () => {
      const open = drawer.classList.toggle("open");
      toggleBtn.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }
});

window.BCS = {
  formatINR(amount) {
    return "₹" + Number(amount || 0).toLocaleString("en-IN");
  },
  escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str == null ? "" : String(str);
    return div.innerHTML;
  },
  async apiFetch(url, options = {}) {
    const { headers: customHeaders, ...restOptions } = options;
    const isFormData =
      typeof FormData !== "undefined" && restOptions.body instanceof FormData;
    const mergedHeaders = {
      ...(isFormData ? {} : { "Content-Type": "application/json" }),
      ...(customHeaders || {}),
    };
    const res = await fetch(url, {
      credentials: "same-origin",
      ...restOptions,
      headers: mergedHeaders,
    });
    const text = await res.text();
    let data = {};
    try {
      data = text ? JSON.parse(text) : {};
    } catch {
      data = { detail: text || "Unexpected server response." };
    }
    if (!res.ok) {
      const msg = Array.isArray(data.detail)
        ? data.detail.map((d) => d.msg || d).join(", ")
        : data.detail || "Request failed.";
      throw new Error(msg);
    }
    return data;
  },
};
