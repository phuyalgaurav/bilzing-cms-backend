(function () {
  "use strict";

  function parseData(element, key, fallback) {
    try {
      return JSON.parse(element.dataset[key] || JSON.stringify(fallback));
    } catch {
      return fallback;
    }
  }

  function initializeModulePicker() {
    const presetSelect = document.getElementById("id_module_preset");
    const container = document.getElementById("id_enabled_modules");
    const checkboxes = Array.from(document.querySelectorAll('input[name="enabled_modules"]'));
    if (!presetSelect || !container || checkboxes.length === 0) return;

    const baseModules = new Set(parseData(presetSelect, "baseModules", []));
    const presets = parseData(presetSelect, "modulePresets", {});
    const presetDetails = parseData(presetSelect, "presetDetails", {});
    const descriptions = parseData(presetSelect, "moduleDescriptions", {});
    const groups = parseData(presetSelect, "moduleGroups", []);
    const optionByKey = new Map();

    const picker = document.createElement("section");
    picker.className = "tenant-module-picker";
    picker.innerHTML = [
      '<div class="tenant-preset-guide" aria-live="polite"></div>',
      '<div class="tenant-module-views" role="group" aria-label="Filter features">',
      '<button type="button" data-view="recommended" aria-pressed="true">Recommended</button>',
      '<button type="button" data-view="selected" aria-pressed="false">Selected</button>',
      '<button type="button" data-view="all" aria-pressed="false">All features</button>',
      '</div>',
      '<div class="tenant-module-toolbar">',
      '<label><span>Find a feature</span><input type="search" placeholder="Search by name or purpose"></label>',
      '<button type="button" data-action="recommended">Use recommended setup</button>',
      '<button type="button" data-action="essential">Clear optional features</button>',
      '<strong aria-live="polite"></strong>',
      "</div>",
      '<p class="tenant-module-empty" hidden>No features match this view. Try another view or search.</p>',
      '<div class="tenant-module-groups"></div>',
    ].join("");
    container.before(picker);
    container.hidden = true;
    container.setAttribute("aria-hidden", "true");

    const groupContainer = picker.querySelector(".tenant-module-groups");
    const search = picker.querySelector('input[type="search"]');
    const count = picker.querySelector(".tenant-module-toolbar strong");
    const guide = picker.querySelector(".tenant-preset-guide");
    const viewButtons = Array.from(picker.querySelectorAll("[data-view]"));
    const empty = picker.querySelector(".tenant-module-empty");
    const groupElements = [];
    let activeView = "recommended";
    let customized = false;

    for (const checkbox of checkboxes) {
      const originalLabel = checkbox.closest("label");
      const wrapper = originalLabel?.parentElement;
      if (!originalLabel || !wrapper) continue;
      const name = originalLabel.textContent.trim();
      const copy = document.createElement("span");
      copy.className = "tenant-module-copy";
      const heading = document.createElement("span");
      heading.className = "tenant-module-name";
      heading.textContent = name;
      const description = document.createElement("small");
      description.textContent = descriptions[checkbox.value] || "Adds this capability to the tenant workspace.";
      copy.append(heading, description);
      originalLabel.replaceChildren(checkbox, copy);
      originalLabel.className = "tenant-module-option";
      if (baseModules.has(checkbox.value)) {
        checkbox.checked = true;
        checkbox.disabled = true;
        originalLabel.classList.add("tenant-module-required");
        const badge = document.createElement("span");
        badge.className = "tenant-module-badge";
        badge.textContent = "Always included";
        originalLabel.append(badge);
      }
      optionByKey.set(checkbox.value, { checkbox, wrapper, name });
      checkbox.addEventListener("change", function () {
        customized = true;
        updateState();
      });
    }

    for (const group of groups) {
      const section = document.createElement("section");
      section.className = "tenant-module-group";
      section.dataset.group = group.key;
      const header = document.createElement("header");
      const title = document.createElement("div");
      const name = document.createElement("h3");
      name.textContent = group.label;
      const description = document.createElement("p");
      description.textContent = group.description;
      title.append(name, description);
      const groupCount = document.createElement("span");
      groupCount.className = "tenant-module-group-count";
      header.append(title, groupCount);
      const options = document.createElement("div");
      options.className = "tenant-module-options";
      for (const key of group.modules || []) {
        const option = optionByKey.get(key);
        if (option) options.append(option.wrapper);
      }
      section.append(header, options);
      groupContainer.append(section);
      groupElements.push({ section, groupCount, keys: group.modules || [] });
    }

    const ungrouped = [...optionByKey.keys()].filter(
      (key) => !groups.some((group) => (group.modules || []).includes(key)),
    );
    if (ungrouped.length) {
      const section = document.createElement("section");
      section.className = "tenant-module-group";
      section.innerHTML = '<header><div><h3>Other features</h3><p>Additional capabilities available on this platform.</p></div><span class="tenant-module-group-count"></span></header><div class="tenant-module-options"></div>';
      const options = section.querySelector(".tenant-module-options");
      for (const key of ungrouped) options.append(optionByKey.get(key).wrapper);
      groupContainer.append(section);
      groupElements.push({ section, groupCount: section.querySelector(".tenant-module-group-count"), keys: ungrouped });
    }

    function updateGuide() {
      const detail = presetDetails[presetSelect.value] || {};
      const label = detail.label || presetSelect.selectedOptions[0]?.textContent || "Custom setup";
      const recommended = (detail.modules || []).length;
      guide.replaceChildren();
      const eyebrow = document.createElement("span");
      eyebrow.textContent = "Recommended starting point";
      const heading = document.createElement("strong");
      heading.textContent = label;
      const description = document.createElement("p");
      description.textContent = detail.description || "Choose the exact features this tenant needs.";
      const note = document.createElement("small");
      note.textContent = `${recommended} recommended features, plus ${baseModules.size} essentials. This is a starting point; choose only the tools this site needs.`;
      guide.append(eyebrow, heading, description, note);
    }

    function updateFilters() {
      const query = search.value.trim().toLowerCase();
      const recommended = new Set([...baseModules, ...(presets[presetSelect.value] || [])]);
      let visible = 0;
      for (const [key, option] of optionByKey) {
        const matchesSearch = `${option.name} ${descriptions[key] || ""}`.toLowerCase().includes(query);
        const matchesView = Boolean(query) || activeView === "all" || (activeView === "selected" ? option.checkbox.checked : recommended.has(key));
        option.wrapper.hidden = !matchesSearch || !matchesView;
        option.wrapper.classList.toggle("tenant-module-recommended", recommended.has(key) && !baseModules.has(key));
        if (!option.wrapper.hidden) visible += 1;
      }
      for (const group of groupElements) {
        group.section.hidden = group.keys.every((key) => optionByKey.get(key)?.wrapper.hidden !== false);
      }
      empty.hidden = visible > 0;
      for (const button of viewButtons) button.setAttribute("aria-pressed", String(button.dataset.view === activeView));
    }

    function updateState() {
      const selected = checkboxes.filter((checkbox) => checkbox.checked);
      const optionalCount = selected.filter((checkbox) => !baseModules.has(checkbox.value)).length;
      count.textContent = `${optionalCount} optional + ${baseModules.size} essentials`;
      for (const { groupCount, keys } of groupElements) {
        const selectedInGroup = keys.filter((key) => optionByKey.get(key)?.checkbox.checked).length;
        groupCount.textContent = `${selectedInGroup} selected`;
      }
      updateFilters();
      document.dispatchEvent(new CustomEvent("tenant:modules-changed"));
    }

    picker.querySelector(".tenant-module-views").addEventListener("click", function (event) {
      const button = event.target.closest("[data-view]");
      if (!button) return;
      activeView = button.dataset.view;
      updateFilters();
    });

    picker.querySelector(".tenant-module-toolbar").addEventListener("click", function (event) {
      const action = event.target.closest("[data-action]")?.dataset.action;
      if (!action) return;
      if (customized && !window.confirm("Replace your current feature choices?")) return;
      const selected = new Set([...baseModules, ...(action === "recommended" ? presets[presetSelect.value] || [] : [])]);
      for (const checkbox of checkboxes) checkbox.checked = selected.has(checkbox.value);
      customized = false;
      updateState();
    });

    search.addEventListener("input", updateFilters);

    presetSelect.addEventListener("change", function () {
      if (customized && !window.confirm("Changing the site type will replace your customized feature choices. Continue?")) {
        presetSelect.value = presetSelect.dataset.previousValue;
        return;
      }
      const selected = new Set([...baseModules, ...(presets[presetSelect.value] || [])]);
      for (const checkbox of checkboxes) checkbox.checked = selected.has(checkbox.value);
      presetSelect.dataset.previousValue = presetSelect.value;
      customized = false;
      updateGuide();
      updateState();
    });

    presetSelect.dataset.previousValue = presetSelect.value;
    const initialRecommended = new Set([...baseModules, ...(presets[presetSelect.value] || [])]);
    customized = checkboxes.some((checkbox) => checkbox.checked !== initialRecommended.has(checkbox.value));
    if (customized) activeView = "selected";
    updateGuide();
    updateState();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initializeModulePicker);
  } else {
    initializeModulePicker();
  }
})();
