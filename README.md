# Qcells Home Assistant integration

This repository is an **experimental integration**. Its synthetic demo mode
creates clearly labelled demo solar sensors. Its preliminary live mode connects
directly to the configured gateway using a separate anonymous MQTT client and
reads only its reported total power. It does not control a Qcells system.
Gateway identity and energy counter semantics are not verified; live energy
and per-inverter sensors are not exposed.

For versioning, PR title conventions, and the manual release procedure, see
[Versioning and releases](RELEASE.md).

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
test also creates the native Integral helper, checks kWh metadata, accumulation,
outage recovery and restoration after an HA restart. HACS validation is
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
the synthetic demo at the gateway. Live telemetry is read-only and expires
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
The `ems/md/comp` `accum`/`delta` fields are also not exposed as energy sensors:
their units and reset behavior are unknown. Compare simultaneous readings and
verify energy counter semantics before using values for long-term statistics.

## Estimated solar energy

The live integration supplies power, not a verified energy counter. Use Home
Assistant's native [Integral helper](https://www.home-assistant.io/integrations/integration/)
to estimate cumulative production in kWh from that power:

1. Make sure **Gateway reported solar power** is receiving live values in W.
2. Go to **Settings > Devices & services > Helpers > Create helper > Integral**.
3. Name it **Qcells estimated solar energy**, select **Gateway reported solar
   power** as input, choose **Trapezoidal** for the method, **k (kilo)** for
   the metric prefix and **hours** for integration time. Set precision to 3
   or more decimal places. Leave max sub-interval unset or zero and save.
4. Once readings arrive, check the helper in **Developer Tools > States**:
   it should show kWh, device class `energy`, and state class `total`.

Trapezoidal integration estimates between received samples; it does not
integrate across an unavailable or unknown source interval. The helper
restores its accumulated total after an HA restart, but cannot recover
production while HA or the gateway is unavailable. The live sensor may remain
available for up to 150 seconds after its last valid gateway timestamp; samples
that are missing, delayed or rejected, and intervals at the edge of a gap, can
make the estimate incomplete or inaccurate. It is not a measured meter or
billing value.

To see daily and monthly estimates in the
[Energy dashboard](https://www.home-assistant.io/docs/energy/):

1. Open **Settings > Dashboards > Energy**, add a **Solar production** source,
   select **Qcells estimated solar energy**, and save.
2. Open the **Energy** dashboard and use its date controls to select a day or
   month. Statistics may take time to appear. The helper starts accumulating
   only after setup; no Qcells app history is imported.

Optional: to show current daily or monthly totals as separate entities, create
two **Utility Meter** helpers under **Settings > Devices & services > Helpers**.
For each, select **Qcells estimated solar energy** as the input, name it as an
estimate, and choose the **Daily** or **Monthly** reset cycle. Leave tariffs
empty, **Delta values**, **Net consumption**, and **Periodically resetting**
off. These helpers are not needed for the Energy dashboard. Their first
periods are partial, and they inherit the estimate's gaps and inaccuracies.
See the [Utility Meter documentation](https://www.home-assistant.io/integrations/utility_meter/).

Data source redundancy and cloud access are future work.

## HACS

For personal use, an integration can be installed manually by copying its
`custom_components/qcells` directory into Home Assistant's corresponding
directory, then restarting. Synthetic demo mode uses the configured Home
Assistant MQTT integration and is intended for the included test broker.
Preliminary live mode connects independently to the gateway host configured in
the Qcells flow, without using or replacing Home Assistant's MQTT broker. It
currently exposes only the gateway power reading; it remains experimental and
is not production-ready.

After publication, a public GitHub repository can also be added to HACS as a
custom repository. Inclusion in the HACS default catalog is separate: it
requires, among other things, passing HACS and Hassfest validation, a full
GitHub release, a recognized open-source license, appropriate brand assets,
and a submission to `hacs/default`. No catalog submission or release has been
made. See the [integration requirements](https://hacs.xyz/docs/publish/integration/)
and [default inclusion guide](https://hacs.xyz/docs/publish/include/).
This repository is currently private; making it public is a separate decision
and is required for the default HACS catalog.

## Optional hardware CI

Hardware checks are deliberately not configured in pull-request workflows.
If added later, run them manually from a protected environment, use restricted
Tailscale credentials, never expose home-network access or secrets to untrusted
pull requests, and keep the normal test suite independent of the gateway.
