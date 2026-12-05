import csv
import io
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.database import get_db, ClientLead, CRMEvent
from app.security import verify_admin_access

router = APIRouter(
    prefix="/api/leads",
    tags=["CRM"],
    dependencies=[Depends(verify_admin_access)],
)

class LeadUpdateRequest(BaseModel):
    status: Optional[str] = None
    service_date: Optional[str] = None
    service_time: Optional[str] = None
    jose_report: Optional[str] = None
    address: Optional[str] = None

@router.get("")
def list_leads(
    status: Optional[str] = None,
    search: Optional[str] = None,
    db: Session = Depends(get_db)
):
    query = db.query(ClientLead)
    if status:
        query = query.filter(ClientLead.status == status)
    if search:
        search_fmt = f"%{search}%"
        query = query.filter(
            (ClientLead.name.ilike(search_fmt)) |
            (ClientLead.phone.ilike(search_fmt)) |
            (ClientLead.email.ilike(search_fmt))
        )
    leads = query.order_by(ClientLead.updated_at.desc()).all()
    return [lead.to_dict() for lead in leads]

@router.get("/stats")
def get_stats(db: Session = Depends(get_db)):
    total = db.query(ClientLead).count()
    agendados = db.query(ClientLead).filter(ClientLead.status == "Agendado").count()
    calificados = db.query(ClientLead).filter(ClientLead.status == "Nuevo calificado").count()
    en_proceso = db.query(ClientLead).filter(ClientLead.status == "En proceso").count()
    completados = db.query(ClientLead).filter(ClientLead.status == "Completado").count()

    return {
        "total_leads": total,
        "agendados": agendados,
        "calificados": calificados,
        "en_proceso": en_proceso,
        "completados": completados,
        "conversion_rate": round((agendados / total * 100), 1) if total > 0 else 0
    }

@router.get("/{lead_id}")
def get_lead(lead_id: int, db: Session = Depends(get_db)):
    lead = db.query(ClientLead).filter(ClientLead.id == lead_id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead no encontrado")
    
    events = db.query(CRMEvent).filter(CRMEvent.lead_id == lead_id).order_by(CRMEvent.timestamp.asc()).all()
    
    return {
        "lead": lead.to_dict(),
        "crm_formatted": lead.to_crm_format(),
        "events": [
            {
                "id": e.id,
                "event_type": e.event_type,
                "source": e.source_agent,
                "target": e.target_agent,
                "payload": e.payload,
                "timestamp": e.timestamp.strftime("%Y-%m-%d %H:%M:%S")
            }
            for e in events
        ]
    }

@router.put("/{lead_id}")
def update_lead(lead_id: int, req: LeadUpdateRequest, db: Session = Depends(get_db)):
    lead = db.query(ClientLead).filter(ClientLead.id == lead_id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead no encontrado")

    if req.status:
        lead.status = req.status
    if req.service_date:
        lead.service_date = req.service_date
    if req.service_time:
        lead.service_time = req.service_time
    if req.jose_report:
        lead.jose_report = req.jose_report
    if req.address:
        lead.address = req.address

    db.commit()
    db.refresh(lead)
    return {"status": "ok", "lead": lead.to_dict()}

@router.get("/export/csv")
def export_csv(db: Session = Depends(get_db)):
    leads = db.query(ClientLead).order_by(ClientLead.id.desc()).all()
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Encabezados
    writer.writerow([
        "ID", "Cliente", "Teléfono/WhatsApp", "Correo", "Dirección",
        "Servicio / Requerimiento", "Fecha Servicio", "Hora Servicio",
        "Reporte José", "Estatus", "Fecha Creación"
    ])
    
    for l in leads:
        writer.writerow([
            l.id, l.name, l.phone, l.email, l.address,
            l.service_request, l.service_date, l.service_time,
            l.jose_report, l.status, l.created_at.strftime("%Y-%m-%d %H:%M") if l.created_at else ""
        ])
    
    output.seek(0)
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=leads_multiservicios_jm.csv"}
    )
