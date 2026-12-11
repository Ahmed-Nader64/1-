/**
 * FullCalendar behavioral timeline & day detail loader (CSP-compliant, zero inline scripts).
 */
document.addEventListener("DOMContentLoaded", () => {
  const calendarEl = document.getElementById("forge-calendar");
  const detailPanel = document.getElementById("calendar-day-detail");
  if (!calendarEl || typeof window.FullCalendar === "undefined") {
    return;
  }

  function renderTextLine(parent, tag, text, className = "") {
    const el = document.createElement(tag);
    el.textContent = text;
    if (className) el.className = className;
    parent.appendChild(el);
    return el;
  }

  async function loadDayDetail(dateStr) {
    if (!detailPanel) return;
    detailPanel.innerHTML = "";
    renderTextLine(detailPanel, "p", "Loading day summary...", "small text-muted mb-0");

    try {
      const res = await window.forgeFetch(`/api/v1/analytics/day/${dateStr}`);
      const d = res.data;
      detailPanel.innerHTML = "";

      renderTextLine(detailPanel, "h3", d.date_label, "h6 fw-bold mb-3");

      // Habits
      renderTextLine(detailPanel, "div", `Habits (${d.habits.length})`, "small fw-semibold mb-1");
      if (d.habits.length) {
        const ul = document.createElement("ul");
        ul.className = "list-unstyled small text-muted mb-3";
        d.habits.forEach((h) => {
          renderTextLine(ul, "li", `${h.title} — ${h.status}`);
        });
        detailPanel.appendChild(ul);
      } else {
        renderTextLine(detailPanel, "p", "No scheduled habits on this date.", "small text-muted mb-3");
      }

      // Focus Sessions
      renderTextLine(detailPanel, "div", `Focus Sessions (${d.focus_sessions.length})`, "small fw-semibold mb-1");
      if (d.focus_sessions.length) {
        const ul = document.createElement("ul");
        ul.className = "list-unstyled small text-muted mb-3";
        d.focus_sessions.forEach((f) => {
          const note = f.intention_note ? ` (${f.intention_note})` : "";
          renderTextLine(ul, "li", `${f.actual_minutes}m at ${f.local_time}${note}`);
        });
        detailPanel.appendChild(ul);
      } else {
        renderTextLine(detailPanel, "p", "No focus sessions logged.", "small text-muted mb-3");
      }

      // Tasks & Commitments
      renderTextLine(detailPanel, "div", `Tasks (${d.tasks.length}) & Commitments (${d.commitments.length})`, "small fw-semibold mb-1");
      if (d.tasks.length || d.commitments.length) {
        const ul = document.createElement("ul");
        ul.className = "list-unstyled small text-muted mb-3";
        d.tasks.forEach((t) => renderTextLine(ul, "li", `Task: ${t.title} (${t.status})`));
        d.commitments.forEach((c) => renderTextLine(ul, "li", `Commitment: ${c.title} (${c.status})`));
        detailPanel.appendChild(ul);
      } else {
        renderTextLine(detailPanel, "p", "No tasks or commitments due.", "small text-muted mb-3");
      }

      // Reflection
      renderTextLine(detailPanel, "div", "Daily Reflection", "small fw-semibold mb-1");
      if (d.reflection) {
        renderTextLine(detailPanel, "p", `Priority alignment: ${d.reflection.acted_on_priorities}`, "small text-muted mb-1");
        if (d.reflection.what_i_learned) {
          renderTextLine(detailPanel, "p", `Learned: ${d.reflection.what_i_learned}`, "small text-muted mb-0");
        }
      } else {
        renderTextLine(detailPanel, "p", "No reflection recorded for this day.", "small text-muted mb-0");
      }
    } catch (err) {
      detailPanel.innerHTML = "";
      renderTextLine(detailPanel, "p", err.message || "Could not load day details.", "small text-danger mb-0");
    }
  }

  const calendar = new FullCalendar.Calendar(calendarEl, {
    initialView: "dayGridMonth",
    height: "auto",
    headerToolbar: {
      left: "prev,next today",
      center: "title",
      right: "dayGridMonth,dayGridWeek",
    },
    events: "/api/v1/analytics/calendar",
    dateClick: (info) => loadDayDetail(info.dateStr),
    eventClick: (info) => {
      const targetDate = info.event.extendedProps?.date || info.event.startStr.slice(0, 10);
      if (targetDate) loadDayDetail(targetDate);
    },
  });

  calendar.render();

  const initialDate = calendarEl.dataset.initialDate;
  if (initialDate) {
    loadDayDetail(initialDate);
  }
});
