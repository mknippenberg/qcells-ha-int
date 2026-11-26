# Qcells Home Assistant integration

This repository is an **experimental integration**. Its synthetic demo mode
creates clearly labelled demo solar sensors. Its preliminary live mode connects
directly to the configured gateway using a separate anonymous MQTT client and
reads only its reported total power. It does not control a Qcells system.
Gateway identity and energy counter semantics are not verified; live energy
and per-inverter sensors are not exposed.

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
synthetic data and do not access the home network. HACS validation is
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
`data.accb.power.total`, `accum` and `delta` fields. The `total` value was
roughly 4,030–4,405 while the Qcells app showed 4.2 kW around the same time,
but the samples were not simultaneous. The **Gateway reported solar power**
sensor therefore exposes `total` as a preliminary watt reading, not a
confirmed calibration. The topic was observed roughly once per minute; the
sensor becomes unavailable after 150 seconds without a valid update. It listens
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

If only power is verified, the
[Integral helper](https://www.home-assistant.io/integrations/integration/)
can produce a clearly labelled estimate. Home Assistant's
[Energy dashboard](https://www.home-assistant.io/docs/energy/) provides
daily and monthly views from its recorded statistics; it does not automatically
import past Qcells app history. Data source redundancy and cloud access are
future work.

## HACS

For personal use, an integration can be installed manually by copying its
`custom_components/qcells` directory into Home Assistant's corresponding
directory, then restarting. Synthetic demo mode uses the configured Home
Assistant MQTT integration and is intended for the included test broker.
Preliminary live mode connects independently to the gateway host configured in
the Qcells flow, without using or replacing Home Assistant's MQTT broker. It
currently exposes only the unverified gateway power reading; it is not
production-ready.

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
