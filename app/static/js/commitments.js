/**
 * Commitment Recovery Protocol progressive UI helpers (CSP-compliant, zero inline scripts).
 */
document.addEventListener("DOMContentLoaded", () => {
  const adjustToggle = document.querySelector('input[name="create_adjusted_commitment"]');
  const adjustPanel = document.querySelector("[data-adjusted-commitment-panel]");

  function syncAdjustedPanel() {
    if (!adjustToggle || !adjustPanel) return;
    adjustPanel.classList.toggle("d-none", !adjustToggle.checked);
  }

  if (adjustToggle && adjustPanel) {
    adjustToggle.addEventListener("change", syncAdjustedPanel);
    syncAdjustedPanel();
  }

  const obstacleSelect = document.querySelector('select[name="obstacle_tag"]');
  const unrealisticBox = document.querySelector('input[name="was_unrealistic"]');
  const previewEl = document.getElementById("recovery-suggestion-preview");

  function syncSuggestionPreview() {
    if (!previewEl || !obstacleSelect) return;
    if (unrealisticBox && unrealisticBox.checked) {
      previewEl.textContent = previewEl.dataset.unrealisticSuggestion || "";
      return;
    }
    const key = `suggestion_${obstacleSelect.value}`;
    const candidate = previewEl.dataset[key] || previewEl.dataset.defaultSuggestion || "";
    if (candidate) {
      previewEl.textContent = candidate;
    }
  }

  if (previewEl && obstacleSelect) {
    obstacleSelect.addEventListener("change", syncSuggestionPreview);
    if (unrealisticBox) {
      unrealisticBox.addEventListener("change", syncSuggestionPreview);
    }
    syncSuggestionPreview();
  }
});
