class TugsGarageDiagnosticCard extends HTMLElement {
  static getConfigElement() {
    return document.createElement("tugs-garage-diagnostic-editor");
  }

  static getStubConfig() {
    return { sensors: [] };
  }

  setConfig(config) {
    this.config = {
      status_entity: config.status_entity,
      show_graphs: config.show_graphs,
      title: config.title || "Tug's Garage Diagnostic Card",
      status_rules: Array.isArray(config.status_rules) ? config.status_rules : [],
      sensors: Array.isArray(config.sensors) ? config.sensors : [],
    };


  }

  set hass(hass) {
    this._hass = hass;
    this.render();
    this.refreshHistory();
  }

  formatSensorValue(value, decimals = 2) {
    const num = typeof value === "number" || (typeof value === "string" && value.trim())
      ? Number(value) : NaN;
    if (!Number.isFinite(num)) return "--";
    const precision = Number(decimals);
    return num.toFixed(Number.isInteger(precision) && precision >= 0 && precision <= 100 ? precision : 2);
  }

  isGoodState(state) {
    return (
      state !== undefined &&
      state !== null &&
      state !== "" &&
      state !== "unknown" &&
      state !== "unavailable"
    );
  }

  getAutomaticDeviceStatus() {
    const sensors = this.config.sensors || [];
    const totalSensors = sensors.length;

    const goodSensors = sensors.filter((sensor) => {
      const stateObj = this._hass.states[sensor.entity];
      return stateObj && this.isGoodState(stateObj.state);
    }).length;

    if (goodSensors === totalSensors) return "online";
    if (goodSensors === 0) return "offline";
    return "unknown";
  }

  getAutomaticSystemStatus() {
    const rules = this.config.status_rules || [];
    let status = "normal";

    rules.forEach((rule) => {
      const sensor = this.config.sensors.find((s) => s.key === rule.key);
      if (!sensor) return;

      const stateObj = this._hass.states[sensor.entity];
      if (!this.isGoodState(stateObj?.state) || !String(stateObj.state).trim()) return;
      const value = Number(stateObj.state);

      if (!Number.isFinite(value)) return;

      const faultLow = rule.fault_low;
      const faultHigh = rule.fault_high;
      const warningLow = rule.warning_low;
      const warningHigh = rule.warning_high;

      if (
        (faultLow !== undefined && value < faultLow) ||
        (faultHigh !== undefined && value > faultHigh)
      ) {
        status = "fault";
        return;
      }

      if (
        status !== "fault" &&
        ((warningLow !== undefined && value < warningLow) ||
          (warningHigh !== undefined && value > warningHigh))
      ) {
        status = "warning";
      }
    });

    return status;
  }

  getSensorColor(sensor) {
    const colors = {
      power: "#4CAF50",
      current: "#4A90E2",
      voltage: "#E040FB",
      power_factor: "#FFB300",
      energy: "#FF9800",
      temperature: "#E53935",
      humidity: "#00BCD4",
      water_level: "#2196F3",
      pressure: "#26A69A",
      flow: "#03A9F4",
      runtime: "#9E9E9E",
      cycles: "#FFFFFF",
      alarm: "#F44336",
      fault: "#F44336",
      target: "#FFFFFF",
      baseline: "#9E9E9E",
    };

    return sensor.color || colors[sensor.key] || "#FFFFFF";
  }

  getStatusBadge(status) {
    const cleanStatus = String(status || "normal").toLowerCase();

    const badges = {
      normal: {
        label: "NORMAL",
        color: "#4CAF50",
        background: "rgba(76, 175, 80, 0.18)",
      },
      warning: {
        label: "WARNING",
        color: "#FFB300",
        background: "rgba(255, 179, 0, 0.18)",
      },
      fault: {
        label: "FAULT",
        color: "#F44336",
        background: "rgba(244, 67, 54, 0.18)",
      },
    };

    if (cleanStatus === "critical") return { ...badges.fault, label: "CRITICAL" };
    if (cleanStatus === "learning") return { ...badges.warning, label: "LEARNING" };
    if (["monitoring_unavailable", "unavailable", "unknown"].includes(cleanStatus)) {
      return { ...badges.warning, label: "MONITORING UNAVAILABLE" };
    }
    return badges[cleanStatus] || badges.normal;
  }

  getDeviceBadge(deviceStatus) {
    const cleanStatus = String(deviceStatus || "online").toLowerCase();

    const badges = {
      online: {
        label: "ONLINE",
        color: "#4CAF50",
        background: "rgba(76, 175, 80, 0.18)",
      },
      offline: {
        label: "OFFLINE",
        color: "#F44336",
        background: "rgba(244, 67, 54, 0.18)",
      },
      unknown: {
        label: "UNKNOWN",
        color: "#9E9E9E",
        background: "rgba(158, 158, 158, 0.18)",
      },
    };

    return badges[cleanStatus] || badges.unknown;
  }

