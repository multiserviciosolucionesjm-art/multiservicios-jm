import uuid
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.database import get_db, ChatMessage, ConversationSession
from app.agents.orchestrator import MultiAgentOrchestrator
from app.security import verify_admin_access

router = APIRouter(
    prefix="/api/chat",
    tags=["Chat"],
    dependencies=[Depends(verify_admin_access)],
)

class ChatRequest(BaseModel):
    session_id: str = None
    message: str
    channel: str = "web"

class ResetRequest(BaseModel):
    session_id: str

@router.post("")
async def send_message(req: ChatRequest, db: Session = Depends(get_db)):
    session_id = req.session_id or str(uuid.uuid4())
    if not req.message.strip():
        raise HTTPException(status_code=400, detail="El mensaje no puede estar vacío")

    result = await MultiAgentOrchestrator.process_user_message(
        db=db,
        session_id=session_id,
        user_message=req.message.strip(),
        channel=req.channel
    )
    return result

@router.get("/history/{session_id}")
def get_history(session_id: str, db: Session = Depends(get_db)):
    messages = db.query(ChatMessage).filter(
        ChatMessage.session_id == session_id
    ).order_by(ChatMessage.timestamp.asc()).all()
    
    session = db.query(ConversationSession).filter(
        ConversationSession.session_id == session_id
    ).first()

    return {
        "session_id": session_id,
        "current_agent": session.current_agent if session else "centralizer",
        "messages": [
            {
                "id": m.id,
                "sender": m.sender,
                "text": m.text,
                "timestamp": m.timestamp.strftime("%H:%M")
            }
            for m in messages
        ]
    }

@router.post("/reset")
def reset_session(req: ResetRequest, db: Session = Depends(get_db)):
    db.query(ChatMessage).filter(ChatMessage.session_id == req.session_id).delete()
    db.query(ConversationSession).filter(ConversationSession.session_id == req.session_id).delete()
    db.commit()
    return {"status": "ok", "message": "Sesión reiniciada con éxito"}
