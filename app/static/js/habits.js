/**
 * Habit form & reschedule progressive disclosure (CSP-compliant, zero inline scripts).
 */
document.addEventListener("DOMContentLoaded", () => {
  const scheduleSelect = document.querySelector('select[name="schedule_type"]');
  const schedulePanels = document.querySelectorAll("[data-schedule-panel]");

  function syncSchedulePanels() {
    if (!scheduleSelect) return;
    const selected = scheduleSelect.value;
    schedulePanels.forEach((panel) => {
      const target = panel.getAttribute("data-schedule-panel");
      panel.classList.toggle("d-none", target !== selected);
    });
  }

  if (scheduleSelect) {
    scheduleSelect.addEventListener("change", syncSchedulePanels);
    syncSchedulePanels();
  }

  const reminderCheckbox = document.querySelector('input[name="reminder_enabled"]');
  const reminderPanel = document.querySelector("[data-reminder-panel]");
  function syncReminderPanel() {
    if (!reminderCheckbox || !reminderPanel) return;
    reminderPanel.classList.toggle("d-none", !reminderCheckbox.checked);
  }
  if (reminderCheckbox && reminderPanel) {
    reminderCheckbox.addEventListener("change", syncReminderPanel);
    syncReminderPanel();
  }

  const habitTypeSelect = document.querySelector('select[name="habit_type"]');
  const targetSection = document.querySelector("[data-target-section]");
  const badHabitSection = document.querySelector("[data-bad-habit-section]");
  const unitInput = document.querySelector('input[name="target_unit"]');

  function syncHabitTypeSections() {
    if (!habitTypeSelect) return;
    const ht = habitTypeSelect.value;

    if (badHabitSection) {
      badHabitSection.classList.toggle("border-warning", ht === "abstinence");
    }

    if (targetSection) {
      targetSection.classList.toggle("opacity-75", ht === "completion");
    }

    if (unitInput && !unitInput.value) {
      if (ht === "duration") {
        unitInput.placeholder = "minutes";
      } else if (ht === "quantity") {
        unitInput.placeholder = "pages, reps, glasses";
      } else if (ht === "frequency") {
        unitInput.placeholder = "times";
      } else {
        unitInput.placeholder = "optional unit";
      }
    }
  }

  if (habitTypeSelect) {
    habitTypeSelect.addEventListener("change", syncHabitTypeSections);
    syncHabitTypeSections();
  }
});
