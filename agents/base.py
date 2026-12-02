import re
import json
import logging
import httpx
from app.config import (
    LLM_PROVIDER,
    GEMINI_API_KEY,
    GEMINI_MODEL,
    OPENAI_API_KEY,
    OPENAI_MODEL,
    GROQ_API_KEY,
    GROQ_MODEL
)

logger = logging.getLogger("multiservicios_jm")

def sanitize_response(text: str, max_words: int = 45) -> str:
    """
    Aplica las reglas OBLIGATORIAS del negocio:
    1. Prohibido usar "¿" al inicio de las preguntas. Solo "?" al final.
    2. Prohibido usar "¡" al inicio de las frases. Solo "!" al final.
    3. Elimina listas y asteriscos Markdown pesados si es para el cliente.
    4. Controla la longitud (5-35 palabras, máx 45).
    """
    if not text:
        return ""

    # Quitar signos de apertura ¿ y ¡
    cleaned = text.replace("¿", "").replace("¡", "")

    # Quitar asteriscos de negrita innecesarios para mantener estilo limpio
    cleaned = re.sub(r"\*\*([^*]+)\*\*", r"\1", cleaned)
    cleaned = re.sub(r"\*([^*]+)\*", r"\1", cleaned)

    # Quitar viñetas típicas de bot
    cleaned = re.sub(r"^\s*[-*•]\s+", "", cleaned, flags=re.MULTILINE)

    # Asegurar una sola pregunta si hay más de una acumulada
    sentences = re.split(r"(?<=[?.!])\s+", cleaned)
    questions = [s for s in sentences if "?" in s]
    if len(questions) > 2:
        # conservar solo la última pregunta relevante
        non_questions = [s for s in sentences if "?" not in s]
        cleaned = " ".join(non_questions + [questions[-1]])

    # Control de longitud máxima de palabras
    words = cleaned.split()
    if len(words) > max_words:
        cleaned = " ".join(words[:max_words])
        if not cleaned.endswith((".", "?", "!")):
            cleaned += "..."

    return cleaned.strip()

async def call_llm(system_prompt: str, conversation_history: list, temperature: float = 0.4) -> str:
    """
    Llama al proveedor configurado (Gemini, OpenAI, Groq).
    Si no hay API key o está en modo 'mock', retorna cadena vacía para usar el fallback inteligente.
    """
    provider = LLM_PROVIDER

    # 1. Google Gemini
    if provider == "gemini" and GEMINI_API_KEY:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
            contents = []
            
            # Formato de mensajes para Gemini
            for msg in conversation_history:
                role = "user" if msg["role"] == "user" else "model"
                contents.append({
                    "role": role,
                    "parts": [{"text": msg["content"]}]
                })

            payload = {
                "systemInstruction": {
                    "parts": [{"text": system_prompt}]
                },
                "contents": contents,
                "generationConfig": {
                    "temperature": temperature,
                    "maxOutputTokens": 200
                }
            }

            async with httpx.AsyncClient(timeout=15.0) as client:
                res = await client.post(url, json=payload)
                if res.status_code == 200:
                    data = res.json()
                    candidates = data.get("candidates", [])
                    if candidates and "content" in candidates[0]:
                        parts = candidates[0]["content"].get("parts", [])
                        if parts:
                            return parts[0].get("text", "")
                else:
                    logger.warning(f"Error Gemini API ({res.status_code}): {res.text}")
        except Exception as e:
            logger.error(f"Excepción al llamar Gemini: {e}")

    # 2. OpenAI
    elif provider == "openai" and OPENAI_API_KEY:
        try:
            url = "https://api.openai.com/v1/chat/completions"
            messages = [{"role": "system", "content": system_prompt}]
            messages.extend(conversation_history)

            payload = {
                "model": OPENAI_MODEL,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": 150
            }

            headers = {
                "Authorization": f"Bearer {OPENAI_API_KEY}",
                "Content-Type": "application/json"
            }

            async with httpx.AsyncClient(timeout=15.0) as client:
                res = await client.post(url, json=payload, headers=headers)
                if res.status_code == 200:
                    data = res.json()
                    return data["choices"][0]["message"]["content"]
                else:
                    logger.warning(f"Error OpenAI API ({res.status_code}): {res.text}")
        except Exception as e:
            logger.error(f"Excepción al llamar OpenAI: {e}")

    # 3. Groq (Llama-3 rápido)
    elif provider == "groq" and GROQ_API_KEY:
        try:
            url = "https://api.groq.com/openai/v1/chat/completions"
            messages = [{"role": "system", "content": system_prompt}]
            messages.extend(conversation_history)

            payload = {
                "model": GROQ_MODEL,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": 150
            }

            headers = {
                "Authorization": f"Bearer {GROQ_API_KEY}",
                "Content-Type": "application/json"
            }

            async with httpx.AsyncClient(timeout=15.0) as client:
                res = await client.post(url, json=payload, headers=headers)
                if res.status_code == 200:
                    data = res.json()
                    return data["choices"][0]["message"]["content"]
                else:
                    logger.warning(f"Error Groq API ({res.status_code}): {res.text}")
        except Exception as e:
            logger.error(f"Excepción al llamar Groq: {e}")

    return ""
