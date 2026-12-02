"""Actual simulation API to isolated SQL database to chart history contracts."""
import json
from copy import deepcopy
import pytest
from test_simulation_api import system, SIM, engine_snapshot
from app.models.models import ElectricityTelemetry, WaterTelemetry, Asset


@pytest.mark.parametrize('scenario', ['nominal_electricity', 'undervoltage_sag', 'frequency_instability', 'overcurrent_spike'])
def test_explicit_step_persists_exact_frame_and_history(system, scenario):
    client, engine, sessions, _ = system
    # Works without inventory or historical migration. Never impersonates a physical meter.
    with sessions() as db:
        db.query(Asset).delete(); db.commit()
    water = deepcopy(engine.water_state)
    client.post(SIM + '/select/' + scenario)
    frames = []
    for tick in range(1, 5):
        response = client.post(SIM + '/step')
        assert response.status_code == 200
        frame = response.json(); frames.append(frame)
        assert frame['step'] == tick and engine.step_counter == tick
        with sessions() as db:
            assert db.query(ElectricityTelemetry).count() == tick
            assert db.query(WaterTelemetry).count() == 0
            row = db.query(ElectricityTelemetry).order_by(ElectricityTelemetry.id.desc()).first()
            assert row.asset_id is None and row.is_simulated
            assert row.simulation_scenario_id == scenario
            assert row.global_active_power == frame['state']['active_power_kw']
            assert row.voltage == frame['state']['voltage_v']
            assert row.global_intensity == frame['state']['current_a']
            assert row.global_reactive_power == frame['state']['reactive_power_kvar']
            assert row.frequency_hz == frame['state']['frequency_hz']
            assert json.loads(row.model_features)['_simulation']['step'] == tick
        history = client.get('/api/telemetry/electricity').json()
        assert len(history) == tick
        assert history[0]['frequency_hz'] == frame['state']['frequency_hz']
        assert history[0]['simulation_scenario_id'] == scenario
        assert client.get(SIM + '/state').json() == frame
    if scenario == 'undervoltage_sag':
        assert frames[-1]['state']['voltage_v'] < frames[0]['state']['voltage_v']
    if scenario == 'frequency_instability':
        assert len({f['state']['frequency_hz'] for f in frames}) > 1
    if scenario == 'overcurrent_spike':
        assert frames[-1]['state']['current_a'] > frames[0]['state']['current_a']
    summary = client.get('/api/dashboard/summary').json()['electricity_monitoring']
    assert summary['has_data'] and summary['latest_kw'] == frames[-1]['state']['active_power_kw']
    assert summary['source_label'] == 'Scenario simulation (not a physical meter)'
    trend = client.get('/api/dashboard/trends').json()['electricity_trend']
    assert [r['power_kw'] for r in trend] == [f['state']['active_power_kw'] for f in frames]
    assert engine.water_state == water


def test_nonstep_operations_are_readonly_and_water_never_writes_electricity(system):
    client, engine, sessions, snapshot = system
    original_db = snapshot()
    client.post(SIM + '/select/nominal_electricity')
    before = engine_snapshot(engine)
    for _ in range(3):
        assert client.get(SIM + '/state').status_code == 200
        assert client.get('/api/telemetry/electricity').json() == []
        assert client.get('/api/dashboard/trends').json()['electricity_trend'] == []
        assert client.get('/api/dashboard/summary').status_code == 200
    assert engine_snapshot(engine) == before
    for action in ['pause', 'resume', 'trip_breaker', 'close_breaker', 'reset']:
        assert client.post(SIM + '/control', json={'action': action}).json()['step'] == 0
        assert engine.step_counter == 0
        assert snapshot() == original_db
    assert engine.snapshot()['state'] == before[0]['state']
    client.post(SIM + '/select/nominal_water')
    electricity = deepcopy(engine.electricity_state)
    assert client.post(SIM + '/step').json()['step'] == 1
    assert engine.electricity_state == electricity and snapshot() == original_db


def test_overview_uses_newest_history_window(system):
    client, engine, _, _ = system
    client.post(SIM + '/select/nominal_electricity')
    frames = [client.post(SIM + '/step').json() for _ in range(33)]
    trend = client.get('/api/dashboard/trends').json()['electricity_trend']
    assert len(trend) == 30
    assert [t['power_kw'] for t in trend] == [f['state']['active_power_kw'] for f in frames[-30:]]


def test_legacy_frequency_is_not_fabricated():
    for payload in [None, '{}', '[]', 'broken', '{"frequency_hz": "50"}', '{"frequency_hz": NaN}']:
        row = ElectricityTelemetry(model_features=payload)
        assert row.frequency_hz is None and row.simulation_scenario_id is None
