"""
TARA Physical Infrastructure Simulation Router
Provides REST endpoints for 15 Water and 13 Electricity scenarios,
live state telemetry, control actuation, and presentation playback mode.
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from typing import Any, Optional
from app.services.simulation_lab import standalone_lab_status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.services.simulation_telemetry import persist_electricity_step

from app.simulations.engine import (
    simulation_engine,
    WATER_SCENARIOS,
    ELECTRICITY_SCENARIOS
)

async def reject_asset_scope(request: Request):
    payload = None
    if request.method == "POST" and request.headers.get("content-type", "").startswith("application/json"):
        if await request.body():
            try:
                payload = await request.json()
            except ValueError as exc:
                raise HTTPException(status_code=422, detail="Invalid simulation request body.") from exc
    if "asset_id" in request.query_params or (isinstance(payload, dict) and "asset_id" in payload):
        raise HTTPException(status_code=422, detail="The simulator is scenario-scoped and does not accept an asset ID.")


router = APIRouter(prefix="/simulations", tags=["Industrial Simulation Engine"], dependencies=[Depends(reject_asset_scope)])

class ControlActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: str # pause, resume, reset, trip_breaker, close_breaker, throttle_pump, close_valve, open_valve
    value: Optional[Any] = None

@router.get("/scenarios")
def list_all_scenarios():
    """List all 15 water scenarios and 13 electricity scenarios with metadata."""
    state = simulation_engine.snapshot()
    return {
        "water_scenarios": list(WATER_SCENARIOS.values()),
        "electricity_scenarios": list(ELECTRICITY_SCENARIOS.values()),
        "active_scenario_id": state["scenario"]["id"],
        "active_domain": state["domain"],
        "total_count": len(WATER_SCENARIOS) + len(ELECTRICITY_SCENARIOS),
        "standalone_lab": standalone_lab_status()
    }

@router.get("/state")
def get_simulation_state():
    """Get current physical telemetry, SVG states, and presentation timeline event."""
    return simulation_engine.snapshot()

@router.post("/select/{scenario_id}")
def select_scenario(scenario_id: str):
    """Switch active scenario and reset physics engines."""
    try:
        return simulation_engine.set_scenario(scenario_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

@router.post("/step")
def step_simulation(db: Session = Depends(get_db)):
    """Step forward by 1 tick."""
    frame = simulation_engine.step()
    if frame["domain"] == "electricity":
        persist_electricity_step(db, frame)
    return frame

@router.post("/control")
def execute_control(req: ControlActionRequest):
    """Execute manual intervention or presentation playback control."""
    try:
        return simulation_engine.apply_control(req.action, req.value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
