#!/bin/sh
set -eu

energy_wh=0
gateway_energy_wh=0
while true; do
  # 360 W for 10 seconds represents 1 Wh of synthetic production.
  energy_wh=$((energy_wh + 1))
  energy_kwh="$(printf '%d.%03d' "$((energy_wh / 1000))" "$((energy_wh % 1000))")"
  if ! mosquitto_pub -h mqtt -t qcells_demo/telemetry \
    -m "{\"power_w\":360,\"energy_kwh\":$energy_kwh}"; then
    echo "Demo MQTT publication failed; retrying" >&2
  fi
  timestamp="$(date +%s)"
  gateway_energy_wh=$((gateway_energy_wh + 12))
  if ! mosquitto_pub -h mqtt -t ems/md/comp \
    -m "{\"timestamp\":$timestamp,\"data\":{\"accb\":{\"power\":{\"total\":4200,\"accum\":$gateway_energy_wh,\"delta\":12}}}}"; then
    echo "Synthetic gateway MQTT publication failed; retrying" >&2
  fi
  sleep 10
done
