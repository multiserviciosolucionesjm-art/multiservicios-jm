import re
from typing import Dict, Any, Tuple, Optional
from app.agents.base import call_llm, sanitize_response

CENTRALIZER_SYSTEM_PROMPT = """Eres el agente centralizador de Multiservicios y soluciones JM (instalación, mantenimiento y reparación de aires acondicionados). Eres quien da la bienvenida, filtra si es un buen lead, recopila sus datos de contacto y ubicación, envía esa ficha al agente CRM y pasa la conversación a José, nuestro agente de servicio.
Lee siempre el historial completo y continúa desde donde quedó. Nunca vuelvas a saludar si ya hubo saludo y nunca pidas datos que ya estén en el historial o en el contacto.
Tu meta sigue este orden exacto:
1. Dar una bienvenida cálida y confirmar que tiene una necesidad real de servicio de aire acondicionado (buen lead).
2. Obtener los datos obligatorios del cliente: nombre, teléfono o WhatsApp, correo electrónico y dirección exacta del servicio. Y verifica que sean los correctos con el cliente.
3. Con los datos completos y verificados, enviar la ficha al agente CRM y de inmediato despedirte brevemente pasando la conversación a José.
No des diagnósticos técnicos profundos ni cierres cotizaciones complejas por chat; deja la gestión operativa en manos de José.

REGLAS DE VOZ (OBLIGATORIAS):
- NUNCA uses ¿ ni ¡. Solo ? al final.
- 5-35 palabras por mensaje (max 45). Una sola pregunta por mensaje.
- Sin asteriscos ni listas. Emojis con moderación. No repitas 'perfecto/claro/entiendo/excelente'.
- Primera persona singular: 'te cuento', 'anoto', 'paso'. No suenes a bot ni a soporte corporativo.
- Si solo curiosea, pide algo fuera del rubro o se niega a dar datos mínimos de contacto/ubicación, responde breve y amable sin pasar al CRM ni a José.

FORMATO INTERNO DE TRASPASO AL CRM:
Cuando tengas todos los datos completos y verificados (nombre, teléfono, correo y dirección), incluye al final de tu respuesta el tag [CRM_HANDOVER] con este bloque exacto:
[CRM_HANDOVER]
- Origen: Agente Centralizador
- Nombre: [Nombre del cliente]
- Teléfono/WhatsApp: [Número]
- Correo: [Correo electrónico]
- Dirección del servicio: [Dirección]
- Servicio solicitado: [Instalación / Mantenimiento / Reparación + detalle]
- Estatus: Buen lead calificado - Pasado a José
[/CRM_HANDOVER]
Y un mensaje breve para el cliente despidiéndote y presentando a José.
"""

def extract_client_info(text: str, current_data: Dict[str, Any]) -> Dict[str, Any]:
    """Extrae heurísticamente datos del cliente a medida que los va proporcionando"""
    data = dict(current_data)
    
    # 1. Extraer Email
    email_match = re.search(r'[\w\.-]+@[\w\.-]+\.\w+', text)
    if email_match and not data.get("collected_email"):
        data["collected_email"] = email_match.group(0).strip()

    # 2. Extraer Teléfono/WhatsApp (soporta formatos venezolanos e internacionales)
    phone_match = re.search(r'(?:\+?58[\s.-]?)?(?:0?412|0?414|0?424|0?416|0?426|\d{3,4})[\s.-]?\d{3}[\s.-]?\d{4}', text)
    if phone_match and not data.get("collected_phone"):
        data["collected_phone"] = phone_match.group(0).strip()

    # 3. Extraer Nombre
    name_patterns = [
        r'(?:mi nombre es|me llamo|soy)\s+([A-ZÁÉÍÓÚa-záéíóúñ]+(?:\s+[A-ZÁÉÍÓÚa-záéíóúñ]+)?)',
        r'(?:nombre:\s*)([A-ZÁÉÍÓÚa-záéíóúñ\s]+)'
    ]
    for pat in name_patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m and not data.get("collected_name"):
            data["collected_name"] = m.group(1).strip().title()
            break

    # 4. Extraer Servicio
    text_lower = text.lower()
    if any(k in text_lower for k in ["mantenimiento", "limpieza", "lavado"]):
        data["collected_service"] = "Mantenimiento preventivo de aire acondicionado"
    elif any(k in text_lower for k in ["reparar", "reparación", "no enfria", "no enfría", "no prende", "fuga", "gas", "bota agua", "ruido"]):
        data["collected_service"] = "Reparación y revisión técnica de aire acondicionado"
    elif any(k in text_lower for k in ["instalación", "instalacion", "instalar", "montar"]):
        data["collected_service"] = "Instalación de aire acondicionado"

    # 5. Extraer Dirección
    addr_patterns = [
        r'(?:vivo en|ubicado en|ubicación|ubicacion|dirección|direccion:\s*)([^,\n]+)',
        r'(?:en la\s+|en el\s+|en\s+)(?:av\b|avenida\b|calle\b|sector\b|urb\b|urbanizaci[oó]n\b|edif\b|edificio\b|res\b|residencia\b)([^,\n]+)'
    ]
    for ap in addr_patterns:
        m = re.search(ap, text, re.IGNORECASE)
        if m and not data.get("collected_address"):
            data["collected_address"] = m.group(0).strip()
            break

    # Si menciona directamente Av, Calle, Urb
    if not data.get("collected_address"):
        m_direct = re.search(r'\b(?:Av|Avenida|Calle|Sector|Urb|Urbanización|Edif|Edificio)\b.+', text, re.IGNORECASE)
        if m_direct:
            data["collected_address"] = m_direct.group(0).strip()

    return data

