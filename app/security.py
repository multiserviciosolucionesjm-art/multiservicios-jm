import hmac
import hashlib
import logging
from fastapi import Header, HTTPException, Request
from app.config import (
    ADMIN_API_KEY,
    ENVIRONMENT,
    META_APP_SECRET,
    TELEGRAM_WEBHOOK_SECRET,
)

logger = logging.getLogger("multiservicios_jm")


def verify_admin_access(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> str:
    """
    Valida acceso administrativo mediante X-API-Key o Authorization: Bearer <token>.
    En producción falla cerrado si ADMIN_API_KEY no está configurada.
    """
    if not ADMIN_API_KEY:
        if ENVIRONMENT == "production":
            logger.error("ADMIN_API_KEY no está configurada en entorno de producción.")
            raise HTTPException(
                status_code=503,
                detail="Acceso bloqueado: ADMIN_API_KEY no configurada en el servidor.",
            )
        return "dev-unauthenticated"

    provided = x_api_key
    if not provided and authorization and authorization.lower().startswith("bearer "):
        provided = authorization[7:].strip()

    if not provided or not hmac.compare_digest(provided, ADMIN_API_KEY):
        raise HTTPException(
            status_code=401,
            detail="No autorizado: clave de administrador inválida o ausente.",
        )

    return provided


async def verify_meta_signature(request: Request) -> bytes:
    """
    Lee el cuerpo crudo del request y valida la firma X-Hub-Signature-256 de Meta
    cuando META_APP_SECRET está configurada.
    """
    raw_body = await request.body()

    if not META_APP_SECRET:
        if ENVIRONMENT == "production":
            logger.warning("META_APP_SECRET no configurada: webhook de Meta sin verificación HMAC.")
        return raw_body

    signature_header = request.headers.get("X-Hub-Signature-256", "")
    if not signature_header.startswith("sha256="):
        logger.warning("Webhook Meta rechazado: falta cabecera X-Hub-Signature-256.")
        raise HTTPException(status_code=401, detail="Firma de webhook ausente o inválida")

    expected_sig = "sha256=" + hmac.new(
        META_APP_SECRET.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(signature_header, expected_sig):
        logger.warning("Webhook Meta rechazado: firma X-Hub-Signature-256 no coincide.")
        raise HTTPException(status_code=403, detail="Firma de webhook inválida")

    return raw_body


def verify_telegram_secret(request: Request) -> None:
    """Valida X-Telegram-Bot-Api-Secret-Token si TELEGRAM_WEBHOOK_SECRET está configurado."""
    if not TELEGRAM_WEBHOOK_SECRET:
        return

    token = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if not token or not hmac.compare_digest(token, TELEGRAM_WEBHOOK_SECRET):
        logger.warning("Webhook Telegram rechazado: secret token inválido.")
        raise HTTPException(status_code=403, detail="Token secreto de Telegram inválido")