  render() {
    if (!this.config || !this._hass) return;

    const systemStatus = this.config.status_entity
      ? this._hass.states[this.config.status_entity]?.state ?? "monitoring_unavailable"
      : this.getAutomaticSystemStatus();
    const deviceStatus = this.config.sensors.length ? this.getAutomaticDeviceStatus() : "unknown";

    const statusBadge = this.getStatusBadge(systemStatus);
    const deviceBadge = this.getDeviceBadge(deviceStatus);

    this.innerHTML = `
      <ha-card>
        <style>
          .card {
            padding: 16px;
            background: #111827;
            color: white;
            border-radius: 12px;
          }

          .inner-card {
            padding: 22px 28px;
            border: 1px solid rgba(255,255,255,0.18);
            border-radius: 14px;
          }

          .header {
            display: flex;
            flex-direction: column;
            align-items: flex-start;
            gap: 10px;
            margin-bottom: 22px;
          }

          .title {
            font-size: 22px;
            font-weight: 800;
            color: #ffffff;
            line-height: 1.2;
            overflow-wrap: anywhere;
          }

          .badge-group {
            display: flex;
            gap: 8px;
            flex-wrap: wrap;
            align-items: center;
          }

          .badge {
            padding: 5px 10px;
            border-radius: 999px;
            font-size: 11px;
            font-weight: 800;
            letter-spacing: 0.8px;
            white-space: nowrap;
          }

          .sensor-row {
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding: 13px 0;
            border-bottom: 1px solid rgba(255,255,255,0.12);
          }

          .sensor-row:last-child {
            border-bottom: none;
          }

          .sensor-name {
            font-size: 18px;
            color: #d1d5db;
          }

          .sensor-value {
            min-width: 120px;
            text-align: right;
            font-size: 18px;
            font-weight: 800;
          }
        </style>

        <div class="card">
          <div class="inner-card">
            <div class="header">
              <div class="title">${escapeText(this.config.title)}</div>

              <div class="badge-group">
                <div class="badge" style="color:${statusBadge.color}; background:${statusBadge.background}; border:1px solid ${statusBadge.color};">
                  ${statusBadge.label}
                </div>
                <div class="badge" style="color:${deviceBadge.color}; background:${deviceBadge.background}; border:1px solid ${deviceBadge.color};">
                  ${deviceBadge.label}
                </div>
              </div>
            </div>

            ${this.config.sensors
              .map((sensor) => {
                const stateObj = this._hass.states[sensor.entity];
                const rawValue = stateObj?.state;
                const decimals = sensor.decimals ?? 2;
                const unit =
                  sensor.unit ?? stateObj?.attributes?.unit_of_measurement ?? "";
                const value = this.formatSensorValue(rawValue, decimals);
                const color = this.getSensorColor(sensor);

                return `
                  <div class="sensor-row">
                    <div class="sensor-name">${escapeText(sensor.name || stateObj?.attributes?.friendly_name || sensor.entity || "Select a sensor")}</div>
                    <div class="sensor-value" style="color:${CSS.supports("color", color) ? escapeText(color) : "#FFFFFF"};">
                      ${value} ${value === "--" ? "" : escapeText(unit)}
                      <div>${this.sparkline(sensor, color)}</div>
                    </div>
                  </div>
                `;
              })
              .join("")}
          </div>
        </div>
      </ha-card>
    `;
  }

  async refreshHistory() {
    const config = this.config;
    if (!config?.show_graphs || !this._hass?.callApi) return;
    const entities = [...new Set(config.sensors.map(sensor => sensor.entity).filter(Boolean))];
    if (!entities.length) return;
    const key = entities.join(",");
    const now = Date.now();
    if (this.historyKey === key && now - this.historyRequested < 300000) return;
    this.historyKey = key;
    this.historyRequested = now;
    const since = new Date(now - 86400000).toISOString();
    let series;
    try {
      series = await this._hass.callApi("GET",
        "history/period/" + since + "?filter_entity_id=" + encodeURIComponent(key) + "&no_attributes");
    } catch {
      series = [];
    }
    if (this.historyKey !== key) return;
    this.history = new Map(series.filter(points => points.length).map(points => [points[0].entity_id, points]));
    this.render();
  }

