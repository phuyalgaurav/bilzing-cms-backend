(function () {
  "use strict";

  function initializeTenantControl() {
    const form = document.querySelector("#tenantsite_form");
    if (!form) return;
    const title = document.querySelector("#content h1");
    if (title) {
      const subtitle = document.createElement("p");
      subtitle.className = "tenant-control-subtitle";
      subtitle.textContent = "One control plane for modules, public exposure, presentation, and deployment.";
      title.after(subtitle);
    }

    const colorIds = ["primary_color", "secondary_color", "accent_color", "background_color", "surface_color", "text_color", "muted_text_color", "border_color"];
    const themeKeys = [
      "brand_name", "primary_color", "secondary_color", "accent_color",
      "background_color", "surface_color", "text_color", "muted_text_color",
      "border_color", "brand_contrast_color", "danger_color", "font_family",
      "heading_font_family", "border_radius", "sidebar_position", "sidebar_style",
      "content_width", "density", "show_workspace_name", "show_breadcrumbs",
      "show_sidebar_search", "default_sidebar_collapsed", "login_message", "support_url",
    ];
    const themeJson = document.getElementById("id_admin_theme_textarea");
    const themeEditor = document.getElementById("id_admin_theme");
    const themeSource = document.getElementById("id_theme_source");

    function markThemeSource(source) {
      if (themeSource) themeSource.value = source;
    }

    function readThemeJson() {
      try {
        return JSON.parse(themeJson?.value || "{}");
      } catch (_) {
        return {};
      }
    }

    function writeVisualThemeToJson() {
      if (!themeJson) return;
      const theme = readThemeJson();
      for (const key of themeKeys) {
        const input = document.getElementById(`id_${key}`);
        if (!input) continue;
        theme[key] = input.type === "checkbox" ? input.checked : input.value;
      }
      themeJson.value = JSON.stringify(theme);
    }

    // django-json-widget writes its JSON into the hidden textarea. Capture
    // editing events from its visible editor so direct JSON edits stay the
    // authoritative source at submit time.
    themeEditor?.addEventListener("input", () => markThemeSource("json"), true);
    themeEditor?.addEventListener("change", () => markThemeSource("json"), true);
    for (const key of themeKeys) {
      document.getElementById(`id_${key}`)?.addEventListener("input", () => markThemeSource("visual"));
      document.getElementById(`id_${key}`)?.addEventListener("change", () => markThemeSource("visual"));
    }
    form.addEventListener("submit", () => {
      if (themeSource?.value !== "json") writeVisualThemeToJson();
    });
    const preview = document.createElement("aside");
    preview.className = "tenant-theme-preview";
    preview.innerHTML = '<span class="tenant-preview-logo">A</span><span><strong>Admin preview</strong><small>Workspace navigation</small></span><button type="button">Primary action</button>';
    const firstColor = document.getElementById("id_primary_color")?.closest("fieldset");
    firstColor?.querySelector("h2")?.after(preview);

    function updatePreview() {
      const value = (id, fallback) => document.getElementById(`id_${id}`)?.value || fallback;
      preview.style.setProperty("--preview-primary", value("primary_color", "#2563eb"));
      preview.style.setProperty("--preview-bg", value("background_color", "#f5f6f8"));
      preview.style.setProperty("--preview-surface", value("surface_color", "#fff"));
      preview.style.setProperty("--preview-text", value("text_color", "#171717"));
      preview.style.setProperty("--preview-muted", value("muted_text_color", "#737373"));
      preview.style.setProperty("--preview-border", value("border_color", "#e4e4e7"));
      preview.style.setProperty("--preview-radius", value("border_radius", "12px"));
      preview.querySelector("strong").textContent = value("brand_name", "Content Studio");
      preview.querySelector("small").textContent = document.getElementById("id_name")?.value || "Workspace navigation";
    }
    for (const id of [...colorIds, "border_radius", "brand_name", "name"]) {
      document.getElementById(`id_${id}`)?.addEventListener("input", updatePreview);
    }
    updatePreview();

    for (const fieldset of document.querySelectorAll("fieldset")) {
      const heading = fieldset.querySelector(":scope > h2");
      if (heading?.textContent.trim() === "Public website access") {
        fieldset.classList.add("tenant-public-access");
      }
    }

    function addCheckboxToolbar(container) {
      if (!container || container.previousElementSibling?.classList.contains("tenant-checkbox-toolbar")) return;
      const inputs = [...container.querySelectorAll('input[type="checkbox"]')];
      if (!inputs.length) return;
      const toolbar = document.createElement("div");
      toolbar.className = "tenant-checkbox-toolbar";
      const select = document.createElement("button");
      select.type = "button";
      select.textContent = "Select available";
      const clear = document.createElement("button");
      clear.type = "button";
      clear.textContent = "Clear";
      const count = document.createElement("small");
      const updateCount = () => { count.textContent = `${inputs.filter((input) => input.checked).length} selected`; };
      select.addEventListener("click", () => {
        const enabled = new Set([...document.querySelectorAll('#id_enabled_modules input:checked')].map((input) => input.value));
        for (const input of inputs) {
          const moduleKey = input.value.split("/")[0];
          input.checked = !enabled.size || !container.id.includes("modules") && !container.id.includes("public_") || enabled.has(moduleKey);
        }
        updateCount();
      });
      clear.addEventListener("click", () => { for (const input of inputs) input.checked = false; updateCount(); });
      for (const input of inputs) input.addEventListener("change", updateCount);
      toolbar.append(select, clear, count);
      container.prepend(toolbar);
      updateCount();
    }
    for (const list of document.querySelectorAll('#id_public_read_resources, #id_public_create_resources')) {
      addCheckboxToolbar(list);
    }

    initializeSidebarBuilder();
    initializeDashboardBuilder();
  }

  function initializeSidebarBuilder() {
    const source = document.getElementById("id_sidebar_navigation");
    if (!source || source.dataset.visualBuilderReady === "true") return;
    source.dataset.visualBuilderReady = "true";
    const labels = JSON.parse(source.dataset.moduleLabels || "{}");
    const defaults = JSON.parse(source.dataset.defaultNavigation || "[]");
    const defaultCategory = new Map();
    for (const category of defaults) {
      for (const key of category.items || []) defaultCategory.set(key, category.label);
    }

    const parse = () => source.value.split(/\r?\n/).map((line) => line.trim()).filter(Boolean).map((line) => {
      const separator = line.indexOf(":");
      if (separator < 0) return { label: line, items: [] };
      return {
        label: line.slice(0, separator).trim(),
        items: line.slice(separator + 1).split(",").map((item) => item.trim()).filter(Boolean),
      };
    });
    let categories = parse();

    const builder = document.createElement("section");
    builder.className = "tenant-sidebar-builder";
    builder.innerHTML = '<div class="tenant-sidebar-builder-head"><span><strong>Sidebar preview</strong><small>Categories and tools appear in this order.</small></span><button type="button" data-add-category>Add category</button></div><div class="tenant-sidebar-categories"></div>';
    source.hidden = true;
    source.setAttribute("aria-hidden", "true");
    source.before(builder);
    const categoryList = builder.querySelector(".tenant-sidebar-categories");

    function enabledKeys() {
      const selected = [...document.querySelectorAll('input[name="enabled_modules"]:checked')].map((input) => input.value);
      return new Set([...selected, "settings"]);
    }

    function reconcile() {
      const enabled = enabledKeys();
      const seen = new Set();
      for (const category of categories) {
        category.items = category.items.filter((key) => enabled.has(key) && !seen.has(key) && seen.add(key));
      }
      for (const key of enabled) {
        if (seen.has(key)) continue;
        const label = defaultCategory.get(key) || "Operations";
        let category = categories.find((item) => item.label === label);
        if (!category) {
          category = { label, items: [] };
          categories.push(category);
        }
        category.items.push(key);
        seen.add(key);
      }
      categories = categories.filter((category) => category.items.length || category.label);
    }

    function sync() {
      source.value = categories.map((category) => `${category.label.trim()}: ${category.items.join(", ")}`).join("\n");
      source.dispatchEvent(new Event("change", { bubbles: true }));
    }

    function move(list, index, direction) {
      const target = index + direction;
      if (target < 0 || target >= list.length) return;
      [list[index], list[target]] = [list[target], list[index]];
      sync();
      render();
    }

    function actionButton(label, action, disabled = false) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "tenant-icon-button";
      button.dataset.action = action;
      button.setAttribute("aria-label", label);
      button.title = label;
      button.disabled = disabled;
      return button;
    }

    function render() {
      reconcile();
      categoryList.replaceChildren();
      if (!categories.length) {
        const empty = document.createElement("p");
        empty.className = "tenant-sidebar-empty";
        empty.textContent = "No sidebar categories yet.";
        categoryList.append(empty);
      }
      categories.forEach((category, categoryIndex) => {
        const card = document.createElement("article");
        card.className = "tenant-sidebar-category";
        const header = document.createElement("header");
        const name = document.createElement("input");
        name.type = "text";
        name.value = category.label;
        name.maxLength = 60;
        name.setAttribute("aria-label", `Category ${categoryIndex + 1} name`);
        name.addEventListener("input", () => {
          category.label = name.value.replaceAll(":", " –");
          if (name.value !== category.label) name.value = category.label;
          select.setAttribute("aria-label", `Move a tool to ${category.label}`);
          sync();
        });
        const controls = document.createElement("span");
        controls.className = "tenant-sidebar-actions";
        controls.append(
          actionButton("Move category up", "category-up", categoryIndex === 0),
          actionButton("Move category down", "category-down", categoryIndex === categories.length - 1),
          actionButton("Remove category", "category-remove"),
        );
        header.append(name, controls);
        const items = document.createElement("ol");
        items.className = "tenant-sidebar-items";
        category.items.forEach((key, itemIndex) => {
          const row = document.createElement("li");
          const identity = document.createElement("span");
          identity.className = "tenant-sidebar-item-name";
          const title = document.createElement("strong");
          title.textContent = labels[key] || key.replaceAll("_", " ");
          const technical = document.createElement("small");
          technical.textContent = key;
          identity.append(title, technical);
          const itemControls = document.createElement("span");
          itemControls.className = "tenant-sidebar-actions";
          itemControls.append(
            actionButton(`Move ${title.textContent} up`, "item-up", itemIndex === 0),
            actionButton(`Move ${title.textContent} down`, "item-down", itemIndex === category.items.length - 1),
            actionButton(
              `Move ${title.textContent} to its standard category`,
              "item-reset",
              key === "settings" || defaultCategory.get(key) === category.label,
            ),
          );
          row.dataset.itemIndex = String(itemIndex);
          row.append(identity, itemControls);
          items.append(row);
        });
        const addRow = document.createElement("div");
        addRow.className = "tenant-sidebar-add-tool";
        const select = document.createElement("select");
        select.setAttribute("aria-label", `Move a tool to ${category.label}`);
        select.innerHTML = '<option value="">Move an enabled tool here…</option>';
        const movable = [...enabledKeys()].filter((key) => !category.items.includes(key));
        for (const key of movable) {
          const option = document.createElement("option");
          option.value = key;
          option.textContent = labels[key] || key.replaceAll("_", " ");
          select.append(option);
        }
        select.disabled = movable.length === 0;
        select.addEventListener("change", () => {
          if (!select.value) return;
          for (const item of categories) {
            item.items = item.items.filter((key) => key !== select.value);
          }
          category.items.push(select.value);
          sync();
          render();
        });
        addRow.append(select);
        card.append(header, items, addRow);
        card.addEventListener("click", (event) => {
          const action = event.target.closest("button")?.dataset.action;
          if (!action) return;
          const itemIndex = Number(event.target.closest("li")?.dataset.itemIndex);
          if (action === "category-up") move(categories, categoryIndex, -1);
          if (action === "category-down") move(categories, categoryIndex, 1);
          if (action === "category-remove") {
            categories.splice(categoryIndex, 1);
            reconcile();
            sync();
            render();
          }
          if (action === "item-up") move(category.items, itemIndex, -1);
          if (action === "item-down") move(category.items, itemIndex, 1);
          if (action === "item-reset") {
            const key = category.items[itemIndex];
            category.items.splice(itemIndex, 1);
            const standardLabel = defaultCategory.get(key) || "Operations";
            let standard = categories.find((item) => item.label === standardLabel);
            if (!standard) {
              standard = { label: standardLabel, items: [] };
              categories.push(standard);
            }
            standard.items.push(key);
            sync();
            render();
          }
        });
        categoryList.append(card);
      });
      sync();
    }

    builder.querySelector("[data-add-category]").addEventListener("click", () => {
      categories.push({ label: "New category", items: [] });
      sync();
      render();
      const names = builder.querySelectorAll('.tenant-sidebar-category header input');
      names[names.length - 1]?.focus();
      names[names.length - 1]?.select();
    });
    document.addEventListener("tenant:modules-changed", render);
    render();
  }

  function initializeDashboardBuilder() {
    const source = document.getElementById("id_dashboard_widgets");
    if (!source || source.dataset.visualBuilderReady === "true") return;
    source.dataset.visualBuilderReady = "true";
    const inputs = [...source.querySelectorAll('input[type="checkbox"]')];
    if (!inputs.length) return;

    const builder = document.createElement("section");
    builder.className = "tenant-dashboard-builder";
    const heading = document.createElement("div");
    heading.className = "tenant-dashboard-builder-head";
    heading.innerHTML = '<span><strong>Dashboard preview</strong><small>Choose the shared sections shown to everyone in this workspace.</small></span>';
    const controls = document.createElement("span");
    controls.className = "tenant-dashboard-actions";
    const selectAll = document.createElement("button");
    selectAll.type = "button";
    selectAll.textContent = "Show all";
    const clear = document.createElement("button");
    clear.type = "button";
    clear.textContent = "Hide all";
    controls.append(selectAll, clear);
    heading.append(controls);
    const cards = document.createElement("div");
    cards.className = "tenant-dashboard-cards";
    builder.append(heading, cards);
    source.hidden = true;
    source.setAttribute("aria-hidden", "true");
    source.before(builder);

    function labelFor(input) {
      return source.querySelector(`label[for="${input.id}"]`)?.textContent.trim()
        || input.value.replaceAll("_", " ");
    }

    function sync() {
      source.dispatchEvent(new Event("change", { bubbles: true }));
    }

    function render() {
      cards.replaceChildren();
      inputs.forEach((input) => {
        const card = document.createElement("label");
        card.className = "tenant-dashboard-card";
        card.htmlFor = `visual-${input.id}`;
        const checkbox = document.createElement("input");
        checkbox.type = "checkbox";
        checkbox.id = `visual-${input.id}`;
        checkbox.checked = input.checked;
        const copy = document.createElement("span");
        const title = document.createElement("strong");
        title.textContent = labelFor(input);
        const detail = document.createElement("small");
        detail.textContent = input.checked ? "Visible on the tenant dashboard" : "Hidden from the tenant dashboard";
        copy.append(title, detail);
        checkbox.addEventListener("change", () => {
          input.checked = checkbox.checked;
          sync();
          render();
        });
        card.append(checkbox, copy);
        cards.append(card);
      });
    }

    selectAll.addEventListener("click", () => {
      inputs.forEach((input) => { input.checked = true; });
      sync();
      render();
    });
    clear.addEventListener("click", () => {
      inputs.forEach((input) => { input.checked = false; });
      sync();
      render();
    });
    render();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", initializeTenantControl);
  else initializeTenantControl();
})();
