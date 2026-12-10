/**
 * HELPDESK AI — Dashboard Interactions, Chart.js Analytics & Smart Recommendations
 */

(function () {
  "use strict";

  function readJsonScript(id) {
    const el = document.getElementById(id);
    if (!el) return null;
    try {
      return JSON.parse(el.textContent);
    } catch (e) {
      return null;
    }
  }

  function initSidebarToggle() {
    const toggleBtn = document.getElementById("sidebarToggleBtn");
    const sidebar = document.getElementById("hdSidebar");
    const backdrop = document.getElementById("hdSidebarBackdrop");
    if (!toggleBtn || !sidebar) return;

    function closeSidebar() {
      sidebar.classList.remove("show");
      if (backdrop) backdrop.classList.remove("show");
    }

    toggleBtn.addEventListener("click", function () {
      sidebar.classList.toggle("show");
      if (backdrop) backdrop.classList.toggle("show");
    });

    if (backdrop) {
      backdrop.addEventListener("click", closeSidebar);
    }
  }

  function initCharts() {
    if (!window.Chart) return;
    const data = readJsonScript("dashboard-chart-data");
    if (!data) return;

    const palette = ["#2563EB", "#16A34A", "#F59E0B", "#DC2626", "#7C3AED", "#0EA5E9", "#64748B", "#EC4899", "#14B8A6"];

    const statusCanvas = document.getElementById("statusChart");
    if (statusCanvas && data.status) {
      new window.Chart(statusCanvas, {
        type: "doughnut",
        data: {
          labels: data.status.labels,
          datasets: [{ data: data.status.values, backgroundColor: palette, borderWidth: 0 }],
        },
        options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: "bottom" } } },
      });
    }

    const priorityCanvas = document.getElementById("priorityChart");
    if (priorityCanvas && data.priority) {
      new window.Chart(priorityCanvas, {
        type: "bar",
        data: {
          labels: data.priority.labels,
          datasets: [{
            label: "Tickets",
            data: data.priority.values,
            backgroundColor: ["#64748B", "#2563EB", "#F59E0B", "#DC2626"],
            borderRadius: 6,
          }],
        },
        options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } },
      });
    }

    const monthlyCanvas = document.getElementById("monthlyChart");
    if (monthlyCanvas && data.monthly) {
      new window.Chart(monthlyCanvas, {
        type: "line",
        data: {
          labels: data.monthly.labels,
          datasets: [{
            label: "Monthly Tickets",
            data: data.monthly.values,
            borderColor: "#2563EB",
            backgroundColor: "rgba(37, 99, 235, 0.12)",
            fill: true,
            tension: 0.32,
          }],
        },
        options: { responsive: true, maintainAspectRatio: false, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } },
      });
    }

    const categoryCanvas = document.getElementById("categoryChart");
    if (categoryCanvas && data.category) {
      new window.Chart(categoryCanvas, {
        type: "bar",
        data: {
          labels: data.category.labels,
          datasets: [{ label: "Tickets", data: data.category.values, backgroundColor: "#2563EB", borderRadius: 6 }],
        },
        options: { indexAxis: "y", responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { x: { beginAtZero: true, ticks: { precision: 0 } } } },
      });
    }

    const agentCanvas = document.getElementById("agentChart");
    if (agentCanvas && data.agent) {
      new window.Chart(agentCanvas, {
        type: "bar",
        data: {
          labels: data.agent.labels,
          datasets: [
            { label: "Assigned", data: data.agent.assigned, backgroundColor: "#2563EB", borderRadius: 6 },
            { label: "Resolved", data: data.agent.resolved, backgroundColor: "#16A34A", borderRadius: 6 },
          ],
        },
        options: { responsive: true, maintainAspectRatio: false, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } },
      });
    }

    const sentimentCanvas = document.getElementById("sentimentChart");
    if (sentimentCanvas && data.sentiment) {
      new window.Chart(sentimentCanvas, {
        type: "doughnut",
        data: {
          labels: data.sentiment.labels,
          datasets: [{ data: data.sentiment.values, backgroundColor: ["#16A34A", "#64748B", "#DC2626"], borderWidth: 0 }],
        },
        options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: "bottom" } } },
      });
    }

    const engineCanvas = document.getElementById("engineChart");
    if (engineCanvas && data.engine) {
      new window.Chart(engineCanvas, {
        type: "pie",
        data: {
          labels: data.engine.labels,
          datasets: [{ data: data.engine.values, backgroundColor: ["#2563EB", "#0F172A"], borderWidth: 0 }],
        },
        options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: "bottom" } } },
      });
    }
  }

  function initAgentAiTools() {
    const draftBtn = document.getElementById("aiSuggestReplyBtn");
    const commentBox = document.getElementById("id_body");
    const aiAssistedInput = document.getElementById("isAiAssistedInput");
    const approvalBanner = document.getElementById("aiApprovalBanner");

    if (draftBtn && commentBox) {
      draftBtn.addEventListener("click", async function () {
        const url = draftBtn.getAttribute("data-api-url");
        const orig = draftBtn.innerHTML;
        draftBtn.disabled = true;
        draftBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span>Drafting...';

        try {
          const resp = await fetch(url, {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "X-CSRFToken": window.getCsrfToken(),
            },
            body: JSON.stringify({}),
          });
          const data = await resp.json();
          if (!resp.ok) {
            window.showToast(data.error || "Failed to generate draft.", "danger");
            return;
          }
          commentBox.value = data.draft_reply || "";
          if (aiAssistedInput) aiAssistedInput.value = "true";
          if (approvalBanner) approvalBanner.classList.remove("d-none");
          window.showToast("AI draft loaded for your review. Edit if needed before submitting.", "info");
        } catch (err) {
          window.showToast("Unable to contact AI suggestion endpoint.", "danger");
        } finally {
          draftBtn.disabled = false;
          draftBtn.innerHTML = orig;
        }
      });
    }

    const sumBtn = document.getElementById("aiSummarizeBtn");
    const sumOutput = document.getElementById("aiSummaryOutput");
    if (sumBtn && sumOutput) {
      sumBtn.addEventListener("click", async function () {
        const url = sumBtn.getAttribute("data-api-url");
        const orig = sumBtn.innerHTML;
        sumBtn.disabled = true;
        sumBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span>Summarizing...';

        try {
          const resp = await fetch(url, {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "X-CSRFToken": window.getCsrfToken(),
            },
            body: JSON.stringify({}),
          });
          const data = await resp.json();
          if (!resp.ok) {
            window.showToast(data.error || "Unable to summarize ticket.", "danger");
            return;
          }
          sumOutput.textContent = data.summary || "";
          window.showToast("Ticket summary refreshed.", "success");
        } catch (err) {
          window.showToast("Error summarizing ticket.", "danger");
        } finally {
          sumBtn.disabled = false;
          sumBtn.innerHTML = orig;
        }
      });
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    initSidebarToggle();
    initCharts();
    initAgentAiTools();
  });
})();
