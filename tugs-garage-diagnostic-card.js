const READING_COLORS = {
  power: "#4CAF50", current: "#4A90E2", voltage: "#E040FB", power_factor: "#FFB300",
  energy: "#FF9800", temperature: "#E53935", humidity: "#00BCD4", water_level: "#2196F3",
  pressure: "#26A69A", flow: "#03A9F4", runtime: "#9E9E9E", cycles: "#FFFFFF",
  alarm: "#F44336", fault: "#F44336", target: "#FFFFFF", baseline: "#9E9E9E",
};
const ENTITY_ID = /^[a-z0-9_]+\.[a-z0-9_]+$/;
const MISSING = new Set(["unknown", "unavailable", ""]);
const DAY = 86400000;
const REFRESH = 300000;
const RULE_FIELDS = ["warning_low", "warning_high", "fault_low", "fault_high"];

function text(value) {
  return String(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;");
}

function numeric(value) {
  const candidate = typeof value === "number" || typeof value === "string" && value.trim()
    ? Number(value) : NaN;
  return Number.isFinite(candidate) ? candidate : null;
}

function isObject(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function validate(config) {
  if (!isObject(config)) throw new Error("Provide a card configuration.");
  const check = (okay, field, help) => {
    if (!okay) throw new Error(`${field}: ${help}.`);
  };
  for (const key of ["title", "icon", "background", "text_color", "secondary_text_color"]) {
    check(config[key] === undefined || typeof config[key] === "string", key, "enter text");
  }
  for (const [key, property] of [
    ["background", "background-color"], ["text_color", "color"], ["secondary_text_color", "color"],
  ]) {
    check(!config[key] || CSS.supports(property, config[key]), key, "enter a valid CSS value");
  }
  check(config.show_graphs === undefined || typeof config.show_graphs === "boolean", "show_graphs", "use true or false");
  check(config.status_entity === undefined || config.status_entity === "" || typeof config.status_entity === "string" && ENTITY_ID.test(config.status_entity),
    "status_entity", "enter a Home Assistant entity ID");
  if (config.status_entities !== undefined) {
    check(Array.isArray(config.status_entities) && config.status_entities.every(id => typeof id === "string" && ENTITY_ID.test(id)),
      "status_entities", "provide a list of Home Assistant entity IDs");
  }
  if (config.sensors !== undefined) {
    check(Array.isArray(config.sensors), "sensors", "provide a list of sensor rows");
    config.sensors.forEach((row, index) => {
      const field = `sensors[${index}]`;
      check(isObject(row) && typeof row.entity === "string" && ENTITY_ID.test(row.entity), field, "choose a valid entity ID");
      for (const key of ["name", "key", "unit", "color"]) {
        check(row[key] == null || typeof row[key] === "string", `${field}.${key}`, "enter text");
      }
      check(!row.color || CSS.supports("color", row.color), `${field}.color`, "enter a valid CSS color");
      const decimals = numeric(row.decimals);
      check(row.decimals == null || Number.isInteger(decimals) && decimals >= 0 && decimals <= 100,
        `${field}.decimals`, "enter a whole number from 0 to 100");
      check(row.show_graph === undefined || typeof row.show_graph === "boolean", `${field}.show_graph`, "use true or false");
    });
  }
  if (config.status_rules !== undefined) {
    check(Array.isArray(config.status_rules), "status_rules", "provide a list of threshold rules");
    config.status_rules.forEach((rule, index) => {
      const field = `status_rules[${index}]`;
      check(isObject(rule) && typeof rule.key === "string" && rule.key.trim(), field, "name a sensor key");
      for (const key of RULE_FIELDS) {
        check(rule[key] === undefined || numeric(rule[key]) !== null, `${field}.${key}`, "enter a finite threshold");
      }
    });
  }
}

function readValue(state, id) {
  const value = state?.state;
  if (typeof value !== "string" || MISSING.has(value.trim())) return null;
  if (id.startsWith("binary_sensor.")) {
    return value === "on" ? 1 : value === "off" ? 0 : null;
  }
  return numeric(value);
}

function statusLabel(value) {
  return {
    normal: "Normal", warning: "Warning", fault: "Fault", critical: "Critical",
    learning: "Learning", monitoring_unavailable: "Monitoring unavailable",
    unknown: "Unavailable", unavailable: "Unavailable", on: "On", off: "Off",
  }[value] ?? String(value);
}

class TugsGarageDiagnosticCard extends HTMLElement {
  static getConfigElement() {
    return document.createElement("tugs-garage-diagnostic-editor");
  }

  static getStubConfig() {
    return { sensors: [] };
  }

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.history = new Map();
    this.historyRequest = null;
  }

  setConfig(config) {
    validate(config);
    this.config = config;
    this.render();
    this.refreshHistory();
  }

  set hass(hass) {
    this._hass = hass;
    this.render();
    this.refreshHistory();
  }

  rows() {
    return this.config.sensors ?? [];
  }

  getSensorColor(row) {
    return row.color || (Object.hasOwn(READING_COLORS, row.key) ? READING_COLORS[row.key] : "");
  }

  localStatus() {
    let result = "normal";
    for (const rule of this.config.status_rules ?? []) {
      const row = this.rows().find(item => item.key === rule.key);
      if (!row) continue;
      const value = readValue(this._hass.states[row.entity], row.entity);
      if (value === null) continue;
      if (value < (rule.fault_low ?? -Infinity) || value > (rule.fault_high ?? Infinity)) return "fault";
      if (value < (rule.warning_low ?? -Infinity) || value > (rule.warning_high ?? Infinity)) result = "warning";
    }
    return result;
  }

  badges() {
    const ids = [...new Set([this.config.status_entity, ...(this.config.status_entities ?? [])].filter(Boolean))];
    const status = ids.length ? ids.map(id => {
      const item = this._hass.states[id];
      const name = item?.attributes?.friendly_name ?? id;
      return [item?.state ?? "unavailable", ids.length > 1 ? name : ""];
    }) : [];
    if (this.rows().length) {
      const online = this.rows().filter(row => readValue(this._hass.states[row.entity], row.entity) !== null).length;
      if (!ids.length && online) status.push([this.localStatus(), ""]);
      status.push([online === this.rows().length ? "online" : online ? "partial" : "offline", ""]);
    }
    return status.map(([state, name]) => {
      const tone = ["critical", "fault", "offline"].includes(state) ? "critical"
        : ["warning", "learning", "partial", "unavailable", "unknown", "monitoring_unavailable"].includes(state) ? "warning" : "normal";
      const label = { online: "Online", partial: "Some readings unavailable", offline: "Offline" }[state] ?? statusLabel(state);
      return `<span class="badge ${tone}">${name ? `${text(name)} · ` : ""}${text(label)}</span>`;
    }).join("");
  }

  showsGraph(row) {
    return row.show_graph ?? this.config.show_graphs ?? false;
  }

  render() {
    if (!this.config || !this._hass) return;
    const title = this.config.title || "Tug's Garage Diagnostic Card";
    const badges = this.badges();
    const rows = this.rows();
    this.shadowRoot.innerHTML = `
      <style>
        :host { display:block; }
        ha-card { color:var(--primary-text-color); }
        .content { padding:0 16px 12px; }
        .heading { display:flex; align-items:center; gap:10px; padding:16px 16px 12px;
          font-size:var(--ha-font-size-xl, 1.25rem); font-weight:var(--ha-font-weight-medium, 500); overflow-wrap:anywhere; }
        .badges { display:flex; flex-wrap:wrap; gap:6px; padding-bottom:8px; }
        .badge { display:inline-block; padding:3px 9px; border:1px solid var(--divider-color);
          border-radius:var(--ha-border-radius-lg, 12px); color:var(--primary-text-color);
          font-size:var(--ha-font-size-s, .875rem); overflow-wrap:anywhere; }
        .badge.warning { border-color:var(--warning-color, #FFB300); }
        .badge.critical { border-color:var(--error-color, #F44336); }
        .reading { display:grid; grid-template-columns:minmax(0, 1fr) minmax(0, auto); gap:10px;
          padding:10px 0; border-top:1px solid var(--divider-color); align-items:start; }
        .name, .history-status, .empty { color:var(--tugs-secondary, var(--secondary-text-color)); overflow-wrap:anywhere; }
        .value { text-align:end; font-variant-numeric:tabular-nums; overflow-wrap:anywhere;
          font-weight:var(--ha-font-weight-medium, 500); }
        .value.colored { color:color-mix(in srgb, var(--primary-text-color) 75%, var(--reading-color)); }
        .marker { display:inline-block; width:8px; height:8px; border-radius:50%;
          background:var(--reading-color); border:1px solid var(--divider-color); margin-inline-start:5px; }
        .trend { color:var(--reading-color, var(--primary-color)); display:block; margin-inline-start:auto; width: min(120px, 100%); height:27px; }
        .history-status { font-size:var(--ha-font-size-xs, .75rem); font-weight:normal; }
      </style>
      <ha-card aria-label="${text(title)}">
        <div class="heading">${this.config.icon ? `<ha-icon icon="${text(this.config.icon)}"></ha-icon>` : ""}<span>${text(title)}</span></div>
        <div class="content">
          ${badges ? `<div class="badges">${badges}</div>` : ""}
          ${rows.map(row => this.renderRow(row)).join("")}
          ${!rows.length && !badges ? '<div class="empty">Choose an entity in the card editor.</div>' : ""}
        </div>
      </ha-card>`;
    const card = this.shadowRoot.querySelector("ha-card");
    if (this.config.background) card.style.backgroundColor = this.config.background;
    if (this.config.text_color) card.style.setProperty("--primary-text-color", this.config.text_color);
    if (this.config.secondary_text_color) card.style.setProperty("--tugs-secondary", this.config.secondary_text_color);
    this.shadowRoot.querySelectorAll(".reading").forEach((node, index) => {
      const color = this.getSensorColor(rows[index]);
      if (color) node.style.setProperty("--reading-color", color);
    });
  }

  renderRow(row) {
    const entity = this._hass.states[row.entity];
    const value = readValue(entity, row.entity);
    const binary = row.entity.startsWith("binary_sensor.");
    const unit = row.unit ?? entity?.attributes?.unit_of_measurement ?? "";
    const label = row.name || entity?.attributes?.friendly_name || row.entity;
    const display = value === null ? "Unavailable" : binary ? (value ? "On" : "Off")
      : `${value.toFixed(Number(row.decimals ?? 2))}${unit ? ` ${unit}` : ""}`;
    const colored = Boolean(this.getSensorColor(row));
    return `<div class="reading">
      <div class="name">${text(label)}</div>
      <div class="value${colored ? " colored" : ""}">${text(display)}
      ${colored ? '<span class="marker" aria-hidden="true"></span>' : ""}
      ${this.showsGraph(row) ? this.sparkline(row, binary) : ""}</div>
    </div>`;
  }

  async refreshHistory() {
    if (!this.config || !this._hass?.callApi) return;
    const entities = [...new Set(this.rows().filter(row => this.showsGraph(row)).map(row => row.entity))].sort();
    const key = entities.join(",");
    if (!key) {
      this.historyRequest = null;
      this.history.clear();
      return;
    }
    const now = Date.now();
    if (this.historyRequest?.key === key && now - this.historyRequest.time < REFRESH) return;
    const request = { key, time: now };
    this.historyRequest = request;
    const since = new Date(now - DAY).toISOString();
    let result;
    try {
      result = await this._hass.callApi("GET",
        `history/period/${since}?filter_entity_id=${encodeURIComponent(key)}&no_attributes`);
    } catch {
      result = [];
    }
    if (this.historyRequest !== request) return;
    if (!Array.isArray(result)) result = [];
    this.history = new Map(result.filter(series => series?.[0]?.entity_id).map(series => [
      series[0].entity_id, { since: now - DAY, series },
    ]));
    this.render();
  }

  sparkline(row, binary) {
    const history = this.history.get(row.entity);
    if (!history) return '<div class="history-status">No 24-hour history</div>';
    const points = history.series.map(item => [
      Date.parse(item.last_changed ?? item.last_updated), readValue(item, row.entity),
    ]).filter(([time]) => Number.isFinite(time));
    const values = points.map(([, value]) => value).filter(value => value !== null);
    if (!values.length || !binary && values.length < 2) return '<div class="history-status">Insufficient 24-hour history</div>';
    let low = binary ? 0 : Infinity;
    let high = binary ? 1 : -Infinity;
    for (const value of values) {
      low = Math.min(low, value);
      high = Math.max(high, value);
    }
    const x = time => Math.max(0, Math.min(240, 240 * (time - history.since) / DAY)).toFixed(2);
    const y = value => (high === low ? 20 : 38 - 36 * (value - low) / (high - low)).toFixed(2);
    let path = "";
    let previous = null;
    for (const [time, value] of points) {
      if (value === null) {
        if (binary && previous !== null) path += ` H${x(time)}`;
        previous = null;
        continue;
      }
      path += previous === null ? ` M${x(time)},${y(value)}`
        : binary ? ` H${x(time)} V${y(value)}` : ` L${x(time)},${y(value)}`;
      previous = value;
    }
    if (binary && previous !== null) path += " H240";
    return `<svg class="trend" role="img" aria-label="24-hour ${binary ? "binary state" : "independently scaled"} trend"
      viewBox="0 0 240 40"><path fill="none" stroke="currentColor" stroke-width="2" d="${path}"></path></svg>`;
  }

  getCardSize() {
    return Math.max(1, (this.config?.sensors?.length ?? 0) + 1);
  }
}

const field = (name, label, selector) => ({ name, label, selector });
const textField = (name, label) => field(name, label, { text: {} });
const entityField = (name, label, multiple = false) => field(name, label, {
  entity: { filter: [{ domain: ["sensor", "binary_sensor"] }], multiple },
});
const numberField = (name, label, min, max, step) => field(name, label, {
  number: { min, max, step, mode: "box" },
});
const same = (left, right) => JSON.stringify(left) === JSON.stringify(right);

class TugsGarageDiagnosticEditor extends HTMLElement {
  set hass(hass) {
    this._hass = hass;
    if (!this.childElementCount) this.render();
    this.querySelectorAll("ha-form").forEach(form => { form.hass = hass; });
  }

  setConfig(config) {
    if (same(config, this.lastPublished)) return;
    this.config = { ...config, sensors: [...(config.sensors ?? [])], status_rules: [...(config.status_rules ?? [])] };
    this.render();
  }

  publish() {
    const config = {
      ...this.config,
      sensors: this.config.sensors.filter(row => row.entity),
      status_rules: this.config.status_rules.filter(rule => rule.key),
    };
    try {
      validate(config);
      this.error.textContent = "";
    } catch (error) {
      this.error.textContent = error.message;
      return;
    }
    this.lastPublished = config;
    this.dispatchEvent(new CustomEvent("config-changed", {
      detail: { config }, bubbles: true, composed: true,
    }));
  }

  addForm(parent, schema, data, onChange) {
    const form = document.createElement("ha-form");
    form.hass = this._hass;
    form.schema = schema;
    form.data = data;
    form.computeLabel = entry => entry.label;
    form.addEventListener("value-changed", event => {
      event.stopPropagation();
      form.data = event.detail.value;
      onChange(form.data);
    });
    parent.append(form);
    return form;
  }

  updateFields(existing, values, schema) {
    const updated = { ...existing };
    for (const { name } of schema) {
      if (values[name] !== undefined && values[name] !== null && values[name] !== "") {
        updated[name] = values[name];
      } else {
        delete updated[name];
      }
    }
    return updated;
  }

  render() {
    if (!this.config || !this._hass) return;
    this.replaceChildren();
    const style = document.createElement("style");
    style.textContent = `
      tugs-garage-diagnostic-editor section { margin-block:14px; padding-block:10px; border-top:1px solid var(--divider-color); }
      tugs-garage-diagnostic-editor button { margin:5px 6px 3px 0; font:inherit; }
      tugs-garage-diagnostic-editor h3 { font-size:1rem; margin-block:0 8px; }
      tugs-garage-diagnostic-editor input[type=color] { vertical-align:middle; margin-inline:8px; }
      tugs-garage-diagnostic-editor .tugs-input-error { color:var(--error-color); }
    `;
    this.append(style);
    this.error = document.createElement("div");
    this.error.className = "tugs-input-error";
    this.error.setAttribute("role", "alert");
    this.append(this.error);
    const general = [
      textField("title", "Equipment name"),
      field("icon", "Equipment icon", { icon: {} }),
      entityField("status_entity", "Primary diagnostic status"),
      entityField("status_entities", "Additional diagnostic status entities", true),
      field("show_graphs", "Show trends by default", { boolean: {} }),
      textField("background", "Background override (optional)"),
      textField("text_color", "Primary text color override (optional)"),
      textField("secondary_text_color", "Secondary text color override (optional)"),
    ];
    this.addForm(this, general, this.config, values => {
      this.config = this.updateFields(this.config, values, general);
      this.publish();
    });
    this.config.sensors.forEach((row, index) => this.addSensorEditor(row, index));
    this.addButton(this, "Add entity", () => {
      this.config.sensors.push({});
      this.render();
    });
    this.config.status_rules.forEach((rule, index) => this.addRuleEditor(rule, index));
    this.addButton(this, "Add local threshold rule", () => {
      this.config.status_rules.push({});
      this.render();
    });
  }

  section(title) {
    const section = document.createElement("section");
    const heading = document.createElement("h3");
    heading.textContent = title;
    section.append(heading);
    this.append(section);
    return section;
  }

  addSensorEditor(row, index) {
    const section = this.section(row.name || `Entity ${index + 1}`);
    const trendOptions = [
      { value: "inherit", label: "Use card setting" },
      { value: "yes", label: "Show trend" },
      { value: "no", label: "Hide trend" },
    ];
    const schema = [
      entityField("entity", "Entity"),
      textField("name", "Display label"),
      field("key", "Reading role or threshold key", { select: {
        options: Object.keys(READING_COLORS).map(value => ({
          value, label: value.replaceAll("_", " ").replace(/^./, first => first.toUpperCase()),
        })),
        custom_value: true,
      } }),
      textField("unit", "Unit override"),
      numberField("decimals", "Decimal places", 0, 100, 1),
      textField("color", "Reading and graph color"),
      field("trend_choice", "Trend", { select: { options: trendOptions } }),
    ];
    const form = this.addForm(section, schema, {
      ...row, trend_choice: row.show_graph === undefined ? "inherit" : row.show_graph ? "yes" : "no",
    }, values => {
      const updated = this.updateFields(this.config.sensors[index], values, schema);
      if (values.trend_choice === "yes" || values.trend_choice === "no") updated.show_graph = values.trend_choice === "yes";
      else delete updated.show_graph;
      delete updated.trend_choice;
      if (values.unit === "") updated.unit = "";
      this.config.sensors[index] = updated;
      this.publish();
    });
    const palette = document.createElement("label");
    palette.textContent = "Pick a color";
    const picker = document.createElement("input");
    picker.type = "color";
    const color = row.color || READING_COLORS[row.key] || "#808080";
    if (/^#[a-f0-9]{6}$/i.test(color)) picker.value = color;
    picker.addEventListener("change", () => {
      this.config.sensors[index] = { ...this.config.sensors[index], color: picker.value };
      form.data = { ...form.data, ...this.config.sensors[index] };
      this.publish();
    });
    palette.append(picker);
    section.append(palette);
    this.addButton(section, "Move up", () => this.moveSensor(index, -1), index === 0);
    this.addButton(section, "Move down", () => this.moveSensor(index, 1), index === this.config.sensors.length - 1);
    this.addButton(section, "Remove entity", () => {
      this.config.sensors.splice(index, 1);
      this.render();
      this.publish();
    });
  }

  moveSensor(index, offset) {
    const rows = this.config.sensors;
    [rows[index], rows[index + offset]] = [rows[index + offset], rows[index]];
    this.render();
    this.publish();
  }

  addRuleEditor(rule, index) {
    const section = this.section(`Local threshold rule ${index + 1}`);
    const schema = [textField("key", "Sensor key"),
      ...RULE_FIELDS.map(key => field(key, key.replace("_", " "), { number: { mode: "box", step: "any" } }))];
    this.addForm(section, schema, rule, values => {
      this.config.status_rules[index] = this.updateFields(this.config.status_rules[index], values, schema);
      this.publish();
    });
    this.addButton(section, "Remove rule", () => {
      this.config.status_rules.splice(index, 1);
      this.render();
      this.publish();
    });
  }

  addButton(parent, label, action, disabled = false) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = label;
    button.disabled = disabled;
    button.addEventListener("click", action);
    parent.append(button);
  }
}

if (!customElements.get("tugs-garage-diagnostic-card")) {
  customElements.define("tugs-garage-diagnostic-card", TugsGarageDiagnosticCard);
}
if (!customElements.get("tugs-garage-diagnostic-editor")) {
  customElements.define("tugs-garage-diagnostic-editor", TugsGarageDiagnosticEditor);
}
window.customCards = window.customCards || [];
if (!window.customCards.some(card => card.type === "tugs-garage-diagnostic-card")) {
  window.customCards.push({
    type: "tugs-garage-diagnostic-card",
    name: "Tug's Garage Diagnostic Card",
    description: "Equipment condition, sensor readings and trends",
    preview: false,
  });
}
