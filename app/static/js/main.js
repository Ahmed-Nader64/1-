/**
 * Global progressive-enhancement behaviors for FORGE.
 */
document.addEventListener("DOMContentLoaded", () => {
  // 1. Auto-populate browser IANA timezone on registration if still at default UTC
  const tzInput = document.querySelector("[data-auto-timezone]");
  if (tzInput && (!tzInput.value || tzInput.value === "UTC")) {
    try {
      const detected = Intl.DateTimeFormat().resolvedOptions().timeZone;
      if (detected) {
        tzInput.value = detected;
      }
    } catch (_) {
      // Fall back quietly to UTC
    }
  }

  // 2. Progressive loading states on standard POST form submissions (prevents double-submit)
  const pendingButtons = [];
  document.addEventListener("submit", (event) => {
    const form = event.target;
    if (!(form instanceof HTMLFormElement)) return;
    if ((form.method || "get").toLowerCase() !== "post") return;
    if (form.dataset.noLoading === "true") return;
    if (typeof form.checkValidity === "function" && !form.checkValidity()) return;

    const submitter =
      event.submitter instanceof HTMLButtonElement || event.submitter instanceof HTMLInputElement
        ? event.submitter
        : form.querySelector('button[type="submit"], button:not([type])');

    if (!submitter || submitter.disabled) return;
    if (!submitter.dataset.originalHtml && submitter instanceof HTMLButtonElement) {
      submitter.dataset.originalHtml = submitter.innerHTML;
    }

    submitter.setAttribute("aria-busy", "true");
    submitter.disabled = true;
    if (submitter instanceof HTMLButtonElement) {
      const spinner = document.createElement("span");
      spinner.className = "spinner-border spinner-border-sm me-1";
      spinner.setAttribute("role", "status");
      spinner.setAttribute("aria-hidden", "true");
      submitter.prepend(spinner);
    }
    pendingButtons.push(submitter);
  });

  // Restore button states if the user navigates back via browser bfcache
  window.addEventListener("pageshow", (event) => {
    if (!event.persisted) return;
    while (pendingButtons.length > 0) {
      const btn = pendingButtons.pop();
      btn.disabled = false;
      btn.removeAttribute("aria-busy");
      if (btn instanceof HTMLButtonElement && btn.dataset.originalHtml) {
        btn.innerHTML = btn.dataset.originalHtml;
      }
    }
  });
});
