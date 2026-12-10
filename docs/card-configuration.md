# Configure the universal Diagnostic Trend Card

Use the same card for each piece of equipment. Each instance has its own name, inputs, order, colors and display settings. The optional backend integration reports diagnostics separately and continues monitoring with every dashboard closed.

## Configure in the dashboard

1. Install the dashboard resource using the [installation guide](equipment-monitoring.md). Open a dashboard in storage mode, select **Edit dashboard**, select **Add card**, and search for **Tug's Garage Diagnostic Card**.
2. Set **Equipment name** and optionally pick an **Equipment icon**. Select a **Primary diagnostic status** if you use the backend. Add **Additional diagnostic status entities** if useful. You can leave all status selectors empty.
3. Select **Add entity**, then pick a numeric sensor or binary sensor. Use **Display label** to override its friendly name. For a numeric sensor, enter a different display unit or number of decimal places if needed. Changing the unit only changes the label.
4. Choose a **Reading role** for its standard color, pick a custom color, or enter a CSS color in the field. A **Trend** can follow the dashboard card's default, be always shown or be hidden for that row.
5. Use **Move up**, **Move down**, and **Remove entity** to arrange rows. To add another equipment display, add another instance of this same card.
6. Save. The card follows the active Home Assistant theme. Leave the appearance overrides empty for automatic light, dark and custom-theme behavior.

Choose **Show code editor** to copy, paste or edit YAML. Choose **Show visual editor** to return to the controls. The editor preserves compatible YAML keys and merges visual edits into the loaded configuration. Use Home Assistant's card menu to duplicate a card where that feature is supported, or copy its YAML into a new instance.

With a backend status entity selected, status badges use that entity. With no status entity selected, optional local threshold rules can provide a dashboard-only alert badge. These rules do not send notifications and do not run in the background.

## YAML reference

The type is `custom:tugs-garage-diagnostic-card`. Optional keys may be omitted. Standard dashboard metadata such as visibility and layout belongs to Home Assistant and is retained when editing this card. Entity IDs must have the usual `domain.object_id` form.

| Card key | Type | Default and behavior |
| --- | --- | --- |
| `type` | String | Required by Lovelace. Use `custom:tugs-garage-diagnostic-card`. |
| `title` | String | Tug’s Garage Diagnostic Card. Set an equipment name or other heading. |
| `icon` | String | No icon. Example `mdi:pump`. |
| `status_entity` | Entity ID | Omitted. The primary status or existing V12 diagnostic entity. |
| `status_entities` | List of entity IDs | Empty. Additional status entities in the supplied order. Duplicate IDs appear once. |
| `show_graphs` | Boolean | `false`. Default for sensor rows without a graph override. |
| `background` | CSS color | Native Home Assistant card background. A color override changes only this card. |
| `text_color` | CSS color | Active theme's primary text color. |
| `secondary_text_color` | CSS color | Active theme's secondary text color. |
| `sensors` | List of mappings | Empty. Display rows appear in this order. |
| `status_rules` | List of mappings | Empty. Local threshold rules only apply when no status entity is chosen. |

| Sensor row key | Type | Default and behavior |
| --- | --- | --- |
| `entity` | Entity ID | Required. Numeric `sensor` or `binary_sensor` in the visual selector. |
| `name` | String | Entity friendly name, then entity ID. |
| `key` | String | No named role by default. Sets a standard reading color and links a local threshold. |
| `unit` | String | Entity unit. Use `""` for no unit. A display-only label for numeric values. |
| `decimals` | Integer | `2`. Accepts 0 through 100 for compatibility. Binary rows show On or Off. |
| `color` | CSS color | Role color if available, otherwise the theme. The swatch and graph retain the chosen color. Reading text blends toward the theme foreground for contrast. |
| `show_graph` | Boolean | Follows `show_graphs`. Explicit `true` and `false` override the card default. |

Role keys and standard colors are `power` (#4CAF50), `current` (#4A90E2), `voltage` (#E040FB), `power_factor` (#FFB300), `energy` (#FF9800), `temperature` (#E53935), `humidity` (#00BCD4), `water_level` (#2196F3), `pressure` (#26A69A), `flow` (#03A9F4), `runtime` (#9E9E9E), `cycles` (#FFFFFF), `alarm` and `fault` (#F44336), `target` (#FFFFFF), and `baseline` (#9E9E9E). Custom keys can link local rules without setting a color.

Local rule keys are `key` (required sensor row key), and optional finite thresholds `warning_low`, `warning_high`, `fault_low`, and `fault_high`. Thresholds use the entity’s unrounded value. A low rule triggers strictly below the threshold and a high rule strictly above. Fault outranks warning. For binary rows the local rule values are 0 for Off and 1 for On. The first row with a matching key is used.

Graphs use the last 24 hours of Recorder history and refresh at most once per five minutes for an unchanged set of graph inputs. Numeric rows scale independently. Binary rows use a two-level step plot. Missing or invalid records interrupt the trend line. Excluded Recorder entities show a history message. Missing or unavailable live readings show **Unavailable**.

## Sump pump

```yaml
type: custom:tugs-garage-diagnostic-card
title: Basement sump
icon: mdi:pump
status_entity: sensor.basement_sump_diagnostic_status
show_graphs: true
sensors:
  - entity: sensor.sump_power
    key: power
    name: Pump power
    decimals: 0
  - entity: sensor.sump_power_factor
    key: power_factor
    name: Power factor
    show_graph: false
  - entity: binary_sensor.sump_high_float
    name: High-level float
    color: "#F44336"
```

## Freezer and door

```yaml
type: custom:tugs-garage-diagnostic-card
title: Garage freezer
icon: mdi:snowflake
sensors:
  - entity: sensor.freezer_temperature
    key: temperature
    name: Cabinet temperature
    decimals: 1
    show_graph: true
  - entity: binary_sensor.freezer_door
    name: Door contact
status_rules:
  - key: temperature
    warning_high: -12
    fault_high: -7
```

## Continuous compressor

```yaml
type: custom:tugs-garage-diagnostic-card
title: Process air compressor
icon: mdi:air-compressor
status_entities:
  - sensor.compressor_diagnostic_status
  - binary_sensor.service_due
sensors:
  - entity: sensor.header_pressure
    key: pressure
    unit: kPa
    decimals: 1
    show_graph: true
  - entity: sensor.compressor_current
    key: current
```