  sparkline(sensor, color) {
    if (!this.config.show_graphs) return "";
    const history = this.history?.get(sensor.entity) || [];
    const points = history.map(item => [Date.parse(item.last_changed), Number(item.state)])
      .filter(([time, value]) => Number.isFinite(time) && Number.isFinite(value));
    if (points.length < 2) return '<div class="history-status">Insufficient 24-hour history</div>';
    const values = points.map(point => point[1]);
    const low = values.reduce((min, value) => Math.min(min, value), Infinity);
    const high = values.reduce((max, value) => Math.max(max, value), -Infinity);
    const first = this.historyRequested - 86400000;
    const coordinates = points.map(([time, value]) =>
      Math.max(0, Math.min(240, 240 * (time - first) / 86400000)).toFixed(2)
        + "," + (high === low ? 20 : 38 - 36 * (value - low) / (high - low)).toFixed(2)
    ).join(" ");
    const stroke = CSS.supports("color", color) ? escapeText(color) : "#FFFFFF";
    return '<svg role="img" aria-label="24-hour trend, independently scaled" viewBox="0 0 240 40" width="120" height="25">'
      + '<polyline fill="none" stroke="' + stroke + '" stroke-width="2" points="' + coordinates + '"></polyline></svg>';
  }

  getCardSize() {
    return 3;
  }
}

function escapeText(value) {
  return String(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;");
}

if (!customElements.get("tugs-garage-diagnostic-card")) {
  customElements.define("tugs-garage-diagnostic-card", TugsGarageDiagnosticCard);
}

class TugsGarageDiagnosticEditor extends HTMLElement {
  set hass(hass) {
    this._hass = hass;
    if (!this.childElementCount) this.render();
    this.querySelectorAll("ha-form").forEach(form => { form.hass = hass; });
  }

  setConfig(config) {
    this.config = { ...config, sensors: [...(config.sensors ?? [])] };
    this.render();
  }

  publish(config) {
    this.config = config;
    this.dispatchEvent(new CustomEvent("config-changed", {
      detail: { config }, bubbles: true, composed: true,
    }));
  }

  addForm(schema, data, onChange) {
    const form = document.createElement("ha-form");
    form.hass = this._hass;
    form.schema = schema;
    form.data = data;
    form.computeLabel = entry => entry.label;
    form.addEventListener("value-changed", event => {
      event.stopPropagation();
      form.data = event.detail.value;
      onChange(event.detail.value);
    });
    this.append(form);
  }

  render() {
    if (!this.config || !this._hass) return;
    this.replaceChildren();
    const field = (name, label, selector) => ({ name, label, selector });
    const text = (name, label) => field(name, label, { text: {} });
    const entity = (name, label) => field(name, label, { entity: { domain: "sensor" } });
    const { title, status_entity, show_graphs } = this.config;
    this.addForm([
      text("title", "Card title"),
      entity("status_entity", "Equipment diagnostic status entity"),
      field("show_graphs", "Show 24-hour sensor trends", { boolean: {} }),
    ], { title, status_entity, show_graphs }, values => this.publish({
      ...this.config, title: values.title ?? "", status_entity: values.status_entity ?? "", show_graphs: values.show_graphs ?? false,
    }));
    this.config.sensors.forEach((sensor, index) => {
      this.addForm([
        entity("entity", "Numeric sensor"),
        text("name", "Label"),
        field("key", "Sensor role", { select: { options: ["power", "current", "voltage", "power_factor", "energy", "temperature", "humidity", "water_level", "pressure", "flow", "runtime", "cycles", "custom"] } }),
        text("color", "Custom CSS color"),
        text("unit", "Display unit override"),
        field("decimals", "Decimal places", { number: { min: 0, max: 10, mode: "box" } }),
      ], sensor, values => {
        const sensors = [...this.config.sensors];
        sensors[index] = values;
        this.publish({ ...this.config, sensors });
      });
      this.addButton("Remove sensor", () => {
        this.publish({ ...this.config, sensors: this.config.sensors.filter((_, i) => i !== index) });
        this.render();
      });
    });
    this.addButton("Add sensor", () => {
      this.publish({ ...this.config, sensors: [...this.config.sensors, { key: "custom" }] });
      this.render();
    });
  }

  addButton(label, action) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = label;
    button.addEventListener("click", action);
    this.append(button);
  }
}

if (!customElements.get("tugs-garage-diagnostic-editor")) {
  customElements.define("tugs-garage-diagnostic-editor", TugsGarageDiagnosticEditor);
}
window.customCards = window.customCards || [];
window.customCards.push({
  type: "tugs-garage-diagnostic-card",
  name: "Tug's Garage Diagnostic Card",
  description: "Equipment condition and sensor readings",
  preview: false,
});
