const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { runInNewContext } = require("node:vm");
const { test } = require("node:test");

const elements = new Map();
const MockElement = class {
  attachShadow() {
    this.shadowRoot = {
      innerHTML: "",
      querySelector: () => ({ style: { setProperty() {} } }),
      querySelectorAll: () => [],
    };
  }
};

runInNewContext(readFileSync("tugs-garage-diagnostic-card.js", "utf-8"), {
  HTMLElement: MockElement,
  customElements: {
    get: name => elements.get(name),
    define: (name, element) => elements.set(name, element),
  },
  CSS: { supports: (_, value) => value !== "not a color" },
  CustomEvent: class { constructor(type, options) { this.type = type; this.detail = options.detail; } },
  window: {},
});

const Card = elements.get("tugs-garage-diagnostic-card");
const Editor = elements.get("tugs-garage-diagnostic-editor");

test("legacy status rules and formatting remain supported", () => {
  const card = new Card();
  card.setConfig({
    sensors: [{ entity: "sensor.factor", key: "power_factor", decimals: "3", unit: "" }],
    status_rules: [{ key: "power_factor", warning_low: 0.96, fault_low: 0.9 }],
  });
  card.hass = { states: { "sensor.factor": { state: "0.95", attributes: { unit_of_measurement: "%" } } } };
  assert.equal(card.getSensorColor(card.rows()[0]), "#FFB300");
  assert.match(card.shadowRoot.innerHTML, /0\.950/);
  assert.match(card.shadowRoot.innerHTML, />Warning</);
  assert.doesNotMatch(card.shadowRoot.innerHTML, /0\.950 %/);
});

test("binary, unavailable and missing sensor readings render independently", () => {
  const card = new Card();
  card.setConfig({
    title: "Test & display",
    icon: "mdi:pump",
    sensors: [
      { entity: "binary_sensor.leak", name: "Floor leak" },
      { entity: "sensor.invalid" },
      { entity: "sensor.missing" },
    ],
    status_entities: ["sensor.status", "binary_sensor.service"],
  });
  card.hass = { states: {
    "binary_sensor.leak": { state: "on" },
    "sensor.invalid": { state: "  " },
    "sensor.status": { state: "critical", attributes: { friendly_name: "Monitor" } },
    "binary_sensor.service": { state: "off" },
  }};
  const html = card.shadowRoot.innerHTML;
  assert.match(html, /Test &amp; display/);
  assert.match(html, /icon="mdi:pump"/);
  assert.match(html, />On\s/);
  assert.match(html, /Monitor · Critical/);
  assert.equal((html.match(/>Unavailable\s/g) || []).length, 2);
});

test("empty or malformed configuration is handled predictably", () => {
  const card = new Card();
  card.setConfig({ sensors: [] });
  assert.throws(() => card.setConfig({ sensors: [{ entity: "invalid" }] }), /sensors\[0\]/);
  assert.throws(() => card.setConfig({ sensors: [{ entity: "sensor.x", decimals: 1.5 }] }), /decimals/);
  assert.throws(() => card.setConfig({ show_graphs: "true" }), /show_graphs/);
  assert.throws(() => card.setConfig({ background: "not a color" }), /background/);
  assert.throws(() => card.setConfig({ status_entity: false }), /status_entity/);
});

test("history filters per row and binary trends preserve step transitions and gaps", async () => {
  const card = new Card();
  const now = Date.now();
  const readings = [
    ["off", 40000], ["on", 30000], ["unavailable", 20000], ["off", 10000],
  ].map(([state, delta]) => ({
    entity_id: "binary_sensor.leak", state, last_changed: new Date(now - delta).toISOString(),
  }));
  let requestedPath;
  card.setConfig({ show_graphs: true, sensors: [
    { entity: "binary_sensor.leak" }, { entity: "sensor.power", show_graph: false },
  ] });
  card.hass = {
    states: {},
    callApi: async (_, path) => { requestedPath = path; return [readings]; },
  };
  await new Promise(resolve => setImmediate(resolve));
  assert.match(requestedPath, /filter_entity_id=binary_sensor\.leak&/);
  const path = card.shadowRoot.innerHTML.match(/<path[^>]+d="([^"]+)"/)[1];
  assert.match(path, /M.*H.*V.*M/);
  assert.equal((card.shadowRoot.innerHTML.match(/class="trend"/g) || []).length, 1);
});

test("visual editing and reordering retain unrelated YAML properties", () => {
  const editor = new Editor();
  editor.render = () => {};
  editor.error = { textContent: "" };
  let saved;
  editor.dispatchEvent = event => { saved = event.detail.config; };
  editor.setConfig({
    title: "From YAML", layout_options: { grid_columns: 4 },
    sensors: [
      { entity: "sensor.a", key: "power", unit: "", show_graph: false },
      { entity: "binary_sensor.b", color: "#123456" },
    ],
    status_rules: [{ key: "power", warning_high: 12 }],
  });
  editor.config = editor.updateFields(editor.config, { title: "Visual change" }, [{ name: "title" }]);
  editor.moveSensor(0, 1);
  assert.equal(saved.title, "Visual change");
  assert.equal(saved.layout_options.grid_columns, 4);
  assert.equal(saved.sensors[0].entity, "binary_sensor.b");
  assert.equal(saved.sensors[1].show_graph, false);
  assert.equal(saved.sensors[1].unit, "");
  assert.equal(saved.status_rules[0].warning_high, 12);
});
