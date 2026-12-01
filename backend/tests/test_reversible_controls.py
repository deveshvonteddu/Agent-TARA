import random
from copy import deepcopy
import pytest
from test_simulation_api import system, SIM

@pytest.mark.parametrize('scenario', ['nominal_water', 'pump_cavitation', 'overflow_surge'])
def test_reversible_controls(system, scenario):
    client, engine, _, _ = system
    initial = client.post(SIM+'/select/'+scenario).json()
    client.post(SIM+'/step')
    baseline = engine.snapshot()
    electricity = deepcopy(engine.electricity_state)
    rng = random.getstate()
    ticks = engine.step_counter
    def control(action, value=None):
        response = client.post(SIM+'/control', json={'action':action,'value':value})
        assert response.status_code == 200
        assert response.json()['step'] == baseline['step']
        assert engine.step_counter == ticks and random.getstate() == rng
        assert engine.electricity_state == electricity
        assert client.get(SIM+'/state').json() == response.json()
        return response.json()['state']
    assert control('close_valve')['valve_status'] == 'CLOSED'
    opened = control('open_valve')
    assert opened['valve_status'] == 'OPEN'
    assert opened['flow_rate_lps'] == baseline['state']['flow_rate_lps']
    assert control('throttle_pump',600)['pump_throttled'] is True
    control('throttle_pump',500)
    restored=control('restore_pump')
    for key in ('pump_rpm','pump_status','intake_flow_lps'):
        assert restored[key] == baseline['state'][key]
    assert restored['pump_throttled'] is False
    control('pause'); control('resume')
    reset=client.post(SIM+'/control',json={'action':'reset'}).json()
    assert reset['state']==initial['state'] and reset['step']==0
    client.post(SIM+'/select/nominal_electricity')
    before=engine.snapshot()
    assert client.post(SIM+'/control',json={'action':'restore_pump'}).status_code==422
    assert engine.snapshot()==before


def test_manual_overrides_survive_explicit_steps(system):
    client, engine, _, _ = system
    client.post(SIM+'/select/nominal_water')
    for action in ('close_valve','throttle_pump'):
        client.post(SIM+'/control',json={'action':action,'value':600})
    state=client.post(SIM+'/step').json()['state']
    assert state['valve_status']=='CLOSED' and state['flow_rate_lps']==0
    assert state['pump_rpm']==600 and state['pump_throttled']
