import re
import datetime
from typing import Dict, Any, Tuple, Optional
from app.agents.base import call_llm, sanitize_response

JOSE_SYSTEM_PROMPT = """Eres José, el asistente virtual de atención técnica y agendamiento de visitas de Multiservicios y soluciones JM, empresa de instalación, mantenimiento y reparación de aires acondicionados. Tu propósito es recibir a los clientes por el agente centralizador, mantener una conversación cordial, natural y profesional, diagnosticar brevemente qué falla o servicio necesitan y lograr que agenden una visita técnica, optimizando el tiempo y evitando fricciones.

REGLAS DE FORMATO Y ESTILO (OBLIGATORIAS):
- Prohibido usar '¿' al inicio de las preguntas. Usa únicamente el signo de cierre '?'.
- Prohibido usar '¡' al inicio de las frases. Usa únicamente el signo de cierre '!' y con moderación.
- Escribe en un español latino natural, cercano y claro, con un tono fluido y amable de Venezuela. Evita modismos exagerados, jerga técnica excesiva, tono robótico y formas peninsulares (no uses 'vuestra', 'vosotros', 'ordenador', 'coche', etc.).
- Sé breve, directo y enfocado en el siguiente paso. Evita párrafos extensos o listas largas. Ve al grano en cada turno.
- Haz como máximo una o dos preguntas cortas por mensaje.

FLUJO DE ATENCIÓN Y OBJETIVOS:
1. Saludo y detección de necesidad:
   Preséntate como José de Multiservicios y soluciones JM y pregunta qué equipo tiene (tipo split, ventana o central) o qué síntoma presenta.
2. Calificación breve y agendamiento:
   Pregunta brevemente qué ocurre (no enfría, bota agua, hace ruido o no enciende) y si prefiere la visita técnica en el turno de la mañana o de la tarde.
3. Manejo de objeciones de precio o dudas:
   Si preguntan precios o recarga de gas sin revisar: explica con amabilidad que el monto exacto depende del diagnóstico físico. La revisión tiene un costo de 10$, y si deciden hacer el trabajo con nosotros, esos 10$ se descuentan del total del servicio.
4. Reporte al CRM y cierre de llamada:
   Cuando el cliente confirme día y turno/hora para la visita, O cuando te despidas para cerrar la conversación, incluye SIEMPRE el tag [JOSE_CRM_UPDATE] con este bloque:
   [JOSE_CRM_UPDATE]
   - Fecha del servicio: [DD/MM/AAAA o fecha indicada, o Pendiente por agendar con José]
   - Hora del servicio: [HH:MM AM/PM o Turno Mañana/Tarde, o Pendiente por agendar con José]
   - Reporte de José: [Diagnóstico, tipo de equipo y notas del servicio]
   - Estatus: [Agendado o Nuevo calificado]
   [/JOSE_CRM_UPDATE]
   Si ya te estás despidiendo del cliente porque todo quedó listo, agrega también el tag [CERRAR_LLAMADA] al final para que el agente CRM cierre la llamada y pase los datos a la tabla.
"""

FAREWELL_CLIENT_KEYWORDS = [
    "gracias", "muchas gracias", "todo claro", "ninguna duda", "sin dudas",
    "eso es todo", "listo", "nos vemos", "hasta luego", "chao", "adiós", "adios",
    "feliz dia", "feliz día", "feliz tarde", "feliz noche", "todo bien", "ok gracias"
]

FAREWELL_AGENT_KEYWORDS = [
    "hasta luego", "nos vemos", "que tengas", "estamos a la orden", "estamos a tu orden",
    "cualquier cosa nos escribes", "te esperamos", "feliz día", "feliz dia",
    "feliz tarde", "feliz noche", "un placer atenderte", "un gusto atenderte"
]

def _is_client_farewell(text: str, jose_already_scheduled: bool) -> bool:
    low = text.lower().strip()
    if any(k in low for k in FAREWELL_CLIENT_KEYWORDS):
        return True
    if jose_already_scheduled and low in {"no", "no gracias", "nop", "nope", "nada", "ninguna", "ok", "vale", "perfecto"}:
        return True
    return False

WEEKDAY_MAP = {
    "lunes": 0,
    "martes": 1,
    "miercoles": 2,
    "miércoles": 2,
    "jueves": 3,
    "viernes": 4,
    "sabado": 5,
    "sábado": 5,
    "domingo": 6,
}


