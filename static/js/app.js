(function () {
  "use strict";

  const ready = (fn) => {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", fn);
    } else {
      fn();
    }
  };

  function parseConfig(id) {
    const el = document.getElementById(id);
    if (!el) return null;
    try {
      return JSON.parse(el.textContent);
    } catch (err) {
      return null;
    }
  }

  function setupEntryForm() {
    const config = parseConfig("movement-config");
    if (!config) return;

    const movementSelect = document.getElementById("id_movement");
    const unitSelect = document.getElementById("id_unit");
    const resultInput = document.getElementById("id_result_value");
    const repsSelect = document.getElementById("id_repetitions");
    const repsField = document.getElementById("reps-field");
    const unbrokenField = document.getElementById("unbroken-field");
    const unbrokenInput = document.getElementById("id_is_unbroken");
    const hint = document.getElementById("movement-hint");
    const metricPreview = document.getElementById("metric-preview");
    const resultLabel = document.getElementById("result-label");
    const unitField = document.getElementById("unit-field");

    if (!movementSelect || !unitSelect || !resultInput) return;

    const byId = new Map(config.map((item) => [String(item.id), item]));
    let previousMovementId = movementSelect.value;

    function selectedMovement() {
      return byId.get(String(movementSelect.value)) || null;
    }

    function buildUnitOptions(movement, preserveValue) {
      if (!movement) return;
      const current = preserveValue ? unitSelect.value : null;
      unitSelect.innerHTML = "";
      movement.units.forEach((unit) => {
        const option = document.createElement("option");
        option.value = unit.value;
        option.textContent = unit.label;
        unitSelect.appendChild(option);
      });
      const valid = movement.units.some((unit) => unit.value === current);
      unitSelect.value = valid ? current : movement.defaultUnit;
      unitSelect.disabled = movement.units.length <= 1;
    }

    function setResultPlaceholder(movement) {
      if (!movement) return;
      const placeholders = {
        LOAD: "Ej. 225",
        REPS: "Ej. 100",
        TIME: "Ej. 90",
        DISTANCE: "Ej. 5",
        ROUNDS: "Ej. 12",
        CALORIES: "Ej. 80",
      };
      resultInput.placeholder = placeholders[movement.measurementType] || "Resultado";
      if (resultLabel) {
        const labels = {
          LOAD: "Peso",
          REPS: "Repeticiones",
          TIME: "Tiempo",
          DISTANCE: "Distancia",
          ROUNDS: "Rondas",
          CALORIES: "Calorías",
        };
        resultLabel.textContent = labels[movement.measurementType] || "Resultado";
      }
    }

    function updateMetricPreview() {
      if (!metricPreview) return;
      const movement = selectedMovement();
      if (!movement) {
        metricPreview.textContent = "";
        return;
      }
      if (movement.measurementType === "LOAD") {
        const reps = repsSelect ? repsSelect.value || "1" : "1";
        metricPreview.textContent = `Se compara como ${reps}RM`;
      } else if (movement.measurementType === "REPS") {
        metricPreview.textContent = unbrokenInput && unbrokenInput.checked
          ? "Se compara como serie sin interrupción"
          : "Se compara como total con cortes";
      } else if (movement.measurementType === "TIME") {
        metricPreview.textContent = "Menos tiempo es mejor";
      } else {
        metricPreview.textContent = "Más es mejor";
      }
    }

    function applyMovement(movement, preserveValues) {
      if (!movement) return;
      const type = movement.measurementType;
      buildUnitOptions(movement, preserveValues);
      setResultPlaceholder(movement);
      if (hint) hint.textContent = movement.hint || "";

      if (repsField) repsField.classList.toggle("d-none", type !== "LOAD");
      if (unbrokenField) unbrokenField.classList.toggle("d-none", type !== "REPS");
      if (unitField) unitField.classList.toggle("d-none", type === "REPS" || type === "ROUNDS");
      if (unitSelect) unitSelect.classList.toggle("d-none", type === "REPS" || type === "ROUNDS");

      if (type === "REPS" && unbrokenInput && !preserveValues) {
        unbrokenInput.checked = false;
      }
      updateMetricPreview();
    }

    const initialMovement = selectedMovement();
    if (initialMovement) {
      applyMovement(initialMovement, true);
    }

    movementSelect.addEventListener("change", function () {
      const movement = selectedMovement();
      if (!movement || String(movement.id) === String(previousMovementId)) return;
      previousMovementId = movement.id;
      if (repsSelect && movement.measurementType === "LOAD") {
        repsSelect.value = "1";
      }
      if (unbrokenInput) unbrokenInput.checked = false;
      applyMovement(movement, false);
    });

    if (repsSelect) repsSelect.addEventListener("change", updateMetricPreview);
    if (unbrokenInput) unbrokenInput.addEventListener("change", updateMetricPreview);
  }

  function setupChart() {
    const canvas = document.getElementById("progressChart");
    const data = parseConfig("chart-data");
    if (!canvas || !data || !window.Chart) return;

    const ctx = canvas.getContext("2d");
    const gradient = ctx.createLinearGradient(0, 0, 0, canvas.parentElement.clientHeight || 320);
    gradient.addColorStop(0, "rgba(184, 230, 0, 0.30)");
    gradient.addColorStop(1, "rgba(184, 230, 0, 0.00)");

    new window.Chart(ctx, {
      type: "line",
      data: {
        labels: data.labels,
        datasets: [
          {
            label: `${data.movement} · ${data.metric}`,
            data: data.values,
            borderColor: "#111510",
            backgroundColor: gradient,
            borderWidth: 3,
            pointBackgroundColor: "#d8ff46",
            pointBorderColor: "#111510",
            pointBorderWidth: 2,
            pointRadius: 5,
            pointHoverRadius: 7,
            tension: 0.28,
            fill: true,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { intersect: false, mode: "index" },
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: "#111510",
            titleColor: "#ffffff",
            bodyColor: "#d8ff46",
            padding: 12,
            cornerRadius: 10,
            displayColors: false,
            callbacks: {
              label: function (context) {
                const value = context.parsed.y;
                const formatted = Number.isInteger(value) ? value : value.toFixed(1);
                return `${formatted} ${data.unit}`;
              },
            },
          },
        },
        scales: {
          x: {
            grid: { display: false },
            ticks: { color: "#687065", font: { size: 10, weight: "600" }, maxRotation: 0 },
            border: { display: false },
          },
          y: {
            beginAtZero: false,
            grid: { color: "rgba(17, 21, 16, 0.08)" },
            ticks: {
              color: "#687065",
              font: { size: 10, weight: "600" },
              callback: function (value) {
                return `${value} ${data.unit}`;
              },
            },
            border: { display: false },
          },
        },
      },
    });
  }

  function setupConfirmations() {
    document.querySelectorAll("form[data-confirm]").forEach((form) => {
      form.addEventListener("submit", function (event) {
        const message = form.dataset.confirm || "¿Seguro que quieres continuar?";
        if (!window.confirm(message)) {
          event.preventDefault();
        }
      });
    });
  }

  function setupAutoSubmit() {
    document.querySelectorAll("[data-auto-submit]").forEach((field) => {
      field.addEventListener("change", function () {
        const form = field.closest("form");
        if (form) form.submit();
      });
    });
  }

  function setupCopyButtons() {
    document.querySelectorAll("[data-copy-target]").forEach((button) => {
      button.addEventListener("click", async function () {
        const target = document.querySelector(button.dataset.copyTarget);
        if (!target) return;
        const value = target.value || target.textContent.trim();
        const original = button.innerHTML;
        try {
          await navigator.clipboard.writeText(value);
          button.innerHTML = '<i class="bi bi-check2"></i> Copiado';
        } catch (err) {
          target.select && target.select();
          document.execCommand("copy");
          button.innerHTML = '<i class="bi bi-check2"></i> Copiado';
        }
        window.setTimeout(() => {
          button.innerHTML = original;
        }, 1800);
      });
    });
  }

  function setupMessageClose() {
    document.querySelectorAll("[data-dismiss-message]").forEach((button) => {
      button.addEventListener("click", function () {
        const message = button.closest(".alert-prt");
        if (message) message.remove();
      });
    });
  }

  ready(function () {
    setupEntryForm();
    setupChart();
    setupConfirmations();
    setupAutoSubmit();
    setupCopyButtons();
    setupMessageClose();
  });
})();
