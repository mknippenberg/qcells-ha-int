[![GitHub release](https://img.shields.io/github/v/release/mknippenberg/qcells-ha-int?display_name=tag)](https://github.com/mknippenberg/qcells-ha-int/releases/latest)
[![Validate](https://github.com/mknippenberg/qcells-ha-int/actions/workflows/validate.yml/badge.svg)](https://github.com/mknippenberg/qcells-ha-int/actions/workflows/validate.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![HACS: Custom](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=mknippenberg&repository=qcells-ha-int&category=integration)

# Qcells Home Assistant integration

This Home Assistant integration reads local, read-only telemetry
from an observed Q.HOME COMBINER gateway. It exposes reported solar power,
locally estimated energy, reset-normalized gateway energy, and a
disabled-by-default raw diagnostic gateway counter. It does not control the
system. Compatibility is limited to the observed API; the exact model and
firmware have not been confirmed. A separate synthetic demo mode provides
labelled test sensors.

For versioning, PR title conventions, and the manual release procedure, see
[Versioning and releases](RELEASE.md).

## Compatibility and data

The integration has been tested with one Q.HOME COMBINER using anonymous MQTT
and the message format described below. Its exact model and firmware are unknown.
Other Qcells models, firmware versions and APIs are **unverified**; the presence
of a Qcells name or a gateway does not establish compatibility. Only one live
gateway per Home Assistant instance is supported.

The [Qcells Q.HOME COMBINER installation manual share](https://media.qcells.com/s/aK8X4ZTY)
and the user-supplied *Q.HOME COMBINER Quick Start Guide*
(`Quick_Start_Guide_Q.HOME_COMBINER_2026-02_Rev04_NA`, cover P/N SDC00001
Rev 9.1) provide hardware context. The guide names Q.HOME COMBINER 80 G1 on
its cover and describes cloud connectivity on page 12; neither establishes the
installed model, firmware or support for this local MQTT interface.

Check installation paperwork or an externally visible equipment label for the
model, or ask your installer or Qcells support for the model and firmware.
Do not open electrical enclosures. The observed message `version` and `rev`
fields have not been identified as firmware versions.

| Data | Source and support |
| --- | --- |
| Gateway reported solar power | `ems/md/comp` → `data.accb.power.total`, in W. One comparison with the Qcells app was consistent; full calibration is unverified. |
| Estimated solar energy, today, and this month | Locally calculated from power in kWh; estimates are not gateway meter readings and omit unknown intervals. |
| Gateway solar energy, today, and this month | Calculated in kWh from successive `data.accb.power.accum` readings in Wh. Counter decreases are treated as generic resets and normalized so the total does not drop. Reset cadence is unverified. |
| Gateway energy counter | Disabled-by-default diagnostic raw `data.accb.power.accum`, in Wh, with `delta` in the `raw_delta` attribute. It retains its last value when the counter is missing or power becomes unavailable. |
| Gateway identity | Observed `deviceId` is added to the HA device as its serial number; it does not identify model or firmware. |
| Demo power and energy | Synthetic values from the separate test broker, not real system measurements. |

Per-inverter records have been observed but are not exposed: their identity,
units and cadence are unverified. No cloud API, system controls, consumption,
grid, battery or per-inverter sensors are supported by this integration.

## Run locally

Requirements: Docker with Compose. The development stack uses Home Assistant
2026.11.1, a private Mosquitto broker and a synthetic publisher. It stores
disposable HA configuration in a Docker volume, not in your existing HA config.

```sh
docker compose up -d
```

Open [http://localhost:8123](http://localhost:8123), complete onboarding, then:

1. Add the **MQTT** integration using broker `mqtt` and port `1883`; leave
   credentials blank. This is only used by synthetic demo mode.
2. Add **Qcells** under Devices & services and choose **Synthetic demo**.
   The two demo sensors should update within 10 seconds. This regular stack
   does not connect to a real gateway; the automated smoke test defaults to
   sanitized synthetic live data unless `QCELLS_GATEWAY_HOST` is set.
3. Optionally select **Qcells Demo Solar energy** as a solar source under
   Settings > Dashboards > Energy. Values are synthetic; never use them as
   real production statistics.

Home Assistant is exposed only on localhost. The anonymous test broker is
reachable only inside the Compose network. To stop the stack without losing
its demo configuration, run `docker compose down`. To discard **only this
project's disposable Compose volumes**, run `docker compose down --volumes`.

## Tests

```sh
python3 -m unittest discover -s tests -p 'test_*.py'
docker compose config -q
python3 tests/ha_smoke.py
```

CI also runs Home Assistant smoke validation, Ruff and Hassfest. Tests use
synthetic data and do not access the home network. The disposable HA smoke
test checks the estimated and accumulator-based energy metadata, accumulation,
reset handling, outage recovery and restoration after an HA restart. HACS validation is
temporarily commented out because its action requires a public repository;
re-enable it when preparing for HACS publication. To verify the direct live
path against a gateway from an isolated disposable HA instance, run this from a
network-connected development host:

```sh
QCELLS_GATEWAY_HOST=your-gateway-host python3 tests/ha_smoke.py
```

The test uses anonymous read-only MQTT, waits for a valid power update, and
confirms the gateway sensor remains live when the test HA broker is stopped.
The disposable Compose project and its volume are removed on exit; sensor
history is excluded and no payload values are logged.

## Real-device telemetry

A read-only observation found `ems/md/comp` JSON with
`data.accb.power.total`, `accum` and `delta` fields. A subsequent live test
showed the HA **Gateway reported solar power** reading agreeing with the
Qcells app's 5.1 kW production value, allowing for W-to-kW rounding. This
single comparison is not a full calibration. The topic was observed roughly
once per minute; the sensor becomes unavailable after 150 seconds without a
valid update. It listens
through its own anonymous MQTT connection configured with the gateway host and
port. Add the **Qcells** integration, choose **Read-only gateway telemetry**,
and enter those values; it does not require or change Home Assistant's MQTT
broker. Messages with retained, stale, future-skewed or non-increasing top-level
Unix-second timestamps are ignored. A reading expires 150 seconds after its
gateway timestamp, and timestamps may be at most 30 seconds ahead of Home
Assistant's clock. If readings remain unavailable, verify both clocks.

The included test broker is separate from the gateway and serves only demo
mode and synthetic test traffic. Do not change production HA's broker or point
the synthetic demo at the gateway. Live power telemetry is read-only and expires
when messages stop; malformed payloads are ignored. Do not publish commands,
store real payloads or commit serial numbers, credentials or other identifying
information. Restrict anonymous unencrypted MQTT to trusted networks.

A later read-only `ems/md/mi` report confirmed `data.count` and the
`data.microInverter` array both contain 44 entries, matching the app's reported
device count. The per-inverter records have numeric `watt` and
`energy.accum`/`delta` fields, but per-inverter identity mapping, units and
report cadence are not verified, so no per-inverter or inverter-array energy
sensors are exposed. A prior 8-minute observation saw no report, so do not
assume a short cadence. A nearby aggregate power reading was plausible but not
simultaneous with the inverter report; this does not calibrate either field.
The `ems/md/comp` `accum`/`delta` fields are used by the gateway energy sensors
described below, while the raw counter remains a disabled-by-default diagnostic
sensor. The reset cadence remains unverified. Compare simultaneous readings
with the Qcells app and other trusted data before relying on production values.

## Estimated solar energy

Live mode automatically creates **Estimated solar energy**, **Estimated solar
energy today**, and **Estimated solar energy this month** on the Qcells Gateway
device. No Integral or Utility Meter helper is required. The cumulative sensor
and both summaries are in kWh with device class `energy` and state class
`total_increasing`. Daily and monthly summaries reset at local midnight and
the start of the local month.

To install an update, copy `custom_components/qcells` to Home Assistant's
`custom_components/qcells` and restart HA. Keep the existing live Qcells
configuration. In **Settings > Devices & services > Qcells**, check that all
three estimates and the three gateway energy entities appear, and that
**Gateway reported solar power** still updates.
In **Developer Tools > States**, check their kWh metadata and confirm that
the total increases after two live readings. Compare its change over time with
the Qcells app, allowing for sampling and rounding differences.

In **Settings > Dashboards > Energy**, add a **Solar production** source and
select the integration's cumulative **Estimated solar energy**. View daily and
monthly statistics in the Energy dashboard; statistics can take time to appear.
Do not add both this sensor and an old helper as solar sources, or production
will be counted twice.

On first setup, all three estimates start at zero. The first valid power reading
establishes a baseline; only the next continuous valid reading can add energy.
The first daily and monthly summaries are therefore partial until their next
respective rollover; later periods can also be incomplete if readings are
missing. No earlier production is backfilled because the integration has no
continuous power samples before setup. Gateway counter-derived energy is
described separately below.

The estimate uses trapezoidal integration between successive valid W readings
less than 150 seconds apart. It does not bridge rejected readings, disconnects,
stale intervals, HA restart or downtime. Totals are stored locally and restored
after restart, but estimating resumes only after two new continuous valid
readings. Disconnected periods and other unknown intervals are omitted.
Gateway timestamps slightly ahead of HA are clamped to receipt time for the
estimate. Estimate entities remain available with their last totals while
power is unavailable.
Calendar summaries use HA's configured time zone. Measurements can be delayed
or missing and power interpolation is approximate: this is not a measured
meter or billing value. No past Qcells app history is imported. Removing the
live integration deletes its stored estimates.

If you previously created an Integral helper, it and any Utility Meter helpers
remain separate and retain their own history. The new sensors start at zero;
their history is not migrated. Replace the old source in the Energy dashboard
if desired, then remove the old helpers only if you no longer need them.

Data source redundancy and cloud access are future work.

## Gateway accumulator solar energy

Live mode also creates **Gateway solar energy**, **Gateway solar energy
today**, and **Gateway solar energy this month**. These entities use the
gateway's `data.accb.power.accum` value, convert its observed Wh units to kWh,
and normalize counter decreases so a reset does not reduce the lifetime total.
All three have device class `energy`, state class `total_increasing`, and are
grouped on the Qcells Gateway device.

The first valid `accum` reading establishes a baseline; it does not add previous
production. On each later valid report, the difference between the current and
previous counter is added. If the counter decreased, the new post-reset value
is treated as production since the reset. The last counter and normalized
totals are persisted, so reloads and Home Assistant restarts continue from the
stored anchor. If `accum` is absent from a message, valid power telemetry still
updates the estimated sensors, while the gateway energy entities retain their
last values.

Daily and monthly gateway entities reset at Home Assistant's configured local
calendar boundaries. Each accepted increment is assigned to the local day and
month of the report that carried it. A one-minute report crossing a boundary can
therefore assign the complete increment to the next period. If the gateway
resets while Home Assistant is offline, production before that reset cannot be
reconstructed from the post-reset counter. The gateway counter's reset cadence
has not yet been verified, so no midnight, daily, or other fixed reset is
assumed.

The reported `delta` field remains available on the raw diagnostic counter as
`raw_delta`. It is not added again when `accum` is present, because the
observation showed that `accum` already grows by `delta`.

In **Settings > Dashboards > Energy**, select **Gateway solar energy** when the
gateway counter is the preferred production source, or keep the existing
**Estimated solar energy** source. Do not select both as solar production:
they describe the same production in different ways and would double-count it.
Existing estimated entity IDs and statistics are preserved; installations that
already use them are not migrated automatically. The three gateway energy
entities start at zero at first observation and do not backfill history.

## Install with HACS or Marketplace

This integration is available as a public custom repository; it is not yet in
the default HACS/Marketplace catalog. Install HACS on Home Assistant 2026.10 or
earlier. On Home Assistant 2026.11 or later, use the built-in Marketplace
under **Settings > Marketplace**.

[![Open this repository in your Home Assistant Marketplace or HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=mknippenberg&repository=qcells-ha-int&category=integration)

Alternatively, add it manually:

1. Open **Settings > Marketplace** on Home Assistant 2026.11 or later, or HACS
   on an older release, and choose **Add from link** / **Custom repositories**.
2. Enter `https://github.com/mknippenberg/qcells-ha-int` and select
   **Integration** as the category.
3. Select the latest release, install it, and restart Home Assistant if
   Marketplace or HACS requests it.
4. Open **Settings > Devices & services**, choose **Add integration**, and add
   **Qcells**. Choose **Synthetic demo** for testing or
   **Read-only gateway telemetry** for a real gateway.

Custom-repository installation requires a GitHub connection in the Marketplace.
Future releases appear in the normal Home Assistant update flow, so the
repository does not need to be added again. Keep the existing Qcells
configuration and stored data when updating.

Synthetic demo mode uses the configured Home Assistant MQTT integration and is
intended for the included test broker. Live mode connects independently to the
gateway host configured in the Qcells flow, without using or replacing Home
Assistant's MQTT broker. Its compatibility and measurement limitations are
described above.

For a manual installation, download a chosen GitHub release, copy its
`custom_components/qcells` directory into Home Assistant's `custom_components`
directory, and restart Home Assistant. Do not copy the repository root.

Default-catalog inclusion is separate and will be submitted later. That process
requires passing Marketplace/HACS validation and Hassfest, a full release,
repository topics, and a submission to `hacs/default`. See the
[catalog guide](https://contributors.home-assistant.io/marketplace/guides/catalog/).

## Optional hardware CI

Hardware checks are deliberately not configured in pull-request workflows.
If added later, run them manually from a protected environment, use restricted
Tailscale credentials, never expose home-network access or secrets to untrusted
pull requests, and keep the normal test suite independent of the gateway.

## Gateway counter and identity (observed)

A 5-minute read-only sample of a real gateway showed `ems/md/comp` carrying
`data.accb.power.total` (W), `data.accb.power.accum` and `data.accb.power.delta`,
plus top-level `deviceId`, `siteId`, `version` and `rev`. `delta` is about
`total` x 60 s in Wh (e.g. 1.4 kW gave about 24), and `accum` grew by `delta`
each report, so both are Wh. `accum` was small (hundreds of Wh), suggesting a
daily counter, but its reset time is unverified. The payload has no model or
firmware field; `version` is not treated as firmware.

The disabled-by-default diagnostic **Gateway energy counter** (Wh, `energy`,
`total_increasing`) exposes `accum`. The Qcells Gateway device gets `deviceId`
as its serial number. Do not commit it. The reset-normalized **Gateway solar
energy** entities are separate from this raw diagnostic. Choose either gateway
energy or estimated energy as the Energy Dashboard source after comparing them,
but do not select both. One gateway per Home Assistant instance is supported.

To re-run the read-only sampler (prints key paths, types, counter values and
string lengths only, never string values), install the dev dependency first:

```sh
python3 -m pip install --group dev
python3 dev/sample_gateway.py GATEWAY_HOST 1883 300
```
