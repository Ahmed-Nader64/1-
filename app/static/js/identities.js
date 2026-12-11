/**
 * Identity & Onboarding form helpers (CSP-compliant, zero inline scripts).
 */
document.addEventListener("DOMContentLoaded", () => {
  const exampleButtons = document.querySelectorAll("[data-identity-example]");
  if (!exampleButtons.length) {
    return;
  }

  const nameInput = document.querySelector('input[name="name"]');
  const categorySelect = document.querySelector('select[name="category"]');
  const descInput = document.querySelector('textarea[name="description"]');
  const reasonInput = document.querySelector('textarea[name="why_it_matters"]');
  const behaviorsInput = document.querySelector('textarea[name="supporting_behaviors"]');

  exampleButtons.forEach((button) => {
    button.addEventListener("click", () => {
      if (nameInput && button.dataset.title) {
        nameInput.value = button.dataset.title;
      }
      if (categorySelect && button.dataset.category) {
        categorySelect.value = button.dataset.category;
      }
      if (descInput && button.dataset.description) {
        descInput.value = button.dataset.description;
      }
      if (reasonInput && button.dataset.reason) {
        reasonInput.value = button.dataset.reason;
      }
      if (behaviorsInput && button.dataset.behaviors) {
        behaviorsInput.value = button.dataset.behaviors;
      }
      if (nameInput) {
        nameInput.focus();
      }
    });
  });
});
