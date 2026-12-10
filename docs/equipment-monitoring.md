# Equipment monitoring V12.1 preview

Tug's Garage Equipment Monitoring runs inside Home Assistant and continues watching equipment after dashboards close. It records possible abnormal conditions and does not issue equipment commands. Keep independent flood alarms and all factory safety controls in service. Diagnostic warnings cannot confirm equipment failure or guarantee advance notice.

## Install manually

1. Download the repository at the reviewed V12.1 revision and extract it.
2. Copy the entire `custom_components/tugs_equipment` folder into the Home Assistant configuration folder under `custom_components`. Use your usual file manager or share and keep the folder name.
3. Restart Home Assistant. In **Settings → Devices & services → Add integration**, search for **Tug's Garage Equipment Monitoring**.
4. For the optional dashboard, copy `tugs-garage-diagnostic-card.js` into the Home Assistant configuration folder under `www`. Create `www` if necessary and restart Home Assistant after creating it.
5. In your Home Assistant profile turn on **Advanced mode**. Under **Settings → Dashboards → Resources**, add `/local/tugs-garage-diagnostic-card.js` as a **JavaScript Module**. Reload the browser. Edit a dashboard, choose **Add card**, and find **Tug's Garage Diagnostic Card**.
6. Follow the [visual setup and YAML reference](card-configuration.md) to add numeric and binary readings, arrange rows, set an icon, choose status entities and enable individual trends.

No Home Assistant YAML, JavaScript or Python editing is necessary. Manual installation requires copying files. Existing card YAML can keep its type, sensors, colors, unit overrides, decimals, and status rules. To upgrade an existing resource, replace the resource URL rather than loading two versions that register the same card type. Hard refresh or append a new cache-busting query value to the resource URL. Back up Home Assistant before upgrading and preserve the installation's storage directory if you want to retain learned baselines.

## Set up equipment monitoring

Select a monitoring method when creating the integration. Each machine or location gets its own entry.

| Method | Use it for | Processing |
| --- | --- | --- |
| Cyclic | Sump pump, well pump, freezer or cycling HVAC | A numeric driver determines starts and stops. Completed cycles contribute runtime, start-to-start frequency, operating medians and optional energy deltas. |
| Continuous | Continuous compressor, fan or recirculation motor | Add numeric or energy inputs. Complete equal-duration windows train and then compare medians and energy per window. There is no cycle frequency or runtime alarm in this mode. |
| Physical or environmental | Leak stations, door contacts or room temperature and humidity | Add relevant binary or numeric inputs. Binary alarms use configured polarity and delay. Numeric and energy readings, if configured, use the same window analysis as continuous monitoring. A binary-only entry does not learn a numeric baseline. |

For cyclic equipment, choose an existing numeric power or current sensor whose value clearly separates idle from running. Look at its History page for a normal start and stop. Enter two thresholds in that sensor's native units, with the stop threshold below the start threshold. The gap prevents repeated starts and stops around one threshold. A separate integration entry monitors each machine.

For a window-based entry, use **Configure → Baseline learning** to set the observation duration and minimum number of complete windows. Numeric windows need at least 80% of the expected ten-second samples. Energy windows need uninterrupted valid readings and a nondecreasing meter. If you change monitoring method, the entry relearns its baseline.

Use **Configure** on the integration entry to add, enable, disable or remove optional inputs. Select **numeric** for current, voltage, power, power factor, temperature, pressure or another numeric sensor. Select **energy** for a cumulative energy meter that advances during individual cycles. Use **level** for the normal operating float, **high** for the high float, **leak** for a floor leak sensor and **alarm** for any other binary input. Select the actual Home Assistant state that means active. Test both float positions in Home Assistant before relying on the configuration. You can add redundant high-level floats with separate labels, delays and severities. Configure only one operating-level float per entry. No equipment-specific sensors are required. For driver-free modes, add at least one input so the entry has a reading to monitor. To use the sump start, drain or contradictory-float checks, opt in to **Enable sump float correlation** under **Sensitivity and notifications**. Enable it only on a physically applicable installation. High-level and leak alarms work independently of that setting.

