from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import Dict, Any

from app.database.session import get_db
from app.schemas.schemas import AssistantChatRequest, AssistantChatResponse
from app.services.ai_assistant import ai_assistant

router = APIRouter(prefix="/assistant", tags=["TARA AI Assistant"])

@router.get("/status")
async def get_assistant_status() -> Dict[str, Any]:
    """
    Returns real-time operational status, configured provider, and active model.
    Performs genuine connectivity health checks and never exposes API keys or secrets.
    """
    return await ai_assistant.check_status()

@router.post("/chat", response_model=AssistantChatResponse)
async def chat_with_assistant(
    req: AssistantChatRequest,
    db: Session = Depends(get_db)
):
    """
    Context-grounded cybersecurity AI assistant.
    Uses configured LLM or transparent deterministic OT rules engine.
    """
    res = await ai_assistant.generate_response(
        prompt=req.prompt,
        db=db,
        finding_id=req.finding_id,
        asset_id=req.asset_id,
        context_type=req.context_type or "general",
        history=req.history
    )
    return AssistantChatResponse(**res)
