/**
 * HELPDESK AI Assistant — Floating Widget & Dedicated Chat Page Logic
 */

(function () {
  "use strict";

  function appendMessage(container, sender, text) {
    if (!container) return;
    const bubble = document.createElement("div");
    bubble.className = sender === "user" ? "hd-bubble hd-bubble-user" : "hd-bubble hd-bubble-bot";
    bubble.textContent = text;
    container.appendChild(bubble);
    container.scrollTop = container.scrollHeight;
  }

  function setupChatInstance(cfg) {
    const messagesBox = document.getElementById(cfg.messagesId);
    const form = document.getElementById(cfg.formId);
    const input = document.getElementById(cfg.inputId);
    const sendBtn = document.getElementById(cfg.sendBtnId);
    const clearBtn = document.getElementById(cfg.clearBtnId);
    const loadingEl = document.getElementById(cfg.loadingId);

    if (!messagesBox || !form || !input) return;

    const askUrl = form.getAttribute("data-ask-url");
    const historyUrl = form.getAttribute("data-history-url");
    const clearUrl = form.getAttribute("data-clear-url");

    async function loadHistory() {
      if (!historyUrl || cfg.skipInitialLoad) return;
      try {
        const resp = await fetch(historyUrl);
        if (!resp.ok) return;
        const data = await resp.json();
        messagesBox.innerHTML = "";
        appendMessage(
          messagesBox,
          "assistant",
          "Hi! I'm your AI support assistant. Tell me what problem you're experiencing, and I'll help you find a solution."
        );
        (data.messages || []).forEach(function (m) {
          appendMessage(messagesBox, m.sender, m.content);
        });
      } catch (e) {
        // Ignore silent initial load failure
      }
    }

    let isSending = false;

    async function sendMessage(text) {
      const trimmed = (text || "").trim();
      if (!trimmed || isSending) return;

      isSending = true;
      appendMessage(messagesBox, "user", trimmed);
      input.value = "";
      if (sendBtn) sendBtn.disabled = true;
      if (loadingEl) loadingEl.classList.remove("d-none");

      try {
        const resp = await fetch(askUrl, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": window.getCsrfToken(),
          },
          body: JSON.stringify({ message: trimmed }),
        });
        const data = await resp.json();
        if (!resp.ok) {
          appendMessage(messagesBox, "assistant", data.error || "Unable to process your request right now.");
          return;
        }
        appendMessage(messagesBox, "assistant", data.reply);
      } catch (err) {
        appendMessage(messagesBox, "assistant", "Connection error. Please try again or create a support ticket.");
      } finally {
        isSending = false;
        if (sendBtn) sendBtn.disabled = false;
        if (loadingEl) loadingEl.classList.add("d-none");
      }
    }

    form.addEventListener("submit", function (e) {
      e.preventDefault();
      sendMessage(input.value);
    });

    document.querySelectorAll(`[data-chat-prompt-target="${cfg.inputId}"]`).forEach(function (chip) {
      chip.addEventListener("click", function () {
        sendMessage(chip.getAttribute("data-prompt-text") || chip.textContent);
      });
    });

    if (clearBtn && clearUrl) {
      clearBtn.addEventListener("click", async function () {
        try {
          const resp = await fetch(clearUrl, {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "X-CSRFToken": window.getCsrfToken(),
            },
            body: JSON.stringify({}),
          });
          if (resp.ok) {
            messagesBox.innerHTML = "";
            appendMessage(
              messagesBox,
              "assistant",
              "Hi! I'm your AI support assistant. Tell me what problem you're experiencing, and I'll help you find a solution."
            );
            window.showToast("Conversation cleared.", "info");
          }
        } catch (e) {
          window.showToast("Unable to clear conversation.", "danger");
        }
      });
    }

    if (cfg.autoLoad) {
      loadHistory();
    }
    return { loadHistory };
  }

  document.addEventListener("DOMContentLoaded", function () {
    // Floating Drawer Widget
    const fab = document.getElementById("chatFabBtn");
    const drawer = document.getElementById("chatDrawer");
    const closeDrawerBtn = document.getElementById("chatCloseBtn");
    let widgetLoaded = false;

    const widgetCtrl = setupChatInstance({
      messagesId: "widgetChatMessages",
      formId: "widgetChatForm",
      inputId: "widgetChatInput",
      sendBtnId: "widgetChatSendBtn",
      clearBtnId: "widgetChatClearBtn",
      loadingId: "widgetChatLoading",
      autoLoad: false,
    });

    if (fab && drawer) {
      fab.addEventListener("click", function () {
        drawer.classList.toggle("open");
        if (drawer.classList.contains("open") && !widgetLoaded && widgetCtrl) {
          widgetLoaded = true;
          widgetCtrl.loadHistory();
        }
      });
    }
    if (closeDrawerBtn && drawer) {
      closeDrawerBtn.addEventListener("click", function () {
        drawer.classList.remove("open");
      });
    }

    // Dedicated full-page Chatbot
    setupChatInstance({
      messagesId: "pageChatMessages",
      formId: "pageChatForm",
      inputId: "pageChatInput",
      sendBtnId: "pageChatSendBtn",
      clearBtnId: "pageChatClearBtn",
      loadingId: "pageChatLoading",
      skipInitialLoad: true,
    });
  });
})();
