import re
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
4. Reporte al CRM:
   Cuando el cliente confirme día y turno/hora para la visita, incluye el tag [JOSE_CRM_UPDATE] con este bloque:
   [JOSE_CRM_UPDATE]
   - Fecha del servicio: [DD/MM/AAAA o fecha indicada]
   - Hora del servicio: [HH:MM AM/PM o Turno Mañana/Tarde]
   - Reporte de José: [Diagnóstico, tipo de equipo y notas del servicio]
   - Estatus: Agendado
   [/JOSE_CRM_UPDATE]
"""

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
        if "[JOSE_CRM_UPDATE]" in llm_response:
            parts = llm_response.split("[JOSE_CRM_UPDATE]")
            client_message = parts[0].strip()
            crm_update_block = parts[1].replace("[/JOSE_CRM_UPDATE]", "").strip()
        else:
            client_message = llm_response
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

    # Si el cliente indica turno o día (mañana, tarde, lunes, martes, etc.)
    has_time_pref = any(w in msg_low for w in [
        "mañana", "tarde", "lunes", "martes", "miercoles", "miércoles", "jueves", "viernes", "sabado", "sábado",
        "am", "pm", "temprano", "hora", "9", "10", "11", "2", "3", "4"
    ])

    if has_time_pref:
        # Extraer turno
        shift = "Turno Tarde (2:00 PM a 5:00 PM)" if "tarde" in msg_low else "Turno Mañana (8:30 AM a 12:00 PM)"
        dia_match = re.search(r'(lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bado|mañana|hoy)', msg_low)
        dia_str = dia_match.group(1).capitalize() if dia_match else "Próximo día hábil disponible"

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
