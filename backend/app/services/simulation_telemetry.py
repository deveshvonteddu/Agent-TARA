"""Persist explicit simulation frames, never fabricate a physical meter attribution."""
import json
from datetime import datetime, timezone
from app.models.models import ElectricityTelemetry


def persist_electricity_step(db, frame):
    state = frame['state']
    features = {
        'global_active_power_kw': state['active_power_kw'],
        'global_reactive_power_kvar': state['reactive_power_kvar'],
        'voltage_v': state['voltage_v'], 'current_a': state['current_a'],
        'power_factor': state['power_factor'], 'frequency_hz': state['frequency_hz'],
        'thd_percent': state['thd_percent'], 'substation_temp_c': state['substation_temp_c'],
        '_simulation': {'source': 'integrated electricity simulator',
                        'scenario_id': frame['scenario']['id'], 'step': frame['step']},
    }
    observation = ElectricityTelemetry(
        # Scenario-scoped simulation is deliberately not attributed to a real asset.
        asset_id=None, timestamp=datetime.now(timezone.utc), is_simulated=True,
        global_active_power=state['active_power_kw'],
        global_reactive_power=state['reactive_power_kvar'], voltage=state['voltage_v'],
        global_intensity=state['current_a'], model_features=json.dumps(features),
        # Scenario severity is not a measured anomaly detector result.
        anomaly_flag=False, anomaly_details='Simulation observation; anomaly detection not executed.',
    )
    try:
        db.add(observation)
        db.commit()
    except Exception:
        db.rollback()
        raise