For cyclic equipment, set settling time and minimum cycle duration below a typical cycle length. Leave enough time for at least three readings ten seconds apart if you want operating medians. Learn while equipment operates normally. Reset a baseline from **Configure → Reset baseline**, then confirm, after maintenance or replacement. Changes to driver thresholds, learning parameters or numeric inputs also restart learning. Physical alarms continue during learning.

### Upgrade from V12

Existing entries continue using cyclic monitoring and keep their stored baseline after a normal upgrade. V12.1 requires explicit opt-in for sump float correlation. If you used V12's implicit sump correlation, enable the new option on that entry and confirm the polarity and timing in a safe test. The standalone high-water, leak and generic alarms remain enabled as configured. Existing dashboard YAML keeps its sensors, colors, units, precision, thresholds and global trend setting.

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
- **A float alarms at the wrong time.** Verify active polarity and observe a physical activation under safe conditions. If you enable float correlation, install the high float physically above the operating float.
- **Energy has no baseline.** Confirm the cumulative meter updates within the cycle and has adequate precision. Meter resets are skipped.
- **Mobile notification missing.** Confirm the Companion App registers a legacy notification service and try that service in Developer Tools → Actions. Check Home Assistant logs for delivery failures.
- **Graph history missing.** Confirm Recorder includes the entity and that it has multiple numeric historical states in the last 24 hours.
- **Failed upgrade or removal.** Restore the backed-up component files, restart Home Assistant, and restore the old dashboard resource if necessary. Treat a major-version rollback as an installation change and keep a configuration backup.

## Operating limits

The baseline represents one operating regime. Variable-speed compressors, defrost cycles and multi-stage HVAC can produce distributions that overlap or change with load. Use a stable operating regime, dedicated inputs or independent entries where the equipment exposes distinct signals. Window medians can hide short spikes by design. Long periods without reporting, poor cycle-driver separation and meter resets reduce what can be diagnosed. Continue using independent protection and factory controls.

## Community packaging

The root `hacs.json` and `custom_components/tugs_equipment` layout are prepared for a HACS **Integration** custom repository. The compatibility checks and current release coverage are recorded in the engineering report. The optional root JavaScript is distributed manually in this branch. HACS lists a repository in one category, so a separate Dashboard repository or distribution mirror with its own metadata and release lifecycle is the recommended path for independent frontend listing. Validate both distributions against current HACS requirements before submission.

No root license was found at the assessed baseline. Recommend MIT after the owner confirms rights to the existing source and assets and approves the copyright attribution. Retain the existing archive and review third-party material before licensing it. The implementation uses local Home Assistant APIs and Recorder, with no telemetry, advertising, subscriptions or paid features.

## Validation before release

Run the simulation suite with `python -m unittest discover -s tests -v`. Exercise setup, options, restart and baseline reset on an isolated Home Assistant instance. Feed simulated power, energy and float transitions through real entities, close all dashboards, and verify persistent and mobile alerts, reminders and recovery. Check desktop and phone Lovelace editing and Recorder history. On Raspberry Pi-class hardware, compare CPU, memory, storage writes and event-loop responsiveness at idle and under several instances with realistic entity report rates. Keep the release pending until these checks and licensing are complete.

The isolated Core smoke test can run in a disposable Home Assistant virtual environment. Install the Core version and matching Python runtime under test and run `python tests/ha_smoke.py`. It uses a temporary configuration directory and simulated entities. It exercises cyclic, continuous and sensor-only setup, independent entries, runtime learning, high-water alert and recovery via a registered test notification service, and V12 baseline restoration and confirmed reset after a Core stop/start. The GitHub workflow runs it on Core 2025.1.4 (Python 3.12) and 2026.12.2 (Python 3.14). Run the dashboard logic tests with `node --test tests/card.test.cjs`.
