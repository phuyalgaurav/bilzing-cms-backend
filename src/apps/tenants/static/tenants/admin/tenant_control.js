(function () {
  "use strict";

  function initializeTenantControl() {
    const form = document.querySelector("#tenantsite_form");
    if (!form) return;
    const title = document.querySelector("#content h1");
    if (title) {
      const subtitle = document.createElement("p");
      subtitle.className = "tenant-control-subtitle";
      subtitle.textContent = "One control plane for capabilities, public exposure, staff access, presentation, and deployment.";
      title.after(subtitle);
    }

    const colorIds = ["primary_color", "secondary_color", "accent_color", "background_color", "surface_color", "text_color", "muted_text_color", "border_color"];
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
      if (heading?.textContent.trim() === "Staff role policies") {
        fieldset.classList.add("tenant-role-policies");
      }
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
    for (const list of document.querySelectorAll('[id^="id_role_"], #id_public_read_resources, #id_public_create_resources')) {
      addCheckboxToolbar(list);
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", initializeTenantControl);
  else initializeTenantControl();
})();