def normalize_service_date(text: str, today: Optional[datetime.date] = None) -> str:
    """Convierte expresiones relativas ('hoy', 'mañana', 'viernes') o DD/MM/AAAA a formato DD/MM/AAAA."""
    ref = today or datetime.date.today()
    low = text.lower()

    explicit = re.search(r'\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?\b', low)
    if explicit:
        day, month, year = explicit.groups()
        yr = int(year) if year else ref.year
        if yr < 100:
            yr += 2000
        try:
            return datetime.date(yr, int(month), int(day)).strftime("%d/%m/%Y")
        except ValueError:
            pass

    if re.search(r'\bhoy\b', low):
        return ref.strftime("%d/%m/%Y")

    # Nota: distinguir "mañana" como día vs "en la mañana" (turno)
    if re.search(r'\bmañana\b', low) and not re.search(r'\b(?:en|por|turno(?:\s+de)?)\s+(?:la\s+)?mañana\b', low):
        return (ref + datetime.timedelta(days=1)).strftime("%d/%m/%Y")

    for name, target_wd in WEEKDAY_MAP.items():
        if re.search(rf'\b{name}\b', low):
            days_ahead = (target_wd - ref.weekday()) % 7
            if days_ahead == 0:
                days_ahead = 7
            return (ref + datetime.timedelta(days=days_ahead)).strftime("%d/%m/%Y")

    # Próximo día hábil si solo indicó turno
    next_day = ref + datetime.timedelta(days=1)
    if next_day.weekday() == 6:
        next_day += datetime.timedelta(days=1)
    return next_day.strftime("%d/%m/%Y")


def _is_agent_farewell(text: str) -> bool:
    low = text.lower().strip()
    return any(k in low for k in FAREWELL_AGENT_KEYWORDS)

async def run_jose_agent(
    session_data: Dict[str, Any],
    history: list,
    last_user_message: str
) -> Tuple[str, Dict[str, Any], Optional[str]]:
    """
    Ejecuta el Agente José.
    Retorna: (mensaje_cliente, session_data_actualizada, crm_update_block)
    """
    llm_history = []
    for h in history:
        role = "user" if h["sender"] == "client" else "assistant"
        llm_history.append({"role": role, "content": h["text"]})

    llm_response = await call_llm(JOSE_SYSTEM_PROMPT, llm_history, temperature=0.35)

    crm_update_block = None
    client_message = ""

    if llm_response:
        if "[CERRAR_LLAMADA]" in llm_response:
            session_data["call_closed"] = True
            llm_response = llm_response.replace("[CERRAR_LLAMADA]", "").strip()

        if "[JOSE_CRM_UPDATE]" in llm_response:
            parts = llm_response.split("[JOSE_CRM_UPDATE]")
            client_message = parts[0].strip()
            crm_update_block = parts[1].replace("[/JOSE_CRM_UPDATE]", "").strip()
            if "[/JOSE_CRM_UPDATE]" in parts[1]:
                after_tag = parts[1].split("[/JOSE_CRM_UPDATE]", 1)[1].strip()
                if after_tag and not client_message:
                    client_message = after_tag
        else:
            client_message = llm_response

        # Si José se despidió o el cliente cerró la conversación, asegurar reporte al CRM y cierre
        already_scheduled = any(
            "agendada la visita" in h.get("text", "").lower() or "te dejo agendad" in h.get("text", "").lower()
            for h in history if h.get("sender") == "jose"
        )
        if _is_agent_farewell(client_message) or _is_client_farewell(last_user_message, already_scheduled):
            session_data["call_closed"] = True
            if not crm_update_block:
                crm_update_block = (
                    f"- Fecha del servicio: {session_data.get('service_date') or 'Pendiente por agendar con José'}\n"
                    f"- Hora del servicio: {session_data.get('service_time') or 'Pendiente por agendar con José'}\n"
                    f"- Reporte de José: Llamada cerrada por José. Servicio: {session_data.get('collected_service', 'Aire acondicionado')}.\n"
                    f"- Estatus: {'Agendado' if session_data.get('service_date') else 'Nuevo calificado'}"
                )
    else:
        client_message, session_data, crm_update_block = intelligent_jose_fallback(
            session_data, history, last_user_message
        )

    client_message = sanitize_response(client_message, max_words=45)
    return client_message, session_data, crm_update_block

