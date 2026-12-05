"""
Script de Simulación Automatizada para Multiservicios y Soluciones JM
Prueba la interacción completa de los 3 agentes de punta a punta:
1. Centralizador (Filtro, Captura de Datos y Verificación)
2. CRM (Consolidación sin duplicados)
3. José (Soporte Técnico AC, 10$ descontables y Agendamiento)
"""

import asyncio
import uuid
from app.database import SessionLocal, init_db, ClientLead
from app.agents.orchestrator import MultiAgentOrchestrator

async def run_test():
    print("=" * 70)
    print(" INICIANDO PRUEBA DE SIMULACIÓN MULTI-AGENTE (JM 2026)")
    print("=" * 70)

    init_db()
    db = SessionLocal()
    session_id = f"test_sim_{uuid.uuid4().hex[:8]}"

    dialogue = [
        "Hola buenas tardes, necesito reparar mi aire acondicionado",
        "Me llamo Andrés Bello, mi número es 04147778899, mi correo es andres@gmail.com y vivo en Av Francisco de Miranda Edif Centro Plaza",
        "Sí, todos mis datos están correctos",
        "Es un aire split de 18000 BTU que no está enfriando nada, solo bota aire como ventilador. Cuánto me cuesta la revisión?",
        "Perfecto, me parece muy bien. Me sirve el turno de la tarde para este viernes",
        "No, muchas gracias, todo claro, nos vemos el viernes"
    ]

    for turn, user_msg in enumerate(dialogue, 1):
        print(f"\n[CLIENTE]: {user_msg}")
        
        result = await MultiAgentOrchestrator.process_user_message(
            db=db,
            session_id=session_id,
            user_message=user_msg,
            channel="test"
        )

        for m in result["messages"]:
            agent_label = "JOSÉ" if m["agent"] == "jose" else "CENTRALIZADOR"
            print(f"[{agent_label}]: {m['text']}")

        if result.get("crm_updated"):
            print("\n>>> [SISTEMA CRM]: Ficha consolidada actualizada:")
            print(result.get("crm_sheet"))
        if result.get("call_closed"):
            print(f">>> [CIERRE DE LLAMADA]: Agente={result.get('current_agent')}, call_closed={result.get('call_closed')}")

    # Inspeccionar ficha final en base de datos
    lead = db.query(ClientLead).filter(ClientLead.phone.ilike("%04147778899%")).first()
    if lead:
        print("\n" + "=" * 70)
        print(" FICHA FINAL CONSOLIDADA EN LA BASE DE DATOS:")
        print("=" * 70)
        print(lead.to_crm_format())
        print("=" * 70)

    db.close()

if __name__ == "__main__":
    asyncio.run(run_test())
