/**
 * FORGE Tempered App Shell Controller:
 * - Light/Dark theme persistence
 * - Left rail collapse (`[`)
 * - Command Palette (`Cmd/Ctrl + K`)
 * - Mobile "More" drawer sheet
 * - Global keyboard navigation chords (`G` then `T/H/K/F/G/R`, `N`, `?`)
 */
document.addEventListener("DOMContentLoaded", () => {
  const root = document.documentElement;

  // 1. Theme persistence (default: light, opt-in dark)
  function applyTheme(theme) {
    if (theme === "dark") {
      root.setAttribute("data-theme", "dark");
    } else {
      root.removeAttribute("data-theme");
    }
    document.querySelectorAll("[data-theme-label]").forEach((el) => {
      el.textContent = theme === "dark" ? "Light mode" : "Dark mode";
    });
    document.querySelectorAll("[data-theme-icon]").forEach((icon) => {
      icon.className = theme === "dark" ? "bi bi-sun" : "bi bi-moon";
    });
  }

  const savedTheme = localStorage.getItem("forgeTheme") || "light";
  applyTheme(savedTheme);

  document.querySelectorAll("[data-theme-toggle]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      localStorage.setItem("forgeTheme", next);
      applyTheme(next);
    });
  });

  // 2. Left Rail Collapse
  const shellEl = document.getElementById("forge-app-shell");
  function setRailCollapsed(collapsed) {
    if (!shellEl) return;
    shellEl.classList.toggle("is-rail-collapsed", collapsed);
    localStorage.setItem("forgeRailCollapsed", collapsed ? "1" : "0");
    document.querySelectorAll("[data-rail-toggle]").forEach((btn) => {
      btn.setAttribute("aria-expanded", collapsed ? "false" : "true");
    });
  }

  if (shellEl && localStorage.getItem("forgeRailCollapsed") === "1") {
    setRailCollapsed(true);
  }
  document.querySelectorAll("[data-rail-toggle]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!shellEl) return;
      setRailCollapsed(!shellEl.classList.contains("is-rail-collapsed"));
    });
  });

  // 3. Command Palette (`Cmd/Ctrl + K`)
  const paletteBackdrop = document.getElementById("forge-palette-backdrop");
  const paletteInput = document.getElementById("forge-palette-input");
  const paletteItems = paletteBackdrop
    ? Array.from(paletteBackdrop.querySelectorAll("[data-palette-item]"))
    : [];
  let selectedPaletteIdx = 0;

  function visiblePaletteItems() {
    return paletteItems.filter((item) => !item.classList.contains("d-none"));
  }

  function highlightPaletteIndex(idx) {
    const visible = visiblePaletteItems();
    visible.forEach((item, i) => {
      item.classList.toggle("is-selected", i === idx);
    });
    selectedPaletteIdx = Math.max(0, Math.min(idx, visible.length - 1));
  }

  function filterPalette(query) {
    const q = (query || "").trim().toLowerCase();
    paletteItems.forEach((item) => {
      const text = (item.dataset.keywords || item.textContent || "").toLowerCase();
      item.classList.toggle("d-none", Boolean(q) && !text.includes(q));
    });
    highlightPaletteIndex(0);
  }

  function openPalette() {
    if (!paletteBackdrop) return;
    paletteBackdrop.classList.remove("d-none");
    if (paletteInput) {
      paletteInput.value = "";
      filterPalette("");
      window.setTimeout(() => paletteInput.focus(), 20);
    }
  }

  function closePalette() {
    if (!paletteBackdrop) return;
    paletteBackdrop.classList.add("d-none");
  }

  document.querySelectorAll("[data-open-palette]").forEach((btn) => {
    btn.addEventListener("click", () => openPalette());
  });
  document.querySelectorAll("[data-close-palette]").forEach((btn) => {
    btn.addEventListener("click", () => closePalette());
  });
  if (paletteBackdrop) {
    paletteBackdrop.addEventListener("click", (e) => {
      if (e.target === paletteBackdrop) closePalette();
    });
  }
  if (paletteInput) {
    paletteInput.addEventListener("input", () => filterPalette(paletteInput.value));
    paletteInput.addEventListener("keydown", (e) => {
      const visible = visiblePaletteItems();
      if (e.key === "ArrowDown") {
        e.preventDefault();
        highlightPaletteIndex((selectedPaletteIdx + 1) % Math.max(1, visible.length));
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        highlightPaletteIndex(
          (selectedPaletteIdx - 1 + Math.max(1, visible.length)) % Math.max(1, visible.length)
        );
      } else if (e.key === "Enter" && visible[selectedPaletteIdx]) {
        e.preventDefault();
        visible[selectedPaletteIdx].click();
      } else if (e.key === "Escape") {
        e.preventDefault();
        closePalette();
      }
    });
  }

  // 4. Mobile "More" Sheet
  const mobileSheet = document.getElementById("forge-mobile-sheet");
  function toggleMobileSheet(forceOpen = null) {
    if (!mobileSheet) return;
    const shouldOpen =
      forceOpen !== null ? forceOpen : mobileSheet.classList.contains("d-none");
    mobileSheet.classList.toggle("d-none", !shouldOpen);
  }
  document.querySelectorAll("[data-mobile-more-toggle]").forEach((btn) => {
    btn.addEventListener("click", () => toggleMobileSheet());
  });
  document.querySelectorAll("[data-mobile-sheet-close]").forEach((btn) => {
    btn.addEventListener("click", () => toggleMobileSheet(false));
  });
  if (mobileSheet) {
    mobileSheet.addEventListener("click", (e) => {
      if (e.target === mobileSheet) toggleMobileSheet(false);
    });
  }

  // 5. Shortcut Cheat Sheet Modal
  const shortcutSheet = document.getElementById("forge-shortcut-sheet");
  function toggleShortcutSheet(forceOpen = null) {
    if (!shortcutSheet) return;
    const open =
      forceOpen !== null ? forceOpen : shortcutSheet.classList.contains("d-none");
    shortcutSheet.classList.toggle("d-none", !open);
  }
  document.querySelectorAll("[data-shortcut-close]").forEach((btn) => {
    btn.addEventListener("click", () => toggleShortcutSheet(false));
  });
  if (shortcutSheet) {
    shortcutSheet.addEventListener("click", (e) => {
      if (e.target === shortcutSheet) toggleShortcutSheet(false);
    });
  }

  // 6. Global Keyboard Shortcuts
  let awaitingGo = false;
  let goTimer = null;

  function isEditableTarget(el) {
    if (!el) return false;
    const tag = (el.tagName || "").toLowerCase();
    return tag === "input" || tag === "textarea" || tag === "select" || el.isContentEditable;
  }

  document.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      if (paletteBackdrop && !paletteBackdrop.classList.contains("d-none")) {
        closePalette();
      } else {
        openPalette();
      }
      return;
    }

    if (e.key === "Escape") {
      closePalette();
      toggleMobileSheet(false);
      toggleShortcutSheet(false);
      return;
    }

    if (isEditableTarget(document.activeElement)) return;
    if (e.metaKey || e.ctrlKey || e.altKey) return;

    const key = e.key.toLowerCase();
    if (awaitingGo) {
      awaitingGo = false;
      if (goTimer) clearTimeout(goTimer);
      const map = {
        t: "/today",
        h: "/habits/",
        k: "/tasks/",
        f: "/focus",
        g: "/goals/",
        r: "/reviews/",
        a: "/analytics/",
        i: "/identities/",
      };
      if (map[key]) {
        e.preventDefault();
        window.location.href = map[key];
      }
      return;
    }

    if (key === "g") {
      awaitingGo = true;
      goTimer = window.setTimeout(() => {
        awaitingGo = false;
      }, 900);
      return;
    }

    if (key === "[") {
      e.preventDefault();
      if (shellEl) setRailCollapsed(!shellEl.classList.contains("is-rail-collapsed"));
    } else if (key === "n") {
      const quickInput = document.getElementById("quick-task-title");
      if (quickInput) {
        e.preventDefault();
        quickInput.focus();
      }
    } else if (e.key === "?") {
      e.preventDefault();
      toggleShortcutSheet();
    }
  });
});
