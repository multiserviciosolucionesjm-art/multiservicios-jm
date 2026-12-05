import logging
import httpx
from app.config import (
    ADMIN_NOTIFY_TELEGRAM_CHAT_ID,
    ADMIN_NOTIFY_WHATSAPP,
    TELEGRAM_BOT_TOKEN,
    WHATSAPP_ACCESS_TOKEN,
    WHATSAPP_PHONE_NUMBER_ID,
)
from app.database import ClientLead

logger = logging.getLogger("multiservicios_jm")


async def notify_new_booking(lead: ClientLead) -> None:
    """
    Envía una alerta interna al técnico/administrador por Telegram o WhatsApp
    cuando un lead queda agendado o actualizado por José.
    """
    if not ADMIN_NOTIFY_TELEGRAM_CHAT_ID and not ADMIN_NOTIFY_WHATSAPP:
        return

    summary = (
        "Nueva cita / actualización JM\n"
        f"{lead.to_crm_format()}"
    )

    if TELEGRAM_BOT_TOKEN and ADMIN_NOTIFY_TELEGRAM_CHAT_ID:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                res = await client.post(
                    url,
                    json={"chat_id": ADMIN_NOTIFY_TELEGRAM_CHAT_ID, "text": summary},
                )
                if res.status_code != 200:
                    logger.warning(f"Error notificando por Telegram: {res.text}")
        except Exception as exc:
            logger.error(f"Excepción notificando por Telegram: {exc}")

    if WHATSAPP_ACCESS_TOKEN and WHATSAPP_PHONE_NUMBER_ID and ADMIN_NOTIFY_WHATSAPP:
        url = f"https://graph.facebook.com/v19.0/{WHATSAPP_PHONE_NUMBER_ID}/messages"
        headers = {
            "Authorization": f"Bearer {WHATSAPP_ACCESS_TOKEN}",
            "Content-Type": "application/json",
        }
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": ADMIN_NOTIFY_WHATSAPP,
            "type": "text",
            "text": {"preview_url": False, "body": summary},
        }
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                res = await client.post(url, json=payload, headers=headers)
                if res.status_code != 200:
                    logger.warning(f"Error notificando por WhatsApp: {res.text}")
        except Exception as exc:
            logger.error(f"Excepción notificando por WhatsApp: {exc}")
