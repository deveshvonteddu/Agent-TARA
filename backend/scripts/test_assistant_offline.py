import os
import asyncio

os.environ["LLM_PROVIDER"] = "none"
os.environ["GEMINI_API_KEY"] = ""

from app.services.ai_assistant import ai_assistant
from app.database.session import SessionLocal

db = SessionLocal()
print("[1] Calling generate_response...")
res = asyncio.run(ai_assistant.generate_response(prompt="What features are available in the TARA platform?", db=db))
print("[2] Success! Source type:", res.get("source_type"))
print("[3] Response preview:", res.get("response")[:100])
