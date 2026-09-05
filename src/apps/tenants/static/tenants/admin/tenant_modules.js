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
      '<div class="tenant-module-toolbar">',
      '<label><span>Find a feature</span><input type="search" placeholder="Search by name or purpose"></label>',
      '<button type="button" data-action="all">Select every feature</button>',
      '<button type="button" data-action="essential">Keep essentials only</button>',
      '<strong aria-live="polite"></strong>',
      "</div>",
      '<div class="tenant-module-groups"></div>',
    ].join("");
    container.before(picker);
    container.hidden = true;
    container.setAttribute("aria-hidden", "true");

    const groupContainer = picker.querySelector(".tenant-module-groups");
    const search = picker.querySelector('input[type="search"]');
    const count = picker.querySelector(".tenant-module-toolbar strong");
    const guide = picker.querySelector(".tenant-preset-guide");
    const groupElements = [];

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
      checkbox.addEventListener("change", updateState);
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
      note.textContent = `${recommended} recommended features, plus ${baseModules.size} essentials. Changing this choice resets the feature list below; you can then customize it.`;
      guide.append(eyebrow, heading, description, note);
    }

    function updateState() {
      const selected = checkboxes.filter((checkbox) => checkbox.checked);
      const optionalCount = selected.filter((checkbox) => !baseModules.has(checkbox.value)).length;
      count.textContent = `${optionalCount} optional + ${baseModules.size} essentials`;
      for (const { groupCount, keys } of groupElements) {
        const selectedInGroup = keys.filter((key) => optionByKey.get(key)?.checkbox.checked).length;
        groupCount.textContent = `${selectedInGroup} selected`;
      }
      document.dispatchEvent(new CustomEvent("tenant:modules-changed"));
    }

    picker.querySelector(".tenant-module-toolbar").addEventListener("click", function (event) {
      const action = event.target?.dataset?.action;
      if (!action) return;
      for (const checkbox of checkboxes) checkbox.checked = action === "all" || baseModules.has(checkbox.value);
      updateState();
    });

    search.addEventListener("input", function () {
      const query = search.value.trim().toLowerCase();
      for (const [key, option] of optionByKey) {
        const haystack = `${option.name} ${descriptions[key] || ""}`.toLowerCase();
        option.wrapper.hidden = Boolean(query) && !haystack.includes(query);
      }
      for (const group of groupElements) {
        group.section.hidden = group.keys.every((key) => optionByKey.get(key)?.wrapper.hidden);
      }
    });

    presetSelect.addEventListener("change", function () {
      const selected = new Set([...baseModules, ...(presets[presetSelect.value] || [])]);
      for (const checkbox of checkboxes) checkbox.checked = selected.has(checkbox.value);
      updateGuide();
      updateState();
    });

    updateGuide();
    updateState();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initializeModulePicker);
  } else {
    initializeModulePicker();
  }
})();
