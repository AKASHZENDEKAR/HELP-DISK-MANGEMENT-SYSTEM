/**
 * HELPDESK AI — Shared Public & Auth JavaScript
 * Strictly CSP-safe: zero inline handlers or eval.
 */

(function () {
  "use strict";

  // Helper to obtain CSRF token from meta tag
  window.getCsrfToken = function () {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
  };

  // Global toast helper
  window.showToast = function (message, type) {
    const container = document.getElementById("hd-toast-container");
    if (!container) return;

    const bgMap = {
      success: "text-bg-success",
      danger: "text-bg-danger",
      error: "text-bg-danger",
      warning: "text-bg-warning",
      info: "text-bg-primary",
    };
    const cls = bgMap[type] || "text-bg-dark";

    const toastEl = document.createElement("div");
    toastEl.className = `toast align-items-center ${cls} border-0 mb-2`;
    toastEl.setAttribute("role", "alert");
    toastEl.setAttribute("aria-live", "assertive");
    toastEl.setAttribute("aria-atomic", "true");

    const flex = document.createElement("div");
    flex.className = "d-flex";

    const body = document.createElement("div");
    body.className = "toast-body";
    body.textContent = message;

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn-close btn-close-white me-2 m-auto";
    btn.setAttribute("data-bs-dismiss", "toast");
    btn.setAttribute("aria-label", "Close");

    flex.appendChild(body);
    flex.appendChild(btn);
    toastEl.appendChild(flex);
    container.appendChild(toastEl);

    if (window.bootstrap && window.bootstrap.Toast) {
      const instance = new window.bootstrap.Toast(toastEl, { delay: 4500 });
      instance.show();
    }
  };

  document.addEventListener("DOMContentLoaded", function () {
    // Initialize any server-rendered Bootstrap toasts
    document.querySelectorAll(".toast[data-autohide='true']").forEach(function (el) {
      if (window.bootstrap && window.bootstrap.Toast) {
        new window.bootstrap.Toast(el, { delay: 4500 }).show();
      }
    });

    // Show / Hide password toggles on login & registration forms
    document.querySelectorAll("[data-toggle-password]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const targetSelector = btn.getAttribute("data-toggle-password");
        const input = document.querySelector(targetSelector);
        if (!input) return;

        const isHidden = input.getAttribute("type") === "password";
        input.setAttribute("type", isHidden ? "text" : "password");
        const icon = btn.querySelector("i");
        if (icon) {
          icon.className = isHidden ? "bi bi-eye-slash" : "bi bi-eye";
        }
      });
    });
    // Prevent accidental double-click duplicate POST submissions
    document.querySelectorAll('form[method="post"]').forEach(function (form) {
      form.addEventListener("submit", function (e) {
        if (form.dataset.submitting === "true") {
          e.preventDefault();
          return;
        }
        form.dataset.submitting = "true";
        setTimeout(function () {
          form.querySelectorAll('button[type="submit"]').forEach(function (btn) {
            btn.disabled = true;
          });
        }, 0);
      });
    });
  });

  // Restore buttons if user returns to a cached page via browser Back button
  window.addEventListener("pageshow", function () {
    document.querySelectorAll('form[method="post"]').forEach(function (form) {
      form.dataset.submitting = "";
      form.querySelectorAll('button[type="submit"]').forEach(function (btn) {
        btn.disabled = false;
      });
    });
  });
})();
