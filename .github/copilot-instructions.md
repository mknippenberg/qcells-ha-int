# Qcells Home Assistant Integration

This is a Home Assistant custom component for Qcells solar panels. It supports both demo mode (synthetic data) and live mode (real gateway telemetry via MQTT).

## Key Features

- **MQTT Communication**: Uses MQTT for communication with gateway devices
- **Dual Mode Support**: Demo mode with synthetic data and live mode with real telemetry
- **Energy Estimation**: Implements trapezoidal integration from power readings for energy estimation
- **Timezone Handling**: Uses zoneinfo for timezone management
- **Data Persistence**: Stores energy estimates using Home Assistant's storage system

## Architecture

The integration consists of several key files:
- `__init__.py`: Integration setup and teardown logic
- `sensor.py`: Core implementation with sensor entities and MQTT handling
- `const.py`: Constants used throughout the integration
- `energy.py`: Energy estimation logic using trapezoidal integration
- `demo_payload.py`: Parsing of demo payload data
- `live_payload.py`: Parsing of live gateway telemetry

## Development Practices

- Uses async/await patterns typical of Home Assistant integrations
- Implements unit tests with Python unittest framework
- Integration testing uses Docker Compose

## Build, Test, and Lint Commands

### Setup
```bash
# Install dependencies
pip install -e .
```

### Tests
```bash
# Run all tests
python -m pytest tests/

# Run a specific test file
python -m pytest tests/ha_smoke.py

# Run a specific test class or method
python -m pytest tests/ha_smoke.py::TestSmoke::test_setup
```

### Linting
```bash
# Run ruff linter
ruff check .
```

## Key Conventions

1. **Energy Estimation**: Uses trapezoidal integration in `energy.py` to calculate energy from power readings over time intervals
2. **MQTT Handling**: 
   - Demo mode uses HA's MQTT integration for synthetic data
   - Live mode establishes a separate connection using aiomqtt library
3. **Data Persistence**: Energy estimates are persisted using Home Assistant's Store class
4. **Timezone Management**: Uses zoneinfo for proper timezone handling with datetime operations
5. **Entity Structure**:
   - Demo sensors: `DemoSensor` with synthetic power and energy values
   - Live sensors: 
     - `EnergySensor` for total, daily, and monthly estimates
     - `GatewayCounterSensor` for raw gateway counter values
     - `LivePowerSensor` for real-time power readings from separate MQTT connection

## Integration with AI Assistant Configs

This repository includes:
- `.cursorrules`: Configuration for Cursor editor
- `CLAUDE.md`: Documentation for Claude AI assistant