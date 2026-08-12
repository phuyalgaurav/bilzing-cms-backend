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
    const list = checkboxes[0].closest("div");
    const toolbar = document.createElement("div");
    toolbar.className = "tenant-module-toolbar";
    toolbar.innerHTML = '<input type="search" placeholder="Find a capability" aria-label="Find a capability"><button type="button" data-action="all">Enable all</button><button type="button" data-action="optional">Clear optional</button><strong aria-live="polite"></strong>';
    list?.parentElement?.insertBefore(toolbar, list);
    const search = toolbar.querySelector("input");
    const count = toolbar.querySelector("strong");

    function updateCount() {
      const enabled = checkboxes.filter((checkbox) => checkbox.checked).length;
      count.textContent = `${enabled} of ${checkboxes.length} enabled`;
      document.dispatchEvent(new CustomEvent("tenant:modules-changed"));
    }

    for (const checkbox of checkboxes) {
      if (baseModules.has(checkbox.value)) {
        checkbox.checked = true;
        checkbox.disabled = true;
        checkbox.closest("label")?.classList.add("tenant-module-required");
      }
      checkbox.closest("label")?.classList.add("tenant-module-option");
      checkbox.addEventListener("change", updateCount);
    }

    toolbar.addEventListener("click", function (event) {
      const action = event.target?.dataset?.action;
      if (!action) return;
      for (const checkbox of checkboxes) {
        checkbox.checked = action === "all" || baseModules.has(checkbox.value);
      }
      updateCount();
    });
    search?.addEventListener("input", function () {
      const query = search.value.trim().toLowerCase();
      for (const checkbox of checkboxes) {
        const label = checkbox.closest("label");
        if (label) label.hidden = Boolean(query) && !label.textContent.toLowerCase().includes(query);
      }
    });

    presetSelect.addEventListener("change", function () {
      const selected = new Set([
        ...baseModules,
        ...(presets[presetSelect.value] || []),
      ]);
      for (const checkbox of checkboxes) {
        checkbox.checked = selected.has(checkbox.value);
      }
      updateCount();
    });
    updateCount();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initializeModulePicker);
  } else {
    initializeModulePicker();
  }
})();
