import datetime
import hashlib
import hmac
import json
import unittest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

import app.config as cfg
import app.security as sec
from app.agents.base import sanitize_response
from app.agents.crm import CRMAgent
from app.agents.jose import normalize_service_date
from app.agents.orchestrator import MultiAgentOrchestrator
from app.database import Base, ClientLead, get_db
from app.main import app


def make_test_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)


class TestAgentRulesAndDates(unittest.TestCase):
    def test_sanitize_response_removes_opening_marks_and_limits_questions(self):
        raw = "¿Hola! ¡Qué tal? ¿Cómo estás? ¿Qué aire tienes?"
        cleaned = sanitize_response(raw, max_words=45)
        self.assertNotIn("¿", cleaned)
        self.assertNotIn("¡", cleaned)
        self.assertEqual(cleaned.count("?"), 1)
        self.assertTrue(cleaned.endswith("Qué aire tienes?"))

    def test_normalize_service_date(self):
        ref = datetime.date(2026, 12, 5)  # Sábado
        self.assertEqual(normalize_service_date("hoy en la tarde", today=ref), "05/12/2026")
        self.assertEqual(normalize_service_date("mañana", today=ref), "06/12/2026")
        self.assertEqual(normalize_service_date("en la mañana", today=ref), "07/12/2026")
        self.assertEqual(normalize_service_date("este viernes en la tarde", today=ref), "11/12/2026")
        self.assertEqual(normalize_service_date("el 15/12/2026", today=ref), "15/12/2026")


class TestCRMDeduplication(unittest.TestCase):
    def setUp(self):
        Session = make_test_db()
        self.db = Session()

    def tearDown(self):
        self.db.close()

    def test_deduplicate_by_normalized_phone(self):
        block1 = (
            "- Nombre: Carlos Pérez\n"
            "- Teléfono/WhatsApp: 0414-777-8899\n"
            "- Correo: carlos@example.com\n"
            "- Dirección del servicio: Av Francisco de Miranda\n"
            "- Servicio solicitado: Reparación de aire split"
        )
        lead1 = CRMAgent.process_centralizer_handover(self.db, block1, "s1")

        block2 = (
            "- Nombre: Carlos Perez\n"
            "- Teléfono/WhatsApp: 04147778899\n"
            "- Correo: carlos@example.com\n"
            "- Dirección del servicio: Av Francisco de Miranda Edif Centro\n"
            "- Servicio solicitado: Mantenimiento preventivo"
        )
        lead2 = CRMAgent.process_centralizer_handover(self.db, block2, "s2")

        self.assertEqual(lead1.id, lead2.id)
        self.assertEqual(self.db.query(ClientLead).count(), 1)

    def test_jose_update_sets_schedule(self):
        block = "- Nombre: Ana\n- Teléfono/WhatsApp: 04121112233\n- Dirección del servicio: Chacao"
        lead = CRMAgent.process_centralizer_handover(self.db, block, "s3")
        jose_block = (
            "- Fecha del servicio: 11/12/2026\n"
            "- Hora del servicio: Turno Tarde (2:00 PM a 5:00 PM)\n"
            "- Reporte de José: Split 18000 BTU no enfría.\n"
            "- Estatus: Agendado"
        )
        updated = CRMAgent.process_jose_update(self.db, lead.id, jose_block)
        self.assertEqual(updated.status, "Agendado")
        self.assertEqual(updated.service_date, "11/12/2026")


class TestOrchestratorFlow(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        Session = make_test_db()
        self.db = Session()

    async def asyncTearDown(self):
        self.db.close()

    async def test_full_flow_and_reopen_processes_message(self):
        sid = "test_flow_1"
        turns = [
            "Hola buenas tardes, necesito reparar mi aire acondicionado",
            "Me llamo Andrés Bello, mi número es 04147778899, mi correo es andres@gmail.com y vivo en Av Francisco de Miranda Edif Centro Plaza",
            "Sí, todos mis datos están correctos",
            "Es un split de 18000 BTU, cuánto cuesta la revisión?",
            "Me sirve el turno de la tarde para este viernes",
            "Muchas gracias, nos vemos",
        ]
        last_res = None
        for msg in turns:
            last_res = await MultiAgentOrchestrator.process_user_message(
                db=self.db, session_id=sid, user_message=msg, channel="test"
            )

        self.assertTrue(last_res["call_closed"])
        self.assertEqual(last_res["current_agent"], "completed")
        self.assertEqual(last_res["lead"]["status"], "Agendado")

        # Al reabrir la sesión cerrada, debe procesar la pregunta del cliente (no ignorarla)
        reopen_res = await MultiAgentOrchestrator.process_user_message(
            db=self.db,
            session_id=sid,
            user_message="Disculpa, prefiero cambiar para el lunes en la mañana",
            channel="test",
        )
        self.assertEqual(reopen_res["current_agent"], "jose")
        self.assertIn("Turno Mañana", reopen_res["lead"]["service_time"])


class TestAPISecurityAndEndpoints(unittest.TestCase):
    def setUp(self):
        Session = make_test_db()

        def override_get_db():
            db = Session()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()

    def test_public_and_protected_endpoints(self):
        self.assertEqual(self.client.get("/health").status_code, 200)
        self.assertEqual(self.client.get("/api/leads").status_code, 401)
        self.assertEqual(self.client.get("/api/leads/stats").status_code, 401)

        headers = {"X-API-Key": cfg.ADMIN_API_KEY}
        self.assertEqual(self.client.get("/api/auth/verify", headers=headers).status_code, 200)
        self.assertEqual(self.client.get("/api/leads", headers=headers).status_code, 200)
        self.assertEqual(self.client.get("/api/leads/export/csv", headers=headers).status_code, 200)

    def test_webhook_signatures(self):
        orig_meta = sec.META_APP_SECRET
        orig_tg = sec.TELEGRAM_WEBHOOK_SECRET
        try:
            sec.META_APP_SECRET = "meta_secret_test"
            body = json.dumps({"entry": []}).encode()
            self.assertEqual(self.client.post("/api/webhook/whatsapp", content=body).status_code, 401)
            sig = "sha256=" + hmac.new(b"meta_secret_test", body, hashlib.sha256).hexdigest()
            self.assertEqual(
                self.client.post(
                    "/api/webhook/whatsapp",
                    content=body,
                    headers={"X-Hub-Signature-256": sig},
                ).status_code,
                200,
            )

            sec.TELEGRAM_WEBHOOK_SECRET = "tg_secret_test"
            self.assertEqual(self.client.post("/api/webhook/telegram", json={}).status_code, 403)
            self.assertEqual(
                self.client.post(
                    "/api/webhook/telegram",
                    json={},
                    headers={"X-Telegram-Bot-Api-Secret-Token": "tg_secret_test"},
                ).status_code,
                200,
            )
        finally:
            sec.META_APP_SECRET = orig_meta
            sec.TELEGRAM_WEBHOOK_SECRET = orig_tg


if __name__ == "__main__":
    unittest.main()
