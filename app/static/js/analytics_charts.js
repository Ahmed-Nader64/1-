/**
 * Chart.js Behavioral Analytics renderer for FORGE (CSP-compliant, zero inline scripts).
 */
document.addEventListener("DOMContentLoaded", async () => {
  const rootEl = document.getElementById("analytics-root");
  if (!rootEl || typeof window.Chart === "undefined") {
    return;
  }

  const endpoint = rootEl.dataset.apiUrl || "/api/v1/analytics/overview";
  const query = window.location.search || "";

  let payload;
  try {
    const res = await window.forgeFetch(`${endpoint}${query}`);
    payload = res.data;
  } catch (err) {
    const errBox = document.getElementById("analytics-error-banner");
    if (errBox) {
      errBox.textContent = err.message || "Unable to load analytics charts.";
      errBox.classList.remove("d-none");
    }
    return;
  }

  const palette = ["#1E40AF", "#0F766E", "#2F855A", "#B45309", "#6D28D9", "#334155"];

  // 1. Current Week vs Previous Week Chart
  const weeklyCtx = document.getElementById("chart-weekly-comparison");
  if (weeklyCtx) {
    const wk = payload.weekly_comparison;
    new Chart(weeklyCtx, {
      type: "bar",
      data: {
        labels: wk.labels,
        datasets: [
          {
            label: `This Week (${wk.current_week_range})`,
            data: wk.current_daily_showups,
            backgroundColor: "#1E40AF",
          },
          {
            label: `Previous Week (${wk.previous_week_range})`,
            data: wk.previous_daily_showups,
            backgroundColor: "#94A3B8",
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
      },
    });
  }

  // 2. Current Month vs Previous Month Comparison Chart
  const monthlyCtx = document.getElementById("chart-monthly-comparison");
  if (monthlyCtx) {
    const mo = payload.monthly_comparison;
    new Chart(monthlyCtx, {
      type: "bar",
      data: {
        labels: mo.labels,
        datasets: [
          {
            label: mo.current_month_label,
            data: mo.current_rates,
            backgroundColor: "#0F766E",
          },
          {
            label: mo.previous_month_label,
            data: mo.previous_rates,
            backgroundColor: "#CBD5E1",
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { y: { beginAtZero: true, max: 100 } },
      },
    });
  }

  // 3. Individual Habit Trends & Multi-Habit Comparison
  const trendsCtx = document.getElementById("chart-habit-trends");
  if (trendsCtx) {
    const ht = payload.habit_trends;
    if (ht.series.length > 0 && ht.bucket_labels.length > 0) {
      new Chart(trendsCtx, {
        type: "line",
        data: {
          labels: ht.bucket_labels,
          datasets: ht.series.map((s, idx) => ({
            label: s.title,
            data: s.weekly_rates,
            borderColor: palette[idx % palette.length],
            backgroundColor: palette[idx % palette.length],
            tension: 0.25,
            fill: false,
          })),
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: { y: { beginAtZero: true, max: 100 } },
        },
      });
    }
  }

  // 4. Habit Completion Distribution
  const distCtx = document.getElementById("chart-completion-dist");
  if (distCtx) {
    const dist = payload.completion_distribution;
    const total = dist.values.reduce((acc, v) => acc + v, 0);
    if (total > 0) {
      new Chart(distCtx, {
        type: "doughnut",
        data: {
          labels: dist.labels,
          datasets: [
            {
              data: dist.values,
              backgroundColor: ["#2F855A", "#0F766E", "#0369A1", "#B45309", "#991B1B"],
            },
          ],
        },
        options: { responsive: true, maintainAspectRatio: false },
      });
    }
  }

  // 5. Focus Time Daily Trend
  const focusTrendCtx = document.getElementById("chart-focus-trend");
  if (focusTrendCtx) {
    const fc = payload.focus_charts;
    new Chart(focusTrendCtx, {
      type: "bar",
      data: {
        labels: fc.daily_labels,
        datasets: [
          {
            label: "Focused Minutes",
            data: fc.daily_minutes,
            backgroundColor: "#1E40AF",
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
      },
    });
  }

  // 6. Focus Time by Identity
  const focusIdCtx = document.getElementById("chart-focus-identity");
  if (focusIdCtx) {
    const fc = payload.focus_charts;
    if (fc.by_identity_labels.length > 0) {
      new Chart(focusIdCtx, {
        type: "bar",
        data: {
          labels: fc.by_identity_labels,
          datasets: [
            {
              label: "Minutes",
              data: fc.by_identity_minutes,
              backgroundColor: "#0F766E",
            },
          ],
        },
        options: {
          indexAxis: "y",
          responsive: true,
          maintainAspectRatio: false,
          scales: { x: { beginAtZero: true, ticks: { precision: 0 } } },
        },
      });
    }
  }

  // 7. Identity Evidence Distribution
  const idEvCtx = document.getElementById("chart-identity-evidence");
  if (idEvCtx) {
    const idist = payload.identity_distribution;
    if (idist.labels.length > 0) {
      new Chart(idEvCtx, {
        type: "bar",
        data: {
          labels: idist.labels,
          datasets: [
            {
              label: "Behavioral Votes",
              data: idist.counts,
              backgroundColor: idist.colors,
            },
          ],
        },
        options: {
          indexAxis: "y",
          responsive: true,
          maintainAspectRatio: false,
          scales: { x: { beginAtZero: true, ticks: { precision: 0 } } },
        },
      });
    }
  }
});
