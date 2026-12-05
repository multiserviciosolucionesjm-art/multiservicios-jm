import json
import logging
import httpx
from fastapi import APIRouter, Request, Response, Depends, Query, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.config import (
    WHATSAPP_VERIFY_TOKEN,
    WHATSAPP_ACCESS_TOKEN,
    WHATSAPP_PHONE_NUMBER_ID,
    TELEGRAM_BOT_TOKEN
)
from app.agents.orchestrator import MultiAgentOrchestrator
from app.security import verify_meta_signature, verify_telegram_secret

logger = logging.getLogger("multiservicios_jm")
router = APIRouter(prefix="/api/webhook", tags=["Webhooks"])

# 1. VERIFICACIÓN DE WEBHOOK DE META (WHATSAPP CLOUD API)
@router.get("/whatsapp")
def verify_whatsapp_webhook(
    hub_mode: str = Query(None, alias="hub.mode"),
    hub_verify_token: str = Query(None, alias="hub.verify_token"),
    hub_challenge: str = Query(None, alias="hub.challenge")
):
    """
    Endpoint requerido por Meta para validar la URL del webhook en el panel de desarrolladores.
    """
    if hub_mode == "subscribe" and hub_verify_token == WHATSAPP_VERIFY_TOKEN:
        logger.info("Webhook de WhatsApp verificado con éxito")
        return Response(content=hub_challenge, media_type="text/plain")
    raise HTTPException(status_code=403, detail="Token de verificación inválido")

# 2. RECEPCIÓN DE MENSAJES DE WHATSAPP
@router.post("/whatsapp")
async def receive_whatsapp_message(request: Request, db: Session = Depends(get_db)):
    """
    Recibe mensajes entrantes de clientes a través de WhatsApp Cloud API (Meta).
    """
    raw_body = await verify_meta_signature(request)
    try:
        data = json.loads(raw_body)
        entries = data.get("entry", [])
        if not entries:
            return {"status": "no_entries"}
        changes = entries[0].get("changes", [])
        if not changes:
            return {"status": "no_changes"}
        value = changes[0].get("value", {})
        messages = value.get("messages", [])

        if not messages:
            return {"status": "no_messages"}

        msg_obj = messages[0]
        sender_phone = msg_obj.get("from")
        msg_type = msg_obj.get("type")

        if msg_type != "text":
            return {"status": "ignored_non_text"}

        text_body = msg_obj.get("text", {}).get("body", "").strip()
        if not text_body:
            return {"status": "empty_body"}

        session_id = f"wa_{sender_phone}"

        # Procesar a través del orquestador multi-agente
        result = await MultiAgentOrchestrator.process_user_message(
            db=db,
            session_id=session_id,
            user_message=text_body,
            channel="whatsapp"
        )

        # Enviar respuesta de vuelta a WhatsApp vía Meta Graph API
        if WHATSAPP_ACCESS_TOKEN and WHATSAPP_PHONE_NUMBER_ID:
            for m in result.get("messages", []):
                await send_whatsapp_message(
                    to_phone=sender_phone,
                    text=m["text"]
                )

        return {"status": "processed", "result": result}
    except Exception as e:
        logger.error(f"Error procesando mensaje de WhatsApp: {e}")
        return {"status": "error", "detail": str(e)}

async def send_whatsapp_message(to_phone: str, text: str):
    """Envía un mensaje saliente a través de WhatsApp Cloud API"""
    url = f"https://graph.facebook.com/v19.0/{WHATSAPP_PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {WHATSAPP_ACCESS_TOKEN}",
        "Content-Type": "application/json"
    }
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to_phone,
        "type": "text",
        "text": {"preview_url": False, "body": text}
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            res = await client.post(url, json=payload, headers=headers)
            if res.status_code != 200:
                logger.error(f"Error enviando mensaje a WhatsApp: {res.text}")
    except Exception as e:
        logger.error(f"Excepción al enviar WhatsApp: {e}")

# 3. WEBHOOK PARA TELEGRAM (OPCIONAL)
@router.post("/telegram")
async def receive_telegram_message(request: Request, db: Session = Depends(get_db)):
    verify_telegram_secret(request)
    try:
        data = await request.json()
        message = data.get("message", {})
        chat = message.get("chat", {})
        chat_id = chat.get("id")
        text = message.get("text", "").strip()

        if not chat_id or not text:
            return {"status": "ignored"}

        session_id = f"tg_{chat_id}"
        result = await MultiAgentOrchestrator.process_user_message(
            db=db,
            session_id=session_id,
            user_message=text,
            channel="telegram"
        )

        if TELEGRAM_BOT_TOKEN:
            for m in result.get("messages", []):
                tg_url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
                async with httpx.AsyncClient(timeout=10.0) as client:
                    await client.post(tg_url, json={"chat_id": chat_id, "text": m["text"]})

        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Error Telegram: {e}")
        return {"status": "error"}