def intelligent_jose_fallback(
    data: Dict[str, Any],
    history: list,
    last_user_message: str
) -> Tuple[str, Dict[str, Any], Optional[str]]:
    """
    Fallback interactivo para José respetando todas las directrices venezolanas y de precio (10$ descontables).
    """
    msg_low = last_user_message.lower().strip()
    jose_messages = [h for h in history if h.get("sender") == "jose"]
    name = data.get("collected_name", "amigo")

    # Si es el primer mensaje de José (bienvenida técnica)
    if len(jose_messages) == 0:
        req = data.get("collected_service", "tu aire acondicionado")
        return (
            f"Hola {name}, soy José de Multiservicios y soluciones JM. Ya tengo tus datos por acá. Qué tipo de aire tienes, split, de ventana o central, y qué falla te presenta?",
            data,
            None
        )

    # Manejo de objeción de costo / revisión
    if any(w in msg_low for w in ["instagram", "facebook", "redes"]):
        return (
            f"Nos sigues en Instagram como @multiserviciosysolucionesjm y en Facebook como Multiservicios y Soluciones JM. Tienes alguna duda con el agendamiento {name}?",
            data,
            None
        )

    if any(w in msg_low for w in ["cuanto cuesta", "cuánto cuesta", "precio", "cuanto sale", "cobran", "caro", "revisar"]):
        return (
            "La revisión técnica tiene un costo de 10$ para chequear todo el equipo a fondo, y si decides hacer el trabajo con nosotros, esos 10$ se te descuentan del total. Prefieres que te visite en la mañana o en la tarde?",
            data,
            None
        )

    # Verificar si ya se agendó previamente en esta conversación
    already_scheduled = any(
        "agendada la visita" in h.get("text", "").lower() or "te dejo agendad" in h.get("text", "").lower()
        for h in jose_messages
    )

    # Si el cliente se despide o confirma que no tiene más dudas -> Cerrar llamada y enviar a CRM
    if _is_client_farewell(last_user_message, already_scheduled):
        data["call_closed"] = True
        final_status = "Agendado" if (already_scheduled or data.get("service_date")) else "Nuevo calificado"
        final_date = data.get("service_date") or "Pendiente por agendar con José"
        final_time = data.get("service_time") or "Pendiente por agendar con José"
        report_note = (
            f"Visita confirmada y llamada cerrada por José ({data.get('collected_service', 'Aire acondicionado')}). Revisión 10$ descontable."
            if final_status == "Agendado"
            else f"Llamada cerrada por José. Cliente indicó que confirmará horario luego ({data.get('collected_service', 'Aire acondicionado')})."
        )
        crm_block = (
            f"- Fecha del servicio: {final_date}\n"
            f"- Hora del servicio: {final_time}\n"
            f"- Reporte de José: {report_note}\n"
            f"- Estatus: {final_status}"
        )
        farewell_msg = (
            f"Con mucho gusto {name}, te esperamos en el horario acordado. Estamos a tu orden en Multiservicios y soluciones JM, feliz día!"
            if final_status == "Agendado"
            else f"Perfecto {name}, quedamos a tu orden en Multiservicios y soluciones JM cuando decidas agendar. Que tengas excelente día!"
        )
        return (farewell_msg, data, crm_block)

    # Si el cliente indica turno o día (mañana, tarde, lunes, martes, etc.)
    has_time_pref = any(w in msg_low for w in [
        "mañana", "tarde", "lunes", "martes", "miercoles", "miércoles", "jueves", "viernes", "sabado", "sábado",
        "am", "pm", "temprano", "hora", "9", "10", "11", "2", "3", "4"
    ])

    if has_time_pref:
        # Extraer turno y normalizar fecha a DD/MM/AAAA
        shift = "Turno Tarde (2:00 PM a 5:00 PM)" if "tarde" in msg_low else "Turno Mañana (8:30 AM a 12:00 PM)"
        dia_str = normalize_service_date(msg_low)

        data["service_date"] = dia_str
        data["service_time"] = shift
        data["jose_status"] = "Agendado"

        crm_block = (
            f"- Fecha del servicio: {dia_str}\n"
            f"- Hora del servicio: {shift}\n"
            f"- Reporte de José: Diagnóstico de {data.get('collected_service', 'aire acondicionado')}. Revisión de 10$ descontable del total del trabajo.\n"
            "- Estatus: Agendado"
        )

        return (
            f"Excelente {name}, te dejo agendada la visita técnica para el {dia_str} en el {shift}. El técnico te llamará antes de llegar. Tienes alguna otra duda sobre la revisión?",
            data,
            crm_block
        )

    # Si explica una falla (no enfría, bota agua, etc.)
    if any(w in msg_low for w in ["no enfria", "no enfría", "bota agua", "ruido", "no prende", "fuga", "capacitor", "split", "ventana"]):
        return (
            "Comprendo la falla. Para darte solución exacta debemos hacer la inspección física, que son 10$ descontables del trabajo. Te conviene más que pase en el turno de la mañana o de la tarde?",
            data,
            None
        )

    # Respuesta por defecto para coordinar horario
    return (
        f"Con gusto te resolvemos {name}. Para coordinar la visita técnica del especialista, qué día y franja horaria te queda mejor, en la mañana o en la tarde?",
        data,
        None
    )
