# Equipment monitoring preview

Tug's Garage Equipment Monitoring runs inside Home Assistant and continues watching equipment after dashboards close. It records possible abnormal conditions and does not issue equipment commands. Keep independent flood alarms and all factory safety controls in service. Diagnostic warnings cannot confirm equipment failure or guarantee advance notice.

## Install manually

1. Download the repository at the reviewed V12 revision and extract it.
2. Copy the entire `custom_components/tugs_equipment` folder into the Home Assistant configuration folder under `custom_components`. Use your usual file manager or share and keep the folder name.
3. Restart Home Assistant. In **Settings → Devices & services → Add integration**, search for **Tug's Garage Equipment Monitoring**.
4. For the optional dashboard, copy `tugs-garage-diagnostic-card.js` into the Home Assistant configuration folder under `www`. Create `www` if necessary and restart Home Assistant after creating it.
5. In your Home Assistant profile turn on **Advanced mode**. Under **Settings → Dashboards → Resources**, add `/local/tugs-garage-diagnostic-card.js` as a **JavaScript Module**. Reload the browser. Edit a dashboard, choose **Add card**, and find **Tug's Garage Diagnostic Card**.
6. Choose the equipment's diagnostic status sensor. Add readings as needed and turn on **Show 24-hour sensor trends** if Recorder records those entities. Color, label, decimals and displayed unit are configurable per row. A unit override changes the label only. Each trend uses its own vertical scale.

No Home Assistant YAML, JavaScript or Python editing is necessary. Manual installation requires copying files. Existing card YAML can keep its type, sensors, colors, unit overrides, decimals, and status rules. To upgrade an existing resource, replace the resource URL rather than loading two versions that register the same card type. Hard refresh or append a new cache-busting query value to the resource URL. Back up Home Assistant before upgrading and preserve the installation's storage directory if you want to retain learned baselines.

## Set up equipment monitoring

Choose an existing numeric power or current sensor whose value clearly separates idle from running. Look at its History page for a normal start and stop. Enter two thresholds in that sensor's native units, with the stop threshold below the start threshold. The gap prevents repeated starts and stops around one threshold. A separate integration entry monitors each machine.

Use **Configure** on the integration entry to add, enable, disable or remove optional inputs. Select **numeric** for current, voltage, power, power factor, temperature, pressure or another numeric sensor. Select **energy** for a cumulative energy meter that advances during individual cycles. Use **level** for the normal operating float, **high** for the high float, **leak** for a floor leak sensor and **alarm** for any other binary input. Select the actual Home Assistant state that means active. Test both float positions in Home Assistant before relying on the configuration. No optional sensors are required.

Set settling time and minimum cycle duration below a typical cycle length. Leave enough time for at least three readings ten seconds apart if you want operating medians. Learn while equipment operates normally. Reset a baseline from **Configure → Reset baseline**, then confirm, after maintenance or replacement. Changes to driver thresholds, learning parameters or numeric inputs also restart learning. Physical alarms continue during learning.

| Equipment | Example cycle driver | Optional inputs |
| --- | --- | --- |
| Sump pump | Pump power | Operating float, high float, floor leak, energy |
| Well pump | Motor current | Pressure, energy, dry-contact alarm |
| Refrigerator | Compressor power | Cabinet temperature, door alarm |
| Freezer | Compressor power | Cabinet temperature, door alarm |
| HVAC | Compressor current | Supply temperature, cumulative energy |
| General motor | Motor current | Voltage, power factor, energy, vibration-derived numeric sensor |
| Custom | Numeric sensor that separates running and idle | Relevant numeric or binary entities |

Examples are starting points. Choose thresholds based on your own equipment, sensor units and observed cycles.

## Alerts and status

Persistent notifications group active conditions per equipment. **Sensitivity and notifications** selects a mobile legacy `notify.mobile_app_…` service, warning and critical percentages, a reminder interval, staleness and float response time. A cleared group dismisses the persistent notification and can send a mobile recovery. The diagnostic sensor is available for automations and exposes the latest ten history events as attributes. Use it to route messages to notification entities through an automation if your destination is unavailable in the options menu.

## Troubleshoot

- **Learning persists.** Confirm the sensor crosses both thresholds and cycles last longer than the minimum. Learning requires both the minimum elapsed days and complete cycles. The engine ignores a partial cycle at startup.
- **Monitoring unavailable.** Open the driver in Developer Tools → States. Confirm it reports a finite numeric value. For staleness, use a duration longer than the integration's normal reporting interval. Some sensors publish only when their state changes. Leave age checking disabled for those entities, or use an upstream availability signal.
- **A float alarms at the wrong time.** Verify active polarity and observe a physical activation under safe conditions. Float correlation assumes the high float is physically above the operating float.
- **Energy has no baseline.** Confirm the cumulative meter updates within the cycle and has adequate precision. Meter resets are skipped.
- **Mobile notification missing.** Confirm the Companion App registers a legacy notification service and try that service in Developer Tools → Actions. Check Home Assistant logs for delivery failures.
- **Graph history missing.** Confirm Recorder includes the entity and that it has multiple numeric historical states in the last 24 hours.
- **Failed upgrade or removal.** Restore the backed-up component files, restart Home Assistant, and restore the old dashboard resource if necessary. Treat a major-version rollback as an installation change and keep a configuration backup.

## Community packaging

The root `hacs.json` and `custom_components/tugs_equipment` layout are prepared for a HACS **Integration** custom repository. The Home Assistant version in the metadata is provisional until the runtime matrix is tested. The optional root JavaScript is distributed manually in this branch. HACS lists a repository in one category, so a separate Dashboard repository or distribution mirror with its own metadata and release lifecycle is the recommended path for independent frontend listing. Validate both distributions against current HACS requirements before submission.

No root license was found at the assessed baseline. Recommend MIT after the owner confirms rights to the existing source and assets and approves the copyright attribution. Retain the existing archive and review third-party material before licensing it. The implementation uses local Home Assistant APIs and Recorder, with no telemetry, advertising, subscriptions or paid features.

## Validation before release

Run the simulation suite with `python -m unittest discover -s tests -v`. Exercise setup, options, restart and baseline reset on an isolated Home Assistant instance. Feed simulated power, energy and float transitions through real entities, close all dashboards, and verify persistent and mobile alerts, reminders and recovery. Check desktop and phone Lovelace editing and Recorder history. On Raspberry Pi-class hardware, compare CPU, memory, storage writes and event-loop responsiveness at idle and under several instances with realistic entity report rates. Keep the release pending until these checks and licensing are complete.

The isolated Core smoke test runs against Home Assistant 2025.1.4 with Python 3.12. In a disposable virtual environment, install `homeassistant==2025.1.4` and run `python tests/ha_smoke.py`. It uses a temporary configuration directory and simulated entities. It exercises native flow handling, runtime learning, high-water alert and recovery via a registered test notification service, storage across a Core stop/start, and a confirmed baseline reset.
