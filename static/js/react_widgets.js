/**
 * HELPDESK AI — Basic React 18 Interactive Widgets
 *
 * Uses React 18 (React.createElement, useState, useEffect, useRef) without JSX compilation
 * so Content Security Policy (CSP) stays strict (zero 'unsafe-eval' or inline scripts)
 * and Render deployment needs no Node.js build step.
 *
 * Mounted widgets:
 * 1. SmartRecommendationsWidget (#react-smart-recommend-root) on User Dashboard
 * 2. FloatingChatbotWidget      (#react-chatbot-widget-root) on all dashboard pages
 * 3. FullPageChatbotWidget      (#react-chatbot-page-root)   on /chatbot/
 */

(function () {
  "use strict";

  function readJsonScript(id, fallback) {
    const el = document.getElementById(id);
    if (!el) return fallback;
    try {
      return JSON.parse(el.textContent);
    } catch (err) {
      return fallback;
    }
  }

  const WELCOME_MESSAGE = {
    id: "welcome",
    sender: "assistant",
    content:
      "Hi! I'm your AI support assistant. Tell me what problem you're experiencing, and I'll help you find a solution.",
  };

  // =========================================================================
  // 1. AI Smart Recommendations React Component
  // =========================================================================
  function SmartRecommendationsWidget(props) {
    const e = React.createElement;
    const [problemText, setProblemText] = React.useState("");
    const [loading, setLoading] = React.useState(false);
    const [result, setResult] = React.useState(null);
    const [solved, setSolved] = React.useState(false);

    async function handleAnalyze(evt) {
      evt.preventDefault();
      const text = problemText.trim();
      if (text.length < 3) {
        window.showToast("Please describe your technical issue first.", "warning");
        return;
      }

      setLoading(true);
      setSolved(false);
      try {
        const resp = await fetch(props.apiUrl, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": window.getCsrfToken(),
          },
          body: JSON.stringify({ problem_text: text }),
        });
        const data = await resp.json();
        if (!resp.ok) {
          window.showToast(data.error || "Unable to analyze problem.", "danger");
          return;
        }
        setResult({ ...data, originalText: text });
      } catch (err) {
        window.showToast("Network error while fetching AI recommendations.", "danger");
      } finally {
        setLoading(false);
      }
    }

    function handleSolved() {
      setResult(null);
      setSolved(true);
      setProblemText("");
      window.showToast("Glad the AI recommendations solved your issue!", "success");
    }

    function buildTicketHref() {
      if (!result) return props.createUrl;
      const params = new URLSearchParams({
        description: result.originalText || problemText,
        category: result.category || "",
        priority: result.priority || "MEDIUM",
      });
      return `${props.createUrl}?${params.toString()}`;
    }

    return e(
      "div",
      null,
      e(
        "form",
        { onSubmit: handleAnalyze },
        e(
          "div",
          { className: "mb-3" },
          e("textarea", {
            id: "smartProblemInput",
            className: "form-control",
            rows: 3,
            placeholder: "Describe the technical issue you are facing...",
            value: problemText,
            onChange: function (ev) {
              setProblemText(ev.target.value);
            },
            required: true,
          })
        ),
        e(
          "button",
          {
            id: "smartRecommendBtn",
            type: "submit",
            className: "btn btn-primary",
            disabled: loading,
          },
          loading
            ? [
                e("span", {
                  key: "spin",
                  className: "spinner-border spinner-border-sm me-2",
                }),
                "Analyzing...",
              ]
            : [
                e("i", { key: "ico", className: "bi bi-magic me-1" }),
                "Get AI Troubleshooting Steps",
              ]
        )
      ),
      solved &&
        e(
          "div",
          { className: "alert alert-success mt-3 mb-0 small" },
          e("i", { className: "bi bi-check-circle-fill me-1" }),
          "Awesome! We're glad the AI recommendations solved your problem."
        ),
      result &&
        e(
          "div",
          { className: "mt-4 p-3 rounded bg-light border" },
          e(
            "div",
            { className: "d-flex justify-content-between align-items-center mb-2" },
            e(
              "div",
              null,
              e("span", { className: "small text-muted" }, "Detected Category:"),
              e("strong", { className: "text-primary ms-1" }, result.category || "Other")
            ),
            e(
              "span",
              { className: "badge badge-soft-slate" },
              result.engine_used === "openai" ? "OpenAI + Rules" : "Smart Rule Engine"
            )
          ),
          e(
            "div",
            { className: "mb-2" },
            e("div", { className: "small fw-semibold text-dark" }, "Problem Summary"),
            e("p", { className: "small text-muted mb-2" }, result.summary || "")
          ),
          e(
            "div",
            { className: "mb-3" },
            e(
              "div",
              { className: "small fw-semibold text-dark mb-1" },
              "Suggested Troubleshooting Steps"
            ),
            e(
              "ol",
              { className: "small mb-0 ps-3" },
              (result.steps || []).map(function (step, idx) {
                return e("li", { key: idx, className: "mb-1" }, step);
              })
            )
          ),
          e(
            "div",
            { className: "d-flex flex-wrap gap-2" },
            e(
              "button",
              {
                type: "button",
                className: "btn btn-success btn-sm px-3",
                onClick: handleSolved,
              },
              e("i", { className: "bi bi-check2-circle me-1" }),
              "This Solved My Problem"
            ),
            e(
              "a",
              {
                href: buildTicketHref(),
                className: "btn btn-primary btn-sm px-3",
              },
              e("i", { className: "bi bi-ticket-detailed me-1" }),
              "Create Support Ticket"
            )
          )
        )
    );
  }

  // =========================================================================
  // 2. Shared React Hook for HelpDesk AI Chatbot APIs
  // =========================================================================
  function useChatbotSession(urls, initialMessages) {
    const [messages, setMessages] = React.useState(
      [WELCOME_MESSAGE].concat(initialMessages || [])
    );
    const [inputText, setInputText] = React.useState("");
    const [isSending, setIsSending] = React.useState(false);

    async function loadHistory() {
      if (!urls.historyUrl) return;
      try {
        const resp = await fetch(urls.historyUrl);
        if (!resp.ok) return;
        const data = await resp.json();
        setMessages([WELCOME_MESSAGE].concat(data.messages || []));
      } catch (err) {
        // Ignore silent history fetch failure
      }
    }

    async function sendMessage(rawText) {
      const trimmed = (rawText || "").trim();
      if (!trimmed || isSending) return;

      const userMsg = { id: "u-" + Date.now(), sender: "user", content: trimmed };
      setMessages(function (prev) {
        return prev.concat([userMsg]);
      });
      setInputText("");
      setIsSending(true);

      try {
        const resp = await fetch(urls.askUrl, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": window.getCsrfToken(),
          },
          body: JSON.stringify({ message: trimmed }),
        });
        const data = await resp.json();
        const replyText = resp.ok
          ? data.reply
          : data.error || "Unable to process your request right now.";
        setMessages(function (prev) {
          return prev.concat([
            { id: data.id || "b-" + Date.now(), sender: "assistant", content: replyText },
          ]);
        });
      } catch (err) {
        setMessages(function (prev) {
          return prev.concat([
            {
              id: "err-" + Date.now(),
              sender: "assistant",
              content: "Connection error. Please try again or create a support ticket.",
            },
          ]);
        });
      } finally {
        setIsSending(false);
      }
    }

    async function clearHistory() {
      if (!urls.clearUrl) return;
      try {
        const resp = await fetch(urls.clearUrl, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": window.getCsrfToken(),
          },
          body: JSON.stringify({}),
        });
        if (resp.ok) {
          setMessages([WELCOME_MESSAGE]);
          window.showToast("Conversation cleared.", "info");
        }
      } catch (err) {
        window.showToast("Unable to clear conversation.", "danger");
      }
    }

    return {
      messages: messages,
      inputText: inputText,
      setInputText: setInputText,
      isSending: isSending,
      loadHistory: loadHistory,
      sendMessage: sendMessage,
      clearHistory: clearHistory,
    };
  }

  // =========================================================================
  // 3. Floating Chatbot Drawer React Component
  // =========================================================================
  function FloatingChatbotWidget(props) {
    const e = React.createElement;
    const [isOpen, setIsOpen] = React.useState(false);
    const [loadedOnce, setLoadedOnce] = React.useState(false);
    const listRef = React.useRef(null);

    const chat = useChatbotSession(props, []);

    React.useEffect(
      function () {
        if (isOpen && !loadedOnce) {
          setLoadedOnce(true);
          chat.loadHistory();
        }
      },
      [isOpen, loadedOnce]
    );

    React.useEffect(
      function () {
        if (listRef.current) {
          listRef.current.scrollTop = listRef.current.scrollHeight;
        }
      },
      [chat.messages, isOpen]
    );

    const quickPrompts = [
      { label: "My internet is not working.", text: "My internet is not working." },
      { label: "I forgot my password.", text: "I forgot my password." },
      { label: "Track my ticket?", text: "How do I track my ticket?" },
    ];

    return e(
      React.Fragment,
      null,
      e(
        "button",
        {
          id: "chatFabBtn",
          type: "button",
          className: "btn btn-primary hd-chat-fab",
          "aria-label": "Open HelpDesk AI Assistant",
          onClick: function () {
            setIsOpen(function (v) {
              return !v;
            });
          },
        },
        e("i", { className: "bi bi-robot fs-5" }),
        e("span", { className: "d-none d-sm-inline" }, "HelpDesk AI Assistant")
      ),
      e(
        "div",
        {
          id: "chatDrawer",
          className: "hd-chat-drawer" + (isOpen ? " open" : ""),
          "aria-live": "polite",
        },
        e(
          "div",
          { className: "hd-chat-header" },
          e(
            "div",
            { className: "d-flex align-items-center gap-2" },
            e("i", { className: "bi bi-stars fs-5" }),
            e(
              "div",
              null,
              e("div", { className: "fw-bold lh-sm" }, "HelpDesk AI Assistant"),
              e(
                "small",
                { className: "opacity-75", style: { fontSize: "0.72rem" } },
                "Instant Technical Support"
              )
            )
          ),
          e(
            "div",
            { className: "d-flex align-items-center gap-1" },
            e(
              "button",
              {
                type: "button",
                className: "btn btn-sm btn-outline-light border-0",
                title: "Clear conversation",
                onClick: chat.clearHistory,
              },
              e("i", { className: "bi bi-trash" })
            ),
            e(
              "button",
              {
                type: "button",
                className: "btn btn-sm btn-outline-light border-0",
                title: "Close",
                onClick: function () {
                  setIsOpen(false);
                },
              },
              e("i", { className: "bi bi-x-lg" })
            )
          )
        ),
        e(
          "div",
          { ref: listRef, className: "hd-chat-messages" },
          chat.messages.map(function (msg, idx) {
            return e(
              "div",
              {
                key: msg.id || idx,
                className:
                  msg.sender === "user"
                    ? "hd-bubble hd-bubble-user"
                    : "hd-bubble hd-bubble-bot",
              },
              msg.content
            );
          })
        ),
        e(
          "div",
          { className: "p-2 border-top bg-white" },
          e(
            "div",
            { className: "d-flex flex-wrap gap-1 mb-2" },
            quickPrompts.map(function (qp) {
              return e(
                "button",
                {
                  key: qp.text,
                  type: "button",
                  className: "btn btn-light btn-sm border py-0 px-2",
                  style: { fontSize: "0.72rem" },
                  disabled: chat.isSending,
                  onClick: function () {
                    chat.sendMessage(qp.text);
                  },
                },
                qp.label
              );
            })
          ),
          chat.isSending &&
            e(
              "div",
              { className: "small text-muted mb-1" },
              e("span", { className: "spinner-border spinner-border-sm me-1" }),
              "Thinking..."
            ),
          e(
            "form",
            {
              className: "d-flex gap-2",
              onSubmit: function (ev) {
                ev.preventDefault();
                chat.sendMessage(chat.inputText);
              },
            },
            e("input", {
              type: "text",
              className: "form-control form-control-sm",
              placeholder: "Describe your technical issue...",
              maxLength: 1500,
              value: chat.inputText,
              onChange: function (ev) {
                chat.setInputText(ev.target.value);
              },
              required: true,
            }),
            e(
              "button",
              {
                type: "submit",
                className: "btn btn-primary btn-sm px-3",
                "aria-label": "Send message",
                disabled: chat.isSending,
              },
              e("i", { className: "bi bi-send-fill" })
            )
          )
        )
      )
    );
  }

  // =========================================================================
  // 4. Full-Page Chatbot React Component (/chatbot/)
  // =========================================================================
  function FullPageChatbotWidget(props) {
    const e = React.createElement;
    const listRef = React.useRef(null);
    const chat = useChatbotSession(props, props.initialMessages);

    React.useEffect(
      function () {
        if (listRef.current) {
          listRef.current.scrollTop = listRef.current.scrollHeight;
        }
      },
      [chat.messages]
    );

    return e(
      "div",
      { className: "row g-4" },
      e(
        "div",
        { className: "col-lg-8" },
        e(
          "div",
          {
            className: "hd-card overflow-hidden d-flex flex-column",
            style: { height: "620px" },
          },
          e(
            "div",
            { className: "hd-chat-header" },
            e(
              "div",
              { className: "d-flex align-items-center gap-2" },
              e("i", { className: "bi bi-robot fs-4" }),
              e(
                "div",
                null,
                e("div", { className: "fw-bold" }, "HelpDesk AI Assistant"),
                e("small", { className: "opacity-75" }, "User-scoped private session")
              )
            ),
            e(
              "button",
              {
                type: "button",
                className: "btn btn-sm btn-outline-light",
                onClick: chat.clearHistory,
              },
              e("i", { className: "bi bi-trash me-1" }),
              "Clear Conversation"
            )
          ),
          e(
            "div",
            { ref: listRef, className: "hd-chat-messages" },
            chat.messages.map(function (msg, idx) {
              return e(
                "div",
                {
                  key: msg.id || idx,
                  className:
                    msg.sender === "user"
                      ? "hd-bubble hd-bubble-user"
                      : "hd-bubble hd-bubble-bot",
                },
                msg.content
              );
            })
          ),
          e(
            "div",
            { className: "p-3 border-top bg-white" },
            chat.isSending &&
              e(
                "div",
                { className: "small text-muted mb-2" },
                e("span", { className: "spinner-border spinner-border-sm me-1" }),
                "AI is analyzing your issue..."
              ),
            e(
              "form",
              {
                className: "d-flex gap-2",
                onSubmit: function (ev) {
                  ev.preventDefault();
                  chat.sendMessage(chat.inputText);
                },
              },
              e("input", {
                type: "text",
                className: "form-control",
                placeholder:
                  "Ask a technical question (e.g., My internet is not working)...",
                maxLength: 1500,
                value: chat.inputText,
                onChange: function (ev) {
                  chat.setInputText(ev.target.value);
                },
                required: true,
              }),
              e(
                "button",
                {
                  type: "submit",
                  className: "btn btn-primary px-4",
                  disabled: chat.isSending,
                },
                e("i", { className: "bi bi-send-fill me-1" }),
                "Send"
              )
            )
          )
        )
      ),
      e(
        "div",
        { className: "col-lg-4" },
        e(
          "div",
          { className: "hd-card p-4 mb-3" },
          e("h2", { className: "h6 fw-bold mb-3" }, "Suggested Questions"),
          e(
            "div",
            { className: "d-grid gap-2" },
            (props.suggestedQuestions || []).map(function (q) {
              return e(
                "button",
                {
                  key: q,
                  type: "button",
                  className: "btn btn-outline-primary btn-sm text-start",
                  disabled: chat.isSending,
                  onClick: function () {
                    chat.sendMessage(q);
                  },
                },
                e("i", { className: "bi bi-chat-dots me-2" }),
                q
              );
            })
          )
        ),
        props.isUserRole &&
          e(
            "div",
            { className: "hd-card p-4 bg-light" },
            e("h2", { className: "h6 fw-bold mb-2" }, "Still Need Human Support?"),
            e(
              "p",
              { className: "small text-muted" },
              "If the troubleshooting steps don't fix your problem, submit a ticket to connect with a Support Agent."
            ),
            e(
              "a",
              {
                href: props.createTicketUrl,
                className: "btn btn-primary btn-sm w-100",
              },
              "Create New Support Ticket"
            )
          )
      )
    );
  }

  // =========================================================================
  // 5. Mount React Roots Cleanly on DOMContentLoaded
  // =========================================================================
  document.addEventListener("DOMContentLoaded", function () {
    if (!window.React || !window.ReactDOM || !window.ReactDOM.createRoot) {
      return;
    }

    const smartRootEl = document.getElementById("react-smart-recommend-root");
    if (smartRootEl) {
      window.ReactDOM.createRoot(smartRootEl).render(
        window.React.createElement(SmartRecommendationsWidget, {
          apiUrl: smartRootEl.getAttribute("data-api-url"),
          createUrl: smartRootEl.getAttribute("data-create-url"),
        })
      );
    }

    const widgetRootEl = document.getElementById("react-chatbot-widget-root");
    if (widgetRootEl) {
      window.ReactDOM.createRoot(widgetRootEl).render(
        window.React.createElement(FloatingChatbotWidget, {
          askUrl: widgetRootEl.getAttribute("data-ask-url"),
          historyUrl: widgetRootEl.getAttribute("data-history-url"),
          clearUrl: widgetRootEl.getAttribute("data-clear-url"),
        })
      );
    }

    const pageRootEl = document.getElementById("react-chatbot-page-root");
    if (pageRootEl) {
      window.ReactDOM.createRoot(pageRootEl).render(
        window.React.createElement(FullPageChatbotWidget, {
          askUrl: pageRootEl.getAttribute("data-ask-url"),
          historyUrl: pageRootEl.getAttribute("data-history-url"),
          clearUrl: pageRootEl.getAttribute("data-clear-url"),
          createTicketUrl: pageRootEl.getAttribute("data-create-ticket-url"),
          isUserRole: pageRootEl.getAttribute("data-is-user") === "true",
          initialMessages: readJsonScript("react-chatbot-initial-messages", []),
          suggestedQuestions: readJsonScript("react-chatbot-suggestions", []),
        })
      );
    }
  });
})();
