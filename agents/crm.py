import re
import datetime
from typing import Optional, Dict, Any
from sqlalchemy.orm import Session
from app.database import ClientLead, CRMEvent

class CRMAgent:
    """
    Agente CRM de Multiservicios y soluciones JM.
    Consolida, cruza sin duplicados y genera la ficha exacta requerida.
    """

    @staticmethod
    def process_centralizer_handover(db: Session, handover_block: str, session_id: str) -> ClientLead:
        """
        Recibe el bloque estructurado del Agente Centralizador:
        - Origen: Agente Centralizador
        - Nombre: [Nombre del cliente]
        - Teléfono/WhatsApp: [Número]
        - Correo: [Correo electrónico]
        - Dirección del servicio: [Dirección]
        - Servicio solicitado: [Instalación / Mantenimiento / Reparación + detalle]
        - Estatus: Buen lead calificado - Pasado a José
        """
        data = CRMAgent._parse_block(handover_block)
        phone = (
            data.get("teléfono/whatsapp") or 
            data.get("telefono/whatsapp") or 
            data.get("teléfono") or 
            data.get("telefono") or 
            "Sin teléfono"
        )
        email = (
            data.get("correo electrónico") or 
            data.get("correo electronico") or 
            data.get("correo")
        )
        name = data.get("nombre") or "Cliente por identificar"
        address = (
            data.get("dirección del servicio") or 
            data.get("direccion del servicio") or 
            data.get("dirección") or 
            data.get("direccion")
        )
        service = (
            data.get("servicio solicitado") or 
            data.get("servicio") or 
            "Revisión técnica de aire acondicionado"
        )

        # Buscar si ya existe por teléfono, correo o nombre para no duplicar
        lead = None
        if phone and phone != "Sin teléfono":
            # Normalizar teléfono para comparación
            clean_phone = re.sub(r'\D', '', phone)
            leads = db.query(ClientLead).all()
            for l in leads:
                if re.sub(r'\D', '', l.phone or "") == clean_phone:
                    lead = l
                    break

        if not lead and email:
            lead = db.query(ClientLead).filter(ClientLead.email == email).first()

        if not lead and name and name != "Cliente por identificar":
            lead = db.query(ClientLead).filter(ClientLead.name.ilike(name)).first()

        # Si no existe, crear nueva ficha
        if not lead:
            lead = ClientLead(
                name=name,
                phone=phone,
                email=email,
                address=address,
                service_request=service,
                service_date="Pendiente por agendar con José",
                service_time="Pendiente por agendar con José",
                jose_report="Esperando contacto y diagnóstico de José",
                status="Nuevo calificado"
            )
            db.add(lead)
            db.commit()
            db.refresh(lead)
        else:
            # Actualizar ficha existente conservando datos y sumando nuevos
            if name and name != "Cliente por identificar":
                lead.name = name
            if phone and phone != "Sin teléfono":
                lead.phone = phone
            if email:
                lead.email = email
            if address:
                lead.address = address
            if service:
                lead.service_request = service
            if not lead.status or lead.status == "Nuevo":
                lead.status = "Nuevo calificado"
            db.commit()
            db.refresh(lead)

        # Registrar evento de auditoría interna
        event = CRMEvent(
            lead_id=lead.id,
            event_type="HANDOVER_CENTRALIZER_TO_CRM",
            source_agent="centralizer",
            target_agent="crm",
            payload=handover_block
        )
        db.add(event)
        db.commit()

        return lead

    @staticmethod
    def process_jose_update(db: Session, lead_id: int, jose_block: str) -> Optional[ClientLead]:
        """
        Recibe el reporte y agendamiento enviado por José:
        - Fecha del servicio: [DD/MM/AAAA]
        - Hora del servicio: [HH:MM AM/PM o Turno]
        - Reporte de José: [Notas]
        - Estatus: Agendado
        """
        lead = db.query(ClientLead).filter(ClientLead.id == lead_id).first()
        if not lead:
            return None

        data = CRMAgent._parse_block(jose_block)
        
        date = data.get("fecha del servicio") or data.get("fecha")
        time_slot = data.get("hora del servicio") or data.get("hora") or data.get("turno")
        report = data.get("reporte de jose") or data.get("reporte") or data.get("diagnostico")
        status = data.get("estatus") or data.get("estado") or "Agendado"

        if date and not ("pendiente" in date.lower() and lead.service_date and "pendiente" not in lead.service_date.lower()):
            lead.service_date = date
        if time_slot and not ("pendiente" in time_slot.lower() and lead.service_time and "pendiente" not in lead.service_time.lower()):
            lead.service_time = time_slot
        if report:
            lead.jose_report = report
        if status and not (status.lower() == "nuevo calificado" and lead.status == "Agendado"):
            lead.status = status

        lead.updated_at = datetime.datetime.utcnow()
        db.commit()
        db.refresh(lead)

        # Registrar evento de auditoría interna
        event = CRMEvent(
            lead_id=lead.id,
            event_type="JOSE_REPORT_TO_CRM",
            source_agent="jose",
            target_agent="crm",
            payload=jose_block
        )
        db.add(event)
        db.commit()

        return lead

    @staticmethod
    def _parse_block(block: str) -> Dict[str, str]:
        """Parsea líneas con formato '- Clave: Valor' con soporte para acentos y variantes"""
        parsed = {}
        for line in block.strip().splitlines():
            line = line.strip()
            if line.startswith("-") or line.startswith("*"):
                line = line[1:].strip()
            if ":" in line:
                k, v = line.split(":", 1)
                k_clean = k.strip().lower()
                val = v.strip()
                parsed[k_clean] = val
                # Guardar también versión sin acentos
                k_no_accents = (
                    k_clean.replace("é", "e")
                    .replace("á", "a")
                    .replace("í", "i")
                    .replace("ó", "o")
                    .replace("ú", "u")
                )
                parsed[k_no_accents] = val
        return parsed
