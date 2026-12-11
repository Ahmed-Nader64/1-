/**
 * Refresh-resilient Live Focus Timer controller backed by /api/v1/focus/*.
 */
document.addEventListener("DOMContentLoaded", () => {
  const root = document.getElementById("focus-timer-root");
  if (!root) return;

  const setupPanel = document.getElementById("timer-setup-panel");
  const activePanel = document.getElementById("timer-active-panel");
  const alertBox = document.getElementById("focus-timer-alert");
  const completionBanner = document.getElementById("focus-completion-banner");
  const captureLearningLink = document.getElementById("capture-learning-cta");
  const completionText = document.getElementById("focus-completion-text");

  const modeButtons = root.querySelectorAll("[data-focus-mode]");
  const sessionTypeInput = document.getElementById("live-session-type");
  const plannedInput = document.getElementById("live-planned-minutes");
  const intentionInput = document.getElementById("live-intention-note");
  const taskSelect = document.getElementById("live-task-id");
  const habitSelect = document.getElementById("live-habit-id");
  const goalSelect = document.getElementById("live-goal-id");
  const identitySelect = document.getElementById("live-identity-id");
  const startBtn = document.getElementById("btn-start-focus");
  const notificationsEnabledInput = document.getElementById("focus-notifications-enabled");
  const soundEnabledInput = document.getElementById("focus-sound-enabled");

  const activeTypeBadge = document.getElementById("active-type-badge");
  const activeClock = document.getElementById("active-clock-display");
  const activeSubclock = document.getElementById("active-subclock-display");
  const activeProgressBar = document.getElementById("active-progress-bar");
  const activeIntentionText = document.getElementById("active-intention-text");
  const activeLinksContainer = document.getElementById("active-links-container");
  const activeInterruptionCount = document.getElementById("active-interruption-count");
  const activeInterruptionList = document.getElementById("active-interruption-list");

  const interruptNoteInput = document.getElementById("interrupt-note-input");
  const interruptBtn = document.getElementById("btn-log-interruption");

  const finishNoteInput = document.getElementById("finish-outcome-note");
  const finishObstacleSelect = document.getElementById("finish-obstacle-tag");
  const markTaskWrap = document.getElementById("finish-mark-task-wrap");
  const markTaskCheckbox = document.getElementById("finish-mark-task");
  const markHabitWrap = document.getElementById("finish-mark-habit-wrap");
  const markHabitCheckbox = document.getElementById("finish-mark-habit");

  const finishCompletedBtn = document.getElementById("btn-finish-completed");
  const finishInterruptedBtn = document.getElementById("btn-finish-interrupted");
  const finishAbortedBtn = document.getElementById("btn-finish-aborted");

  const statWorkMinutes = document.getElementById("stat-work-minutes");
  const statWorkSessions = document.getElementById("stat-work-sessions");
  const statBreakSessions = document.getElementById("stat-break-sessions");
  const statInterruptions = document.getElementById("stat-interruptions");

  const defaultUserFocus = parseInt(root.dataset.defaultMinutes || "25", 10) || 25;
  const presetMinutes = {
    pomodoro: defaultUserFocus,
    custom: 45,
    short_break: 5,
    long_break: 15,
  };

  let activeSession = null;
  let tickHandle = null;
  let completionAnnouncedFor = null;
  let audioContext = null;
  const baseTitle = document.title;

  function readAlertPreference(key, fallback = true) {
    try {
      const saved = window.localStorage.getItem(key);
      return saved === null ? fallback : saved === "true";
    } catch (_) {
      return fallback;
    }
  }

  function saveAlertPreference(key, value) {
    try {
      window.localStorage.setItem(key, String(value));
    } catch (_) {
      // Timer alerts still work for the current page when storage is unavailable.
    }
  }

  if (notificationsEnabledInput) {
    notificationsEnabledInput.checked = readAlertPreference("forge-focus-notifications");
    notificationsEnabledInput.addEventListener("change", () => {
      saveAlertPreference("forge-focus-notifications", notificationsEnabledInput.checked);
    });
  }
  if (soundEnabledInput) {
    soundEnabledInput.checked = readAlertPreference("forge-focus-sound");
    soundEnabledInput.addEventListener("change", () => {
      saveAlertPreference("forge-focus-sound", soundEnabledInput.checked);
    });
  }

  async function prepareTimerAlerts() {
    let permissionRequest = null;
    if (
      notificationsEnabledInput &&
      notificationsEnabledInput.checked &&
      "Notification" in window &&
      Notification.permission === "default"
    ) {
      try {
        // Start the permission prompt synchronously within the Start button gesture.
        permissionRequest = Notification.requestPermission();
      } catch (_) {
        // The in-page banner remains available if the browser declines permission.
      }
    }
    if (soundEnabledInput && soundEnabledInput.checked && window.AudioContext) {
      audioContext = audioContext || new window.AudioContext();
      if (audioContext.state === "suspended") await audioContext.resume();
    }
    if (permissionRequest) {
      try {
        await permissionRequest;
      } catch (_) {
        // The in-page banner remains available if the browser declines permission.
      }
    }
  }

  function playCompletionSound() {
    if (!soundEnabledInput || !soundEnabledInput.checked || !audioContext) return;
    const now = audioContext.currentTime;
    [0, 0.22].forEach((offset, index) => {
      const oscillator = audioContext.createOscillator();
      const gain = audioContext.createGain();
      oscillator.type = "sine";
      oscillator.frequency.value = index === 0 ? 880 : 1175;
      gain.gain.setValueAtTime(0.0001, now + offset);
      gain.gain.exponentialRampToValueAtTime(0.16, now + offset + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + offset + 0.18);
      oscillator.connect(gain).connect(audioContext.destination);
      oscillator.start(now + offset);
      oscillator.stop(now + offset + 0.2);
    });
  }

  function announceTimerCompletion(session) {
    if (!session || completionAnnouncedFor === session.id) return;
    completionAnnouncedFor = session.id;
    const isBreak = session.session_type === "short_break" || session.session_type === "long_break";
    const title = isBreak ? "Break complete" : "Focus session complete";
    const message = isBreak ? "Your break is over. Ready when you are." : "Your planned focus time is complete.";
    showAlert(`${title}. ${message}`, "success");
    playCompletionSound();
    if (
      notificationsEnabledInput &&
      notificationsEnabledInput.checked &&
      "Notification" in window &&
      Notification.permission === "granted"
    ) {
      new Notification(title, { body: message, tag: `forge-focus-${session.id}` });
    }
  }

  function showAlert(message, level = "warning") {
    if (!alertBox) return;
    alertBox.textContent = message;
    alertBox.className = `alert alert-${level} small py-2 mb-3`;
    alertBox.classList.remove("d-none");
  }

  function clearAlert() {
    if (!alertBox) return;
    alertBox.classList.add("d-none");
  }

  function formatDuration(totalSeconds) {
    const abs = Math.abs(Math.floor(totalSeconds));
    const hrs = Math.floor(abs / 3600);
    const mins = Math.floor((abs % 3600) / 60);
    const secs = abs % 60;
    const mm = String(mins).padStart(2, "0");
    const ss = String(secs).padStart(2, "0");
    if (hrs > 0) {
      return `${hrs}:${mm}:${ss}`;
    }
    return `${mm}:${ss}`;
  }

  function updateSummaryStats(summary) {
    if (!summary) return;
    if (statWorkMinutes) statWorkMinutes.textContent = `${summary.work_minutes_today}m`;
    if (statWorkSessions) statWorkSessions.textContent = String(summary.work_sessions_today);
    if (statBreakSessions) statBreakSessions.textContent = String(summary.break_sessions_today);
    if (statInterruptions) statInterruptions.textContent = String(summary.interruptions_today);
  }

  function renderInterruptions(session) {
    if (activeInterruptionCount) {
      activeInterruptionCount.textContent = String(session.interruption_count || 0);
    }
    if (!activeInterruptionList) return;
    activeInterruptionList.innerHTML = "";
    const items = Array.isArray(session.interruption_list) ? session.interruption_list : [];
    if (items.length === 0) {
      const li = document.createElement("li");
      li.className = "text-muted";
      li.textContent = "No interruptions logged in this session.";
      activeInterruptionList.appendChild(li);
      return;
    }
    items.forEach((item, idx) => {
      const li = document.createElement("li");
      const timeLabel = item.at ? new Date(item.at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "";
      li.textContent = timeLabel ? `#${idx + 1} (${timeLabel}) — ${item.note}` : `#${idx + 1} — ${item.note}`;
      activeInterruptionList.appendChild(li);
    });
  }

  function renderActiveClock() {
    if (!activeSession) return;
    const startMs = Date.parse(activeSession.started_at);
    const elapsedSec = Math.max(0, Math.floor((Date.now() - startMs) / 1000));
    const plannedSec = (activeSession.planned_minutes || 25) * 60;
    const remainingSec = plannedSec - elapsedSec;

    if (remainingSec >= 0) {
      activeClock.textContent = formatDuration(remainingSec);
      activeSubclock.textContent = `Elapsed ${formatDuration(elapsedSec)} of ${activeSession.planned_minutes}m planned`;
      document.title = `${formatDuration(remainingSec)} · FORGE Focus`;
    } else {
      activeClock.textContent = `+${formatDuration(-remainingSec)}`;
      activeSubclock.textContent = `Planned ${activeSession.planned_minutes}m reached · Total elapsed ${formatDuration(elapsedSec)}`;
      document.title = `+${formatDuration(-remainingSec)} · FORGE Focus`;
      announceTimerCompletion(activeSession);
    }

    if (activeProgressBar) {
      const pct = Math.min(100, Math.round((elapsedSec / Math.max(1, plannedSec)) * 100));
      activeProgressBar.style.width = `${pct}%`;
      activeProgressBar.setAttribute("aria-valuenow", String(pct));
    }
  }

  function showActiveSession(session) {
    activeSession = session;
    completionAnnouncedFor = null;
    if (completionBanner) completionBanner.classList.add("d-none");
    setupPanel.classList.add("d-none");
    activePanel.classList.remove("d-none");

    activeTypeBadge.textContent = session.session_type_label || session.session_type;
    activeIntentionText.textContent = session.intention_note || "Stay present on one clear step.";

    if (activeLinksContainer) {
      activeLinksContainer.innerHTML = "";
      const badges = [
        session.task_title ? `Task: ${session.task_title}` : null,
        session.habit_title ? `Habit: ${session.habit_title}` : null,
        session.goal_title ? `Goal: ${session.goal_title}` : null,
        session.identity_name ? `Identity: ${session.identity_name}` : null,
      ].filter(Boolean);
      badges.forEach((label) => {
        const span = document.createElement("span");
        span.className = "badge bg-light text-dark border me-1 mb-1";
        span.textContent = label;
        activeLinksContainer.appendChild(span);
      });
    }

    const isWork = session.session_type === "pomodoro" || session.session_type === "custom";
    if (markTaskWrap && markTaskCheckbox) {
      markTaskCheckbox.checked = false;
      markTaskWrap.classList.toggle("d-none", !(isWork && session.task_id));
    }
    if (markHabitWrap && markHabitCheckbox) {
      markHabitCheckbox.checked = false;
      markHabitWrap.classList.toggle("d-none", !(isWork && session.habit_id));
    }

    renderInterruptions(session);
    renderActiveClock();
    if (tickHandle) clearInterval(tickHandle);
    tickHandle = setInterval(renderActiveClock, 500);
  }

  function showSetupPanel() {
    activeSession = null;
    if (tickHandle) {
      clearInterval(tickHandle);
      tickHandle = null;
    }
    document.title = baseTitle;
    activePanel.classList.add("d-none");
    setupPanel.classList.remove("d-none");
  }

  modeButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      const mode = btn.getAttribute("data-focus-mode");
      modeButtons.forEach((b) => {
        b.classList.remove("btn-primary");
        b.classList.add("btn-outline-secondary");
      });
      btn.classList.remove("btn-outline-secondary");
      btn.classList.add("btn-primary");
      if (sessionTypeInput) sessionTypeInput.value = mode;
      if (plannedInput && presetMinutes[mode]) {
        plannedInput.value = String(presetMinutes[mode]);
      }
    });
  });

  if (startBtn) {
    startBtn.addEventListener("click", async () => {
      clearAlert();
      startBtn.disabled = true;
      try {
        await prepareTimerAlerts();
        const data = await window.forgeFetch("/api/v1/focus/start", {
          method: "POST",
          body: JSON.stringify({
            session_type: sessionTypeInput ? sessionTypeInput.value : "pomodoro",
            planned_minutes: plannedInput ? parseInt(plannedInput.value, 10) : defaultUserFocus,
            intention_note: intentionInput ? intentionInput.value : "",
            task_id: taskSelect ? taskSelect.value : "0",
            habit_id: habitSelect ? habitSelect.value : "0",
            goal_id: goalSelect ? goalSelect.value : "0",
            identity_id: identitySelect ? identitySelect.value : "0",
          }),
        });
        updateSummaryStats(data.summary);
        showActiveSession(data.session);
      } catch (err) {
        if (err.status === 409 && err.payload && err.payload.active) {
          showAlert("Recovered your already-running focus session.", "info");
          showActiveSession(err.payload.active);
        } else {
          showAlert(err.message || "Could not start focus session.", "danger");
        }
      } finally {
        startBtn.disabled = false;
      }
    });
  }

  if (interruptBtn) {
    interruptBtn.addEventListener("click", async () => {
      if (!activeSession) return;
      clearAlert();
      interruptBtn.disabled = true;
      try {
        const data = await window.forgeFetch(`/api/v1/focus/${activeSession.id}/interrupt`, {
          method: "POST",
          body: JSON.stringify({
            note: interruptNoteInput ? interruptNoteInput.value : "",
          }),
        });
        activeSession = data.session;
        if (interruptNoteInput) interruptNoteInput.value = "";
        renderInterruptions(activeSession);
      } catch (err) {
        showAlert(err.message || "Could not log interruption.", "danger");
      } finally {
        interruptBtn.disabled = false;
      }
    });
  }

  async function finalizeSession(targetStatus) {
    if (!activeSession) return;
    clearAlert();
    [finishCompletedBtn, finishInterruptedBtn, finishAbortedBtn].forEach((b) => {
      if (b) b.disabled = true;
    });
    try {
      const data = await window.forgeFetch(`/api/v1/focus/${activeSession.id}/finish`, {
        method: "POST",
        body: JSON.stringify({
          status: targetStatus,
          outcome_note: finishNoteInput ? finishNoteInput.value : "",
          obstacle_tag: finishObstacleSelect ? finishObstacleSelect.value : "",
          mark_task_done: Boolean(markTaskCheckbox && markTaskCheckbox.checked),
          mark_habit_done: Boolean(markHabitCheckbox && markHabitCheckbox.checked),
        }),
      });
      const finished = data.session;
      updateSummaryStats(data.summary);
      if (finishNoteInput) finishNoteInput.value = "";
      if (finishObstacleSelect) finishObstacleSelect.value = "";
      showSetupPanel();

      if (completionBanner && completionText && captureLearningLink) {
        const isWork = finished.session_type === "pomodoro" || finished.session_type === "custom";
        completionText.textContent = isWork
          ? `Recorded ${finished.actual_minutes}m of focused work (${finished.session_type_label}).`
          : `Break finished (${finished.actual_minutes}m). Ready for your next deep block.`;
        captureLearningLink.href = `/knowledge/new?focus_session_id=${finished.id}`;
        captureLearningLink.classList.toggle("d-none", !isWork || finished.status === "aborted");
        completionBanner.classList.remove("d-none");
      }
    } catch (err) {
      showAlert(err.message || "Could not finish focus session.", "danger");
    } finally {
      [finishCompletedBtn, finishInterruptedBtn, finishAbortedBtn].forEach((b) => {
        if (b) b.disabled = false;
      });
    }
  }

  if (finishCompletedBtn) finishCompletedBtn.addEventListener("click", () => finalizeSession("completed"));
  if (finishInterruptedBtn) finishInterruptedBtn.addEventListener("click", () => finalizeSession("interrupted"));
  if (finishAbortedBtn) finishAbortedBtn.addEventListener("click", () => finalizeSession("aborted"));

  try {
    const initial = JSON.parse(root.dataset.active || "null");
    if (initial && initial.status === "in_progress") {
      showActiveSession(initial);
    }
  } catch (_) {
    // Ignore malformed initial JSON
  }
});
