import logging
from typing import Dict, Any, List
from sqlalchemy.orm import Session
from app.database import ConversationSession, ChatMessage, ClientLead, CRMEvent
from app.agents.centralizer import run_centralizer_agent
from app.agents.jose import run_jose_agent
from app.agents.crm import CRMAgent
from app.agents.base import sanitize_response

logger = logging.getLogger("multiservicios_jm")

class MultiAgentOrchestrator:
    """
    Orquestador central para los 3 agentes de Multiservicios y soluciones JM:
    - Agente 1: Centralizador (Bienvenida, filtro, recolección y verificación de datos)
    - Agente 2: José (Soporte técnico, objeción 10$ descontables, agendamiento mañana/tarde)
    - Agente 3: CRM (Consolidación, persistencia, sin duplicados)
    """

    @staticmethod
    async def process_user_message(
        db: Session,
        session_id: str,
        user_message: str,
        channel: str = "web"
    ) -> Dict[str, Any]:
        # 1. Obtener o crear sesión de conversación
        session = db.query(ConversationSession).filter(ConversationSession.session_id == session_id).first()
        if not session:
            session = ConversationSession(
                session_id=session_id,
                channel=channel,
                current_agent="centralizer"
            )
            db.add(session)
            db.commit()
            db.refresh(session)

        # 2. Guardar mensaje del cliente
        client_msg_record = ChatMessage(
            session_id=session_id,
            lead_id=session.lead_id,
            sender="client",
            text=user_message
        )
        db.add(client_msg_record)
        db.commit()

        # 3. Cargar historial
        history_records = db.query(ChatMessage).filter(
            ChatMessage.session_id == session_id
        ).order_by(ChatMessage.timestamp.asc()).all()

        history = [{"sender": m.sender, "text": m.text} for m in history_records]

        # Estructura de estado acumulado
        session_data = {
            "collected_name": session.collected_name,
            "collected_phone": session.collected_phone,
            "collected_email": session.collected_email,
            "collected_address": session.collected_address,
            "collected_service": session.collected_service,
            "data_verified": session.data_verified or 0,
            "lead_id": session.lead_id
        }

        # Si ya hay lead en BD, cargar su fecha/hora actuales en session_data
        if session.lead_id:
            existing_lead = db.query(ClientLead).filter(ClientLead.id == session.lead_id).first()
            if existing_lead:
                if existing_lead.service_date and "pendiente" not in existing_lead.service_date.lower():
                    session_data["service_date"] = existing_lead.service_date
                if existing_lead.service_time and "pendiente" not in existing_lead.service_time.lower():
                    session_data["service_time"] = existing_lead.service_time

        response_payload = {
            "session_id": session_id,
            "current_agent": session.current_agent,
            "messages": [],
            "crm_updated": False,
            "call_closed": False,
            "lead": None
        }

        # 4. Flujo con AGENTE CENTRALIZADOR
        if session.current_agent == "centralizer":
            agent_text, updated_data, handover_block = await run_centralizer_agent(
                session_data=session_data,
                history=history,
                last_user_message=user_message
            )

            # Actualizar datos de sesión en BD
            session.collected_name = updated_data.get("collected_name")
            session.collected_phone = updated_data.get("collected_phone")
            session.collected_email = updated_data.get("collected_email")
            session.collected_address = updated_data.get("collected_address")
            session.collected_service = updated_data.get("collected_service")
            session.data_verified = updated_data.get("data_verified", 0)

            # Guardar respuesta del centralizador
            db.add(ChatMessage(
                session_id=session_id,
                lead_id=session.lead_id,
                sender="centralizer",
                text=agent_text
            ))
            db.commit()

            response_payload["messages"].append({
                "agent": "centralizer",
                "text": agent_text
            })

            # ¿Hubo traspaso al CRM y a José?
            if handover_block:
                # 4.1 AGENTE CRM consolida la ficha
                lead = CRMAgent.process_centralizer_handover(db, handover_block, session_id)
                session.lead_id = lead.id
                session.current_agent = "jose"
                db.commit()

                response_payload["crm_updated"] = True
                response_payload["current_agent"] = "jose"
                response_payload["lead"] = lead.to_dict()
                response_payload["crm_sheet"] = lead.to_crm_format()

                # 4.2 AGENTE JOSÉ se presenta de inmediato
                jose_history = history + [{"sender": "centralizer", "text": agent_text}]
                jose_welcome, _, _ = await run_jose_agent(
                    session_data=updated_data,
                    history=jose_history,
                    last_user_message="[INICIO_TRASPASO_DE_CENTRALIZADOR]"
                )

                db.add(ChatMessage(
                    session_id=session_id,
                    lead_id=lead.id,
                    sender="jose",
                    text=jose_welcome
                ))
                db.commit()

                response_payload["messages"].append({
                    "agent": "jose",
                    "text": jose_welcome
                })

        # 5. Flujo con AGENTE JOSÉ
        elif session.current_agent == "jose":
            agent_text, updated_data, crm_update_block = await run_jose_agent(
                session_data=session_data,
                history=history,
                last_user_message=user_message
            )

            # Guardar respuesta de José
            db.add(ChatMessage(
                session_id=session_id,
                lead_id=session.lead_id,
                sender="jose",
                text=agent_text
            ))
            db.commit()

            response_payload["messages"].append({
                "agent": "jose",
                "text": agent_text
            })

            # ¿José envió reporte/agendamiento al CRM o cerró la llamada?
            if (crm_update_block or updated_data.get("call_closed")) and session.lead_id:
                if not crm_update_block:
                    crm_update_block = (
                        f"- Fecha del servicio: {updated_data.get('service_date') or 'Pendiente por agendar con José'}\n"
                        f"- Hora del servicio: {updated_data.get('service_time') or 'Pendiente por agendar con José'}\n"
                        f"- Reporte de José: Llamada cerrada por José.\n"
                        f"- Estatus: {'Agendado' if updated_data.get('service_date') else 'Nuevo calificado'}"
                    )

                lead = CRMAgent.process_jose_update(db, session.lead_id, crm_update_block)
                if lead:
                    response_payload["crm_updated"] = True
                    response_payload["lead"] = lead.to_dict()
                    response_payload["crm_sheet"] = lead.to_crm_format()

            if updated_data.get("call_closed"):
                session.current_agent = "completed"
                db.add(CRMEvent(
                    lead_id=session.lead_id,
                    event_type="CALL_CLOSED_BY_JOSE",
                    source_agent="jose",
                    target_agent="crm",
                    payload=f"Llamada cerrada con el cliente. Ficha consolidada en tabla CRM (Lead #{session.lead_id})."
                ))
                db.commit()
                response_payload["current_agent"] = "completed"
                response_payload["call_closed"] = True

        # 6. Flujo si la llamada ya fue cerrada previamente
        elif session.current_agent == "completed":
            session.current_agent = "jose"
            db.commit()
            name = session.collected_name or "amigo"
            reopen_msg = sanitize_response(
                f"Hola de nuevo {name}, soy José de Multiservicios y soluciones JM. Tu ficha ya está en nuestro sistema, necesitas modificar tu cita o tienes otra consulta?",
                max_words=45
            )
            db.add(ChatMessage(
                session_id=session_id,
                lead_id=session.lead_id,
                sender="jose",
                text=reopen_msg
            ))
            db.commit()
            response_payload["current_agent"] = "jose"
            response_payload["messages"].append({
                "agent": "jose",
                "text": reopen_msg
            })

        # Si ya hay lead asociado, adjuntar su estado actual al retorno
        if session.lead_id and not response_payload["lead"]:
            lead = db.query(ClientLead).filter(ClientLead.id == session.lead_id).first()
            if lead:
                response_payload["lead"] = lead.to_dict()
                response_payload["crm_sheet"] = lead.to_crm_format()

        return response_payload
