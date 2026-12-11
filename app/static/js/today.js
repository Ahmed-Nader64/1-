/**
 * Interactive Today Command Center behaviors (CSP-compliant, zero inline scripts).
 */
document.addEventListener("DOMContentLoaded", () => {
  const feedbackEl = document.getElementById("today-live-feedback");

  function showFeedback(message, level = "success") {
    if (!feedbackEl) return;
    const toneClass = level === "warning" ? "alert-warning" : "alert-secondary";
    feedbackEl.className = `alert ${toneClass} small py-2 px-3 my-3`;
    feedbackEl.textContent = message;
    feedbackEl.classList.remove("d-none");
  }

  function formatNum(value) {
    if (value === null || value === undefined || value === "") return "";
    const num = Number(value);
    if (Number.isNaN(num)) return String(value);
    return Number.isInteger(num) ? String(num) : num.toFixed(1).replace(/\.0$/, "");
  }

  function updateSummary(summary) {
    if (!summary) return;
    const map = {
      "summary-show-ups": `${summary.show_ups} / ${summary.scheduled_total}`,
      "summary-completed": summary.completed,
      "summary-minimum": summary.minimum_version,
      "summary-partial": summary.partially_completed,
      "summary-in-progress": summary.in_progress,
      "summary-not-yet-due": summary.not_yet_due,
      "summary-missed": summary.missed,
      "summary-tasks": `${summary.tasks_completed} / ${summary.tasks_total}`,
      "summary-pct": `${summary.show_up_pct}%`,
    };
    Object.entries(map).forEach(([id, val]) => {
      const el = document.getElementById(id);
      if (el) el.textContent = String(val);
    });
    const bar = document.getElementById("summary-progress-bar");
    if (bar) {
      const pct = Number(summary.show_up_pct || 0);
      bar.style.width = `${pct}%`;
      bar.setAttribute("aria-valuenow", String(pct));
    }
  }

  function applyCircleState(circleBtn, state, withTemper = false) {
    if (!circleBtn) return;
    circleBtn.classList.remove("is-done", "is-minimum", "is-partial", "is-skipped", "is-missed");
    circleBtn.innerHTML = "";
    if (state === "completed") {
      circleBtn.classList.add("is-done");
      circleBtn.innerHTML = '<i class="bi bi-check2" aria-hidden="true"></i>';
    } else if (state === "minimum_version") {
      circleBtn.classList.add("is-minimum");
      circleBtn.innerHTML = '<i class="bi bi-check2" aria-hidden="true"></i>';
    } else if (state === "partially_completed") {
      circleBtn.classList.add("is-partial");
      circleBtn.innerHTML = '<i class="bi bi-dash" aria-hidden="true"></i>';
    } else if (state === "skipped_intentionally") {
      circleBtn.classList.add("is-skipped");
    } else if (state === "missed") {
      circleBtn.classList.add("is-missed");
    }

    if (withTemper && (state === "completed" || state === "minimum_version")) {
      circleBtn.classList.add("is-tempering");
      window.setTimeout(() => {
        circleBtn.classList.remove("is-tempering");
      }, 450);
    }
  }

  function updateHabitStrip(habitId, strip) {
    if (!Array.isArray(strip) || !strip.length) return;
    const container = document.querySelector(`[data-habit-strip="${habitId}"]`);
    if (!container) return;
    container.innerHTML = "";
    strip.forEach((slot) => {
      const bar = document.createElement("span");
      bar.className = `forge-strip-bar ${slot.heat === -1 ? "heat-none" : `heat-${slot.heat}`}`;
      bar.title = slot.label || "";
      container.appendChild(bar);
    });
  }

  function updateHabitRow(habitId, habitState, habitStrip = null, withTemper = false) {
    if (!habitState) return;
    const row = document.querySelector(`[data-habit-row="${habitId}"]`);
    const circleBtn = row ? row.querySelector("[data-habit-toggle]") : null;
    applyCircleState(circleBtn, habitState.state, withTemper);

    const badge = document.querySelector(`[data-habit-badge="${habitId}"]`);
    if (badge) {
      badge.className = `badge forge-state-badge forge-state-${habitState.state}`;
      badge.textContent = habitState.state_label;
    }

    const meta = document.querySelector(`[data-habit-meta="${habitId}"]`);
    if (meta) {
      const parts = [];
      if (habitState.achieved_value !== null && habitState.achieved_value !== undefined) {
        parts.push(`Logged: ${formatNum(habitState.achieved_value)}`);
      }
      if (habitState.completed_at_local_label) {
        parts.push(`Updated at ${habitState.completed_at_local_label}`);
      }
      meta.textContent = parts.length ? `· ${parts.join(" · ")}` : "";
    }

    const stepper = document.querySelector(`[data-habit-stepper="${habitId}"]`);
    if (stepper) {
      const val =
        habitState.achieved_value !== null && habitState.achieved_value !== undefined
          ? Number(habitState.achieved_value)
          : 0;
      stepper.dataset.currentVal = String(val);
      const valLabel = stepper.querySelector(`[data-habit-val="${habitId}"]`);
      if (valLabel) {
        const targetVal = stepper.dataset.targetVal;
        const unit = stepper.dataset.unit;
        let text = formatNum(val);
        if (targetVal) text += `/${formatNum(targetVal)}`;
        if (unit) text += ` ${unit}`;
        valLabel.textContent = text;
      }
    }

    if (habitStrip) {
      updateHabitStrip(habitId, habitStrip);
    }
  }

  // Expandable Inline Panels
  document.querySelectorAll("[data-expand-toggle]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const targetId = btn.dataset.expandToggle;
      const panel = targetId ? document.getElementById(targetId) : null;
      if (!panel) return;
      const willOpen = panel.hasAttribute("hidden");
      if (willOpen) {
        panel.removeAttribute("hidden");
      } else {
        panel.setAttribute("hidden", "");
      }
      btn.setAttribute("aria-expanded", String(willOpen));
      const icon = btn.querySelector("i");
      if (icon) {
        icon.classList.toggle("bi-chevron-down", !willOpen);
        icon.classList.toggle("bi-chevron-up", willOpen);
      }
    });
  });

  // Quick 1-tap Habit Action Buttons (Temper Check Toggle / 2-Min Win)
  document.querySelectorAll("[data-habit-quick-action]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const habitId = btn.dataset.habitId;
      const logDate = btn.dataset.logDate;
      const isToggle = btn.dataset.habitToggle === "true";
      const status =
        isToggle && btn.classList.contains("is-done")
          ? "in_progress"
          : btn.dataset.status || "completed";

      btn.disabled = true;
      try {
        const res = await window.forgeFetch(`/api/v1/today/habits/${habitId}/logs/${logDate}`, {
          method: "PUT",
          body: JSON.stringify({ status }),
        });
        updateHabitRow(
          habitId,
          res.data.habit_state,
          res.data.habit_strip,
          status === "completed" || status === "minimum_version"
        );
        updateSummary(res.data.summary);
        showFeedback(
          `Updated '${res.data.habit_state.title}' to ${res.data.habit_state.state_label}.`,
          "success"
        );
      } catch (err) {
        showFeedback(err.message || "Could not update habit.", "warning");
      } finally {
        btn.disabled = false;
      }
    });
  });

  // Inline Measurable Habit Steppers (- / +)
  document.querySelectorAll("[data-stepper-delta]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const stepper = btn.closest("[data-habit-stepper]");
      if (!stepper) return;
      const habitId = stepper.dataset.habitId;
      const logDate = stepper.dataset.logDate;
      const step = Number(stepper.dataset.step || 1);
      const curVal = Number(stepper.dataset.currentVal || 0);
      const targetVal = stepper.dataset.targetVal ? Number(stepper.dataset.targetVal) : 0;
      const delta = Number(btn.dataset.stepperDelta || 0);
      const nextVal = Math.max(0, Math.round((curVal + delta * step) * 100) / 100);

      let status = "in_progress";
      if (nextVal > 0) {
        if (targetVal > 0 && nextVal < targetVal) {
          status = "partially_completed";
        } else {
          status = "completed";
        }
      }

      btn.disabled = true;
      try {
        const res = await window.forgeFetch(`/api/v1/today/habits/${habitId}/logs/${logDate}`, {
          method: "PUT",
          body: JSON.stringify({ status, achieved_value: nextVal }),
        });
        updateHabitRow(
          habitId,
          res.data.habit_state,
          res.data.habit_strip,
          status === "completed"
        );
        updateSummary(res.data.summary);
        showFeedback(
          `Logged ${formatNum(nextVal)} for '${res.data.habit_state.title}'.`,
          "success"
        );
      } catch (err) {
        showFeedback(err.message || "Could not update habit progress.", "warning");
      } finally {
        btn.disabled = false;
      }
    });
  });

  // Detailed Habit Progress Forms (Inside Expandable Panel)
  document.querySelectorAll("[data-habit-detail-form]").forEach((form) => {
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const habitId = form.dataset.habitId;
      const logDate = form.dataset.logDate;
      const formData = new FormData(form);

      const payload = {
        status: formData.get("status") || "completed",
        achieved_value: formData.get("achieved_value"),
        experienced_difficulty: formData.get("experienced_difficulty"),
        obstacle_tag: formData.get("obstacle_tag"),
        note: formData.get("note"),
        add_to_evidence: formData.get("add_to_evidence") === "on",
      };

      try {
        const res = await window.forgeFetch(`/api/v1/today/habits/${habitId}/logs/${logDate}`, {
          method: "PUT",
          body: JSON.stringify(payload),
        });
        updateHabitRow(habitId, res.data.habit_state, res.data.habit_strip, false);
        updateSummary(res.data.summary);
        showFeedback(`Saved progress for '${res.data.habit_state.title}'.`, "success");
      } catch (err) {
        showFeedback(err.message || "Could not save habit progress.", "warning");
      }
    });
  });

  // Inline Quick-Add Priority Task
  const quickTaskForm = document.getElementById("quick-task-form");
  const taskListEl = document.getElementById("today-task-list");

  function buildTaskRowElement(task, targetDate, identityTitle) {
    const row = document.createElement("div");
    row.className = "forge-check-row";
    row.dataset.taskRow = String(task.id);

    const main = document.createElement("div");
    main.className = "forge-check-main";

    const left = document.createElement("div");
    left.className = "forge-check-left";

    const toggleBtn = document.createElement("button");
    toggleBtn.type = "button";
    toggleBtn.className = `forge-check-circle${task.is_completed ? " is-done" : ""}`;
    toggleBtn.dataset.taskToggle = "";
    toggleBtn.dataset.taskId = String(task.id);
    toggleBtn.dataset.targetDate = targetDate;
    toggleBtn.setAttribute("aria-label", `Toggle ${task.title}`);
    if (task.is_completed) {
      toggleBtn.innerHTML = '<i class="bi bi-check2" aria-hidden="true"></i>';
    }

    const body = document.createElement("div");
    body.className = "min-w-0 flex-grow-1";

    const titleSpan = document.createElement("span");
    titleSpan.className = `forge-row-title${task.is_completed ? " text-decoration-line-through text-muted" : ""}`;
    titleSpan.dataset.taskTitle = String(task.id);
    titleSpan.dataset.taskEdit = String(task.id);
    titleSpan.title = "Double-click to edit title";
    titleSpan.textContent = task.title;

    const meta = document.createElement("div");
    meta.className = "forge-row-meta";
    const prioLabel = task.priority ? task.priority.charAt(0).toUpperCase() + task.priority.slice(1) : "Medium";
    meta.textContent = identityTitle ? `${prioLabel} · ${identityTitle}` : prioLabel;

    body.appendChild(titleSpan);
    body.appendChild(meta);
    left.appendChild(toggleBtn);
    left.appendChild(body);

    const editBtn = document.createElement("button");
    editBtn.type = "button";
    editBtn.className = "btn btn-sm btn-link text-decoration-none p-1 forge-row-meta";
    editBtn.dataset.taskEditTrigger = String(task.id);
    editBtn.setAttribute("aria-label", `Edit ${task.title}`);
    editBtn.title = "Edit title";
    editBtn.innerHTML = '<i class="bi bi-pencil" aria-hidden="true"></i>';

    main.appendChild(left);
    main.appendChild(editBtn);
    row.appendChild(main);
    return row;
  }

  if (quickTaskForm && taskListEl) {
    quickTaskForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const input = quickTaskForm.querySelector('input[name="title"]');
      const prioSelect = quickTaskForm.querySelector('select[name="priority"]');
      const identSelect = quickTaskForm.querySelector('select[name="identity_id"]');
      const targetDate = quickTaskForm.dataset.targetDate || "";
      const title = input ? input.value.trim() : "";
      if (title.length < 2) {
        showFeedback("Task title must be at least 2 characters.", "warning");
        if (input) input.focus();
        return;
      }

      const payload = {
        title,
        priority: prioSelect ? prioSelect.value : "medium",
        scheduled_date: targetDate,
      };
      let identityTitle = "";
      if (identSelect && identSelect.value) {
        payload.identity_id = Number(identSelect.value);
        identityTitle = identSelect.options[identSelect.selectedIndex].textContent;
      }

      const submitBtn = quickTaskForm.querySelector('button[type="submit"]');
      if (submitBtn) submitBtn.disabled = true;
      try {
        const res = await window.forgeFetch("/api/v1/today/tasks", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        const emptyNotice = document.getElementById("today-tasks-empty");
        if (emptyNotice) emptyNotice.remove();
        const rowEl = buildTaskRowElement(res.data.task, targetDate, identityTitle);
        taskListEl.prepend(rowEl);
        if (input) input.value = "";
        updateSummary(res.data.summary);
        showFeedback(`Added priority '${res.data.task.title}'.`, "success");
      } catch (err) {
        showFeedback(err.message || "Could not add priority.", "warning");
      } finally {
        if (submitBtn) submitBtn.disabled = false;
      }
    });
  }

  // Inline Task Edit Helper
  function startInlineTaskEdit(taskId) {
    const titleEl = document.querySelector(`[data-task-title="${taskId}"]`);
    if (!titleEl || titleEl.dataset.editing === "true") return;
    const originalTitle = titleEl.textContent.trim();
    titleEl.dataset.editing = "true";

    const input = document.createElement("input");
    input.type = "text";
    input.className = "forge-inline-edit-input";
    input.value = originalTitle;
    input.maxLength = 160;
    titleEl.replaceWith(input);
    input.focus();
    input.select();

    let finished = false;
    async function commitEdit(save) {
      if (finished) return;
      finished = true;
      const nextTitle = input.value.trim();
      titleEl.dataset.editing = "false";

      if (!save || nextTitle.length < 2 || nextTitle === originalTitle) {
        input.replaceWith(titleEl);
        return;
      }

      try {
        const targetDate = quickTaskForm ? quickTaskForm.dataset.targetDate : "";
        const res = await window.forgeFetch(`/api/v1/today/tasks/${taskId}`, {
          method: "PATCH",
          body: JSON.stringify({ title: nextTitle, target_date: targetDate }),
        });
        titleEl.textContent = res.data.task.title;
        input.replaceWith(titleEl);
        showFeedback(`Updated priority to '${res.data.task.title}'.`, "success");
      } catch (err) {
        input.replaceWith(titleEl);
        showFeedback(err.message || "Could not update task title.", "warning");
      }
    }

    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        commitEdit(true);
      } else if (e.key === "Escape") {
        e.preventDefault();
        commitEdit(false);
      }
    });
    input.addEventListener("blur", () => commitEdit(true));
  }

  // Delegated Task Toggle & Inline Title Edit on #today-task-list
  if (taskListEl) {
    taskListEl.addEventListener("click", async (event) => {
      const toggleBtn = event.target.closest("[data-task-toggle]");
      if (toggleBtn) {
        const taskId = toggleBtn.dataset.taskId;
        const targetDate = toggleBtn.dataset.targetDate;
        toggleBtn.disabled = true;
        try {
          const res = await window.forgeFetch(`/api/v1/today/tasks/${taskId}/toggle`, {
            method: "POST",
            body: JSON.stringify({ target_date: targetDate }),
          });
          const task = res.data.task;
          const titleEl = document.querySelector(`[data-task-title="${taskId}"]`);
          if (titleEl) {
            titleEl.classList.toggle("text-decoration-line-through", task.is_completed);
            titleEl.classList.toggle("text-muted", task.is_completed);
          }
          applyCircleState(toggleBtn, task.is_completed ? "completed" : "in_progress", task.is_completed);
          updateSummary(res.data.summary);
        } catch (err) {
          showFeedback(err.message || "Could not update task.", "warning");
        } finally {
          toggleBtn.disabled = false;
        }
        return;
      }

      const editBtn = event.target.closest("[data-task-edit-trigger]");
      if (editBtn) {
        startInlineTaskEdit(editBtn.dataset.taskEditTrigger);
      }
    });

    taskListEl.addEventListener("dblclick", (event) => {
      const titleEl = event.target.closest("[data-task-edit]");
      if (titleEl) {
        startInlineTaskEdit(titleEl.dataset.taskEdit);
      }
    });
  }

  // 1-Tap Commitment Fulfillment
  document.querySelectorAll("[data-commitment-fulfill]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const commitmentId = btn.dataset.commitmentFulfill;
      const targetDate = btn.dataset.targetDate;
      btn.disabled = true;
      try {
        const res = await window.forgeFetch(`/api/v1/today/commitments/${commitmentId}/fulfill`, {
          method: "POST",
          body: JSON.stringify({ target_date: targetDate }),
        });
        btn.textContent = "Kept";
        btn.classList.remove("btn-outline-secondary");
        btn.classList.add("btn-dark");
        const row = btn.closest("[data-commitment-row]");
        if (row) {
          const title = row.querySelector(".forge-row-title");
          if (title) title.classList.add("text-decoration-line-through", "text-muted");
        }
        showFeedback(`Fulfilled commitment '${res.data.commitment.title}'.`, "success");
      } catch (err) {
        btn.disabled = false;
        showFeedback(err.message || "Could not fulfill commitment.", "warning");
      }
    });
  });
});
