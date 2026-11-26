# Qcells Home Assistant integration

This repository is an **experimental bootstrap**, not yet a working Qcells
integration. Its demo mode reads synthetic MQTT messages and creates clearly
labelled demo solar sensors. It does not read or control a real Qcells system.
The combiner's MQTT topic formats, identity, units and counter semantics still
need to be verified before real data can be supported.

## Run locally

Requirements: Docker with Compose. The development stack uses Home Assistant
2026.11.1, a private Mosquitto broker and a synthetic publisher. It stores
disposable HA configuration in a Docker volume, not in your existing HA config.

```sh
docker compose up -d
```

Open [http://localhost:8123](http://localhost:8123), complete onboarding, then:

1. Add the **MQTT** integration using broker `mqtt` and port `1883`; leave
   credentials blank.
2. Add **Qcells** under Devices & services and confirm the demo-only setup.
   The two demo sensors should update within 10 seconds. Only the demo broker
   is supported in this version.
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

CI also runs Home Assistant smoke validation, Ruff, Hassfest and HACS
validation. All CI tests use synthetic data, not the home network. The HACS
action requires a public repository and fails while this repository is private;
it cannot be validated by that action until publication is explicitly chosen.

## Real-device discovery

A limited read-only check of the suspected gateway found an anonymous MQTT
listener. This does not confirm the device identity, nor establish usable
solar readings. Before supporting it, identify topics, payload formats, units,
update rates, availability and cumulative energy reset semantics; compare
against the Qcells app. Do not publish commands, store real payloads or commit
serial numbers, credentials or other identifying information. Anonymous
unencrypted MQTT should be restricted to trusted networks.

The test broker is separate from the gateway and the demo topic is invented.
Do not point the demo at the gateway or switch your production HA MQTT broker
to the gateway. A later real-device implementation must accommodate an
existing HA MQTT broker without requiring it to be replaced.

For the separate live-device follow-up:

1. Confirm the gateway's identity without changing its configuration.
2. Observe MQTT messages read-only, preferably while solar generation is
   changing. Record only sanitized topics and payload structure; do not publish
   commands or commit raw messages.
3. Compare candidate power values and units with the Qcells app at matching
   times. Check whether a cumulative energy value exists and determine its
   units, update frequency and reset behavior before using it as a counter.
4. If the mapping cannot be verified, keep live sensors unavailable rather
   than treating demo or guessed data as real production.

Once a trustworthy cumulative production counter is known, it can become an
Energy-compatible sensor. If only power is available, the
[Integral helper](https://www.home-assistant.io/integrations/integration/)
can produce a clearly labelled estimate. Home Assistant's
[Energy dashboard](https://www.home-assistant.io/docs/energy/) provides
daily and monthly views from its recorded statistics; it does not automatically
import past Qcells app history. Data source redundancy and cloud access are
future work.

## HACS

For personal use, an integration can be installed manually by copying its
`custom_components/qcells` directory into Home Assistant's corresponding
directory, then restarting. This demo currently requires an MQTT integration
pointing to the synthetic broker; it is not suitable for an existing production
broker or for real Qcells data.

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