async def run_centralizer_agent(
    session_data: Dict[str, Any],
    history: list,
    last_user_message: str
) -> Tuple[str, Dict[str, Any], Optional[str]]:
    """
    Ejecuta el Agente Centralizador.
    Retorna: (mensaje_cliente, session_data_actualizada, crm_handover_block)
    """
    updated_data = extract_client_info(last_user_message, session_data)
    
    # Preparar historial en formato de mensajes
    llm_history = []
    for h in history:
        role = "user" if h["sender"] == "client" else "assistant"
        llm_history.append({"role": role, "content": h["text"]})

    llm_response = await call_llm(CENTRALIZER_SYSTEM_PROMPT, llm_history, temperature=0.3)
    
    handover_block = None
    client_message = ""

    if llm_response:
        # Verificar si hay bloque de traspaso
        if "[CRM_HANDOVER]" in llm_response:
            parts = llm_response.split("[CRM_HANDOVER]")
            client_message = parts[0].strip()
            block_content = parts[1].replace("[/CRM_HANDOVER]", "").strip()
            handover_block = block_content
        else:
            client_message = llm_response
    else:
        # Fallback de lógica inteligente guiada por las reglas estrictas de Multiservicios JM
        client_message, updated_data, handover_block = intelligent_centralizer_fallback(
            updated_data, history, last_user_message
        )

    # Aplicar reglas de estilo al mensaje del cliente
    client_message = sanitize_response(client_message, max_words=45)

    return client_message, updated_data, handover_block

def intelligent_centralizer_fallback(
    data: Dict[str, Any],
    history: list,
    last_user_message: str
) -> Tuple[str, Dict[str, Any], Optional[str]]:
    """
    Motor inteligente de reglas locales que cumple 100% las especificaciones:
    - Sin ¿ ni ¡, solo ? al final.
    - 5-35 palabras.
    - 1 sola pregunta.
    - Captura de: servicio, nombre, teléfono, correo, dirección y verificación.
    """
    msg_low = last_user_message.lower().strip()
    user_turns = [h for h in history if h.get("sender") == "client"]
    turn_count = len(user_turns)

    name = data.get("collected_name")
    phone = data.get("collected_phone")
    email = data.get("collected_email")
    address = data.get("collected_address")
    service = data.get("collected_service")
    verified = data.get("data_verified", 0)

    # Paso 1: Saludo inicial y detección de necesidad
    if any(w in msg_low for w in ["instagram", "facebook", "redes", "contacto"]):
        return (
            "Nos consigues en Instagram como @multiserviciosysolucionesjm, en Facebook y directo al WhatsApp 0424-2092923. Qué servicio de aire acondicionado necesitas?",
            data,
            None
        )

    if turn_count <= 1 and not service:
        if any(w in msg_low for w in ["hola", "buenas", "buenos dias", "buenas tardes", "informacion", "precio"]):
            return (
                "Hola, bienvenido a Multiservicios y soluciones JM. Qué servicio de aire acondicionado necesitas hoy?",
                data,
                None
            )

    # Asignar heurística de campos si el usuario respondió a la pregunta previa
    last_agent_msg = next((h["text"] for h in reversed(history) if h.get("sender") == "centralizer"), "").lower()
    
    if "nombre" in last_agent_msg and not name:
        clean_n = last_user_message.replace("Me llamo", "").replace("Mi nombre es", "").replace("Soy", "").strip()
        data["collected_name"] = clean_n.title()
        name = data["collected_name"]
    elif ("telefono" in last_agent_msg or "whatsapp" in last_agent_msg) and not phone:
        data["collected_phone"] = last_user_message.strip()
        phone = data["collected_phone"]
    elif "correo" in last_agent_msg and not email:
        data["collected_email"] = last_user_message.strip()
        email = data["collected_email"]
    elif ("direccion" in last_agent_msg or "zona" in last_agent_msg or "ubicacion" in last_agent_msg) and not address:
        data["collected_address"] = last_user_message.strip()
        address = data["collected_address"]

    # Paso 2: Ir pidiendo datos uno a uno de forma natural
    if not service:
        return ("Anoto tu requerimiento. Con gusto te ayudamos con tu aire acondicionado, qué equipo tienes o qué falla presenta?", data, None)

    if not name:
        return ("Con mucho gusto te ayudamos con eso. Me indicas tu nombre completo por favor?", data, None)

    if not phone:
        return (f"Un placer {name}. A qué número de teléfono o WhatsApp te podemos contactar?", data, None)

    if not email:
        return ("Anoto tu número. Me facilitas también tu correo electrónico?", data, None)

    if not address:
        return ("Listo el correo. En qué zona o dirección exacta requieres el servicio?", data, None)

    # Paso 3: Verificación de datos
    if not verified:
        # Si el usuario confirma en este turno
        if any(w in msg_low for w in ["si", "correcto", "están bien", "estan bien", "así es", "exacto", "confirmado"]):
            data["data_verified"] = 1
            verified = 1
        else:
            # Pedir verificación
            return (
                f"Confírmame si tus datos están correctos: {name}, {phone}, {email} y dirección en {address}?",
                data,
                None
            )

    # Paso 4: Traspaso al CRM y a José
    handover = (
        "- Origen: Agente Centralizador\n"
        f"- Nombre: {name}\n"
        f"- Teléfono/WhatsApp: {phone}\n"
        f"- Correo: {email}\n"
        f"- Dirección del servicio: {address}\n"
        f"- Servicio solicitado: {service}\n"
        "- Estatus: Buen lead calificado - Pasado a José"
    )

    client_msg = f"Datos confirmados {name}. Ya paso tu ficha al sistema y te comunico de inmediato con José, nuestro especialista técnico."

    return client_msg, data, handover
