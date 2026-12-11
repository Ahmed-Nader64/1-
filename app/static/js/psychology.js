/**
 * Psychological Development Engine helpers (CSP-compliant, zero inline scripts).
 */
document.addEventListener("DOMContentLoaded", () => {
  const challengeButtons = document.querySelectorAll("[data-challenge-example]");
  if (!challengeButtons.length) return;

  const titleInput = document.querySelector('input[name="title"]');
  const resistanceInput = document.querySelector('input[name="resistance_expected"]');
  const boundaryInput = document.querySelector('input[name="healthy_boundary"]');

  challengeButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      if (titleInput && btn.dataset.title) titleInput.value = btn.dataset.title;
      if (resistanceInput && btn.dataset.resistance) resistanceInput.value = btn.dataset.resistance;
      if (boundaryInput && btn.dataset.boundary) boundaryInput.value = btn.dataset.boundary;
      if (titleInput) titleInput.focus();
    });
  });
});
