import pytest
from app.simulations.engine import (
    simulation_engine,
    WATER_SCENARIOS,
    ELECTRICITY_SCENARIOS
)

def test_all_scenarios_count_and_metadata():
    assert len(WATER_SCENARIOS) == 15, "Must implement exactly 15 Water Scenarios"
    assert len(ELECTRICITY_SCENARIOS) == 13, "Must implement exactly 13 Electricity Scenarios"

    for scen_id, s in WATER_SCENARIOS.items():
        assert s["domain"] == "Water"
        assert "risk_score" in s
        assert "timeline" in s
        assert len(s["timeline"]) > 0

    for scen_id, s in ELECTRICITY_SCENARIOS.items():
        assert s["domain"] == "Electricity"
        assert "risk_score" in s
        assert "timeline" in s
        assert len(s["timeline"]) > 0

def test_simulation_engine_step_and_controls():
    engine = simulation_engine
    engine.set_scenario("nominal_water")
    
    state1 = engine.step()
    assert state1["domain"] == "water"
    assert state1["scenario"]["id"] == "nominal_water"
    assert "water_level_m" in state1["state"]
    assert "presentation" in state1

    # Switch to electricity scenario
    engine.set_scenario("overvoltage_surge")
    state2 = engine.step()
    assert state2["domain"] == "electricity"
    assert state2["scenario"]["id"] == "overvoltage_surge"
    assert "voltage_v" in state2["state"]

    # Test control action
    state3 = engine.apply_control("trip_breaker")
    assert state3["state"]["breaker_status"] == "TRIPPED"
    assert state3["state"]["active_power_kw"] == 0.0

    state4 = engine.apply_control("close_breaker")
    assert state4["state"]["breaker_status"] == "CLOSED"
