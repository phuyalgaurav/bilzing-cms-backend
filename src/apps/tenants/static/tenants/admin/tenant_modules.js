(function () {
  "use strict";

  function initializeModulePicker() {
    const presetSelect = document.getElementById("id_module_preset");
    const checkboxes = Array.from(
      document.querySelectorAll('input[name="enabled_modules"]'),
    );
    if (!presetSelect || checkboxes.length === 0) return;

    const baseModules = new Set(
      JSON.parse(presetSelect.dataset.baseModules || "[]"),
    );
    const presets = JSON.parse(presetSelect.dataset.modulePresets || "{}");

    for (const checkbox of checkboxes) {
      if (baseModules.has(checkbox.value)) {
        checkbox.checked = true;
        checkbox.disabled = true;
        checkbox.closest("label")?.classList.add("tenant-module-required");
      }
    }

    presetSelect.addEventListener("change", function () {
      const selected = new Set([
        ...baseModules,
        ...(presets[presetSelect.value] || []),
      ]);
      for (const checkbox of checkboxes) {
        checkbox.checked = selected.has(checkbox.value);
      }
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initializeModulePicker);
  } else {
    initializeModulePicker();
  }
})();
