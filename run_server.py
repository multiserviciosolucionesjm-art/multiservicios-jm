import uvicorn
from app.config import PORT, HOST

if __name__ == "__main__":
    print("=" * 60)
    print(" INICIANDO MULTISERVICIOS Y SOLUCIONES JM (24/7)")
    print(f" Servidor disponible en: http://localhost:{PORT}")
    print(f" Documentación API en:   http://localhost:{PORT}/docs")
    print("=" * 60)
    uvicorn.run("app.main:app", host="0.0.0.0", port=PORT, log_level="info")