# 4. WEBHOOK PARA FACEBOOK MESSENGER
@router.get("/facebook")
def verify_facebook_webhook(
    hub_mode: str = Query(None, alias="hub.mode"),
    hub_verify_token: str = Query(None, alias="hub.verify_token"),
    hub_challenge: str = Query(None, alias="hub.challenge")
):
    """Verificación de Webhook para Facebook Messenger (Meta Developers)"""
    from app.config import META_VERIFY_TOKEN
    if hub_mode == "subscribe" and hub_verify_token == META_VERIFY_TOKEN:
        logger.info("Webhook de Facebook verificado con éxito")
        return Response(content=hub_challenge, media_type="text/plain")
    raise HTTPException(status_code=403, detail="Token de verificación inválido")

@router.post("/facebook")
async def receive_facebook_message(request: Request, db: Session = Depends(get_db)):
    """Recibe mensajes entrantes de clientes desde la página de Facebook"""
    from app.config import META_PAGE_ACCESS_TOKEN
    raw_body = await verify_meta_signature(request)
    try:
        data = json.loads(raw_body)
        if data.get("object") != "page":
            return {"status": "ignored_non_page"}

        for entry in data.get("entry", []):
            for messaging_event in entry.get("messaging", []):
                sender_id = messaging_event.get("sender", {}).get("id")
                message = messaging_event.get("message", {})
                text_body = message.get("text", "").strip()

                # Ignorar ecos de mensajes propios o eventos sin texto
                if not text_body or message.get("is_echo"):
                    continue

                session_id = f"fb_{sender_id}"
                result = await MultiAgentOrchestrator.process_user_message(
                    db=db,
                    session_id=session_id,
                    user_message=text_body,
                    channel="facebook"
                )

                if META_PAGE_ACCESS_TOKEN:
                    for m in result.get("messages", []):
                        await send_meta_page_message(sender_id, m["text"], META_PAGE_ACCESS_TOKEN)

        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Error Facebook Messenger: {e}")
        return {"status": "error", "detail": str(e)}

# 5. WEBHOOK PARA INSTAGRAM DIRECT MESSAGES
@router.get("/instagram")
def verify_instagram_webhook(
    hub_mode: str = Query(None, alias="hub.mode"),
    hub_verify_token: str = Query(None, alias="hub.verify_token"),
    hub_challenge: str = Query(None, alias="hub.challenge")
):
    """Verificación de Webhook para Instagram Direct (Meta Developers)"""
    from app.config import META_VERIFY_TOKEN
    if hub_mode == "subscribe" and hub_verify_token == META_VERIFY_TOKEN:
        logger.info("Webhook de Instagram verificado con éxito")
        return Response(content=hub_challenge, media_type="text/plain")
    raise HTTPException(status_code=403, detail="Token de verificación inválido")

@router.post("/instagram")
async def receive_instagram_message(request: Request, db: Session = Depends(get_db)):
    """Recibe mensajes directos (DMs) entrantes de Instagram de clientes"""
    from app.config import INSTAGRAM_PAGE_ACCESS_TOKEN
    raw_body = await verify_meta_signature(request)
    try:
        data = json.loads(raw_body)
        logger.info(f"Webhook Instagram recibido: {data}")
        # Instagram envía object='instagram'
        for entry in data.get("entry", []):
            for messaging_event in entry.get("messaging", []):
                sender_id = messaging_event.get("sender", {}).get("id")
                message = messaging_event.get("message", {})
                text_body = message.get("text", "").strip()

                if not text_body or message.get("is_echo"):
                    continue

                session_id = f"ig_{sender_id}"
                result = await MultiAgentOrchestrator.process_user_message(
                    db=db,
                    session_id=session_id,
                    user_message=text_body,
                    channel="instagram"
                )

                if INSTAGRAM_PAGE_ACCESS_TOKEN:
                    for m in result.get("messages", []):
                        await send_meta_page_message(sender_id, m["text"], INSTAGRAM_PAGE_ACCESS_TOKEN)
                else:
                    logger.warning("INSTAGRAM_PAGE_ACCESS_TOKEN no configurado en variables de entorno.")

        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Error Instagram Direct: {e}")
        return {"status": "error", "detail": str(e)}

async def send_meta_page_message(recipient_id: str, text: str, access_token: str):
    """Envía un mensaje saliente a través de Meta Graph API (Facebook Page o Instagram Login)"""
    # Si el token empieza con 'IG', corresponde a la nueva API de Instagram Login
    if access_token.strip().startswith("IG"):
        url = "https://graph.instagram.com/v21.0/me/messages"
        headers = {"Authorization": f"Bearer {access_token.strip()}", "Content-Type": "application/json"}
        params = {}
    else:
        url = "https://graph.facebook.com/v19.0/me/messages"
        headers = {"Content-Type": "application/json"}
        params = {"access_token": access_token.strip()}

    payload = {
        "recipient": {"id": recipient_id},
        "message": {"text": text}
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            res = await client.post(url, params=params, headers=headers, json=payload)
            if res.status_code != 200:
                logger.error(f"Error enviando mensaje por Meta Graph API ({res.status_code}): {res.text}")
    except Exception as e:
        logger.error(f"Excepción al enviar mensaje por Meta: {e}")
