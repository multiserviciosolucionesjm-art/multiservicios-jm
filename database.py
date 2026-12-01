import datetime
from sqlalchemy import create_engine, Column, Integer, String, Text, DateTime, ForeignKey, Index
from sqlalchemy.orm import declarative_base, sessionmaker, relationship
from app.config import DATABASE_URL

connect_args = {"check_same_thread": False} if "sqlite" in DATABASE_URL else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class ClientLead(Base):
    """Ficha consolidada del CRM para Multiservicios y soluciones JM"""
    __tablename__ = "client_leads"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False, default="Cliente por identificar")
    phone = Column(String(50), nullable=False, index=True)
    email = Column(String(150), nullable=True)
    address = Column(Text, nullable=True)
    service_request = Column(Text, nullable=True)
    service_date = Column(String(50), default="Pendiente por agendar con José")
    service_time = Column(String(50), default="Pendiente por agendar con José")
    jose_report = Column(Text, nullable=True, default="Pendiente por reporte de José")
    status = Column(String(80), default="Nuevo calificado")  # Nuevo calificado / Agendado / En proceso / Completado / Reprogramado
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    messages = relationship("ChatMessage", back_populates="lead", cascade="all, delete-orphan")
    events = relationship("CRMEvent", back_populates="lead", cascade="all, delete-orphan")

    def to_crm_format(self) -> str:
        """Entrega el registro consolidado en el formato exacto requerido por el negocio"""
        return (
            f"- Cliente: {self.name or 'Pendiente'}\n"
            f"- Teléfono/WhatsApp: {self.phone or 'Pendiente'}\n"
            f"- Correo: {self.email or 'Pendiente'}\n"
            f"- Dirección del servicio: {self.address or 'Pendiente'}\n"
            f"- Servicio / Requerimiento: {self.service_request or 'Pendiente'}\n"
            f"- Fecha del servicio: {self.service_date or 'Pendiente por agendar con José'}\n"
            f"- Hora del servicio: {self.service_time or 'Pendiente por agendar con José'}\n"
            f"- Reporte de José: {self.jose_report or 'En espera de visita técnica'}\n"
            f"- Estatus del lead/servicio: {self.status}"
        )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "phone": self.phone,
            "email": self.email,
            "address": self.address,
            "service_request": self.service_request,
            "service_date": self.service_date,
            "service_time": self.service_time,
            "jose_report": self.jose_report,
            "status": self.status,
            "created_at": self.created_at.strftime("%Y-%m-%d %H:%M:%S") if self.created_at else None,
            "updated_at": self.updated_at.strftime("%Y-%m-%d %H:%M:%S") if self.updated_at else None,
        }

class ConversationSession(Base):
    """Seguimiento del estado de la conversación con cada usuario"""
    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(100), unique=True, index=True)
    phone = Column(String(50), nullable=True, index=True)
    channel = Column(String(50), default="web")  # web, whatsapp, telegram
    current_agent = Column(String(50), default="centralizer")  # centralizer, jose, completed
    collected_name = Column(String(200), nullable=True)
    collected_phone = Column(String(50), nullable=True)
    collected_email = Column(String(150), nullable=True)
    collected_address = Column(Text, nullable=True)
    collected_service = Column(Text, nullable=True)
    data_verified = Column(Integer, default=0)  # 0: no, 1: si
    lead_id = Column(Integer, ForeignKey("client_leads.id"), nullable=True)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

class ChatMessage(Base):
    """Historial de mensajes de chat"""
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(100), index=True)
    lead_id = Column(Integer, ForeignKey("client_leads.id"), nullable=True)
    sender = Column(String(50))  # client, centralizer, jose, crm, system
    text = Column(Text, nullable=False)
    timestamp = Column(DateTime, default=datetime.datetime.utcnow)

    lead = relationship("ClientLead", back_populates="messages")

class CRMEvent(Base):
    """Auditoría de eventos internos pasados entre agentes"""
    __tablename__ = "crm_events"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("client_leads.id"), nullable=True)
    event_type = Column(String(80))  # HANDOVER_CENTRALIZER_TO_CRM, HANDOVER_TO_JOSE, JOSE_REPORT_TO_CRM
    source_agent = Column(String(50))
    target_agent = Column(String(50))
    payload = Column(Text, nullable=False)
    timestamp = Column(DateTime, default=datetime.datetime.utcnow)

    lead = relationship("ClientLead", back_populates="events")

def init_db():
    Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
