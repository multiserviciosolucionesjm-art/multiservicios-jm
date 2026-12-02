import os
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from app.database import init_db
from app.routers import chat, crm, webhooks
from app.config import PORT, HOST

app = FastAPI(
    title="Multiservicios y Soluciones JM - Sistema Multi-Agente 24/7",
    description="Sistema inteligente de ventas, filtro, soporte técnico y agendamiento con 3 agentes autónomos y CRM.",
    version="2.0.0"
)

# Habilitar CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Inicializar Base de Datos en el arranque
@app.on_event("startup")
def on_startup():
    init_db()

# Registrar Routers
app.include_router(chat.router)
app.include_router(crm.router)
app.include_router(webhooks.router)

# Servir Archivos Estáticos y Dashboard
STATIC_DIR = Path(__file__).resolve().parent / "static"
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

@app.get("/", include_in_schema=False)
async def serve_index():
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {"message": "Multiservicios y Soluciones JM API en línea 24/7"}

@app.get("/health", tags=["Health"])
def health_check():
    """Endpoint de salud para monitores 24/7 de la nube (Render, Railway, Fly.io)"""
    return {
        "status": "healthy",
        "service": "Multiservicios y Soluciones JM Multi-Agent System",
        "version": "2.0.0"
    }

@app.get("/api/company", tags=["Company"])
def get_company_info():
    """Retorna los canales oficiales de Multiservicios y Soluciones JM"""
    from app.config import (
        COMPANY_NAME, COMPANY_FACEBOOK, COMPANY_INSTAGRAM,
        COMPANY_WHATSAPP, COMPANY_WHATSAPP_LINK
    )
    return {
        "name": COMPANY_NAME,
        "facebook_url": COMPANY_FACEBOOK,
        "instagram_url": COMPANY_INSTAGRAM,
        "whatsapp_number": COMPANY_WHATSAPP,
        "whatsapp_link": COMPANY_WHATSAPP_LINK
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host=HOST, port=PORT, reload=True)
