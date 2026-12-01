# Multiservicios y Soluciones JM - Sistema Inteligente de Ventas y Agendamiento 24/7

Sistema integral multi-agente en la nube para **Multiservicios y Soluciones JM** (instalación, mantenimiento y reparación de aires acondicionados). Diseñado para operar **las 24 horas del día, los 7 días de la semana**, automatizando la captación, filtrado, calificación de prospectos, atención técnica y agendamiento de visitas, con consolidación directa en CRM sin duplicados.

---

## 🤖 Arquitectura de los 3 Agentes

El sistema opera bajo una estricta coordinación entre 3 agentes especializados:

```
[ Cliente por WhatsApp / Web ]
             │
             ▼
 ┌─────────────────────────────────────────────────────────┐
 │ 1. AGENTE CENTRALIZADOR                                 │
 │ - Da la bienvenida y califica necesidad de aire         │
 │ - Recolecta: Nombre, Teléfono, Correo y Dirección       │
 │ - Verifica datos con el cliente                         │
 │ - Reglas de voz: Sin "¿" ni "¡", 5-35 palabras, 1 preg. │
 └───────────────────────────┬─────────────────────────────┘
                             │
            ┌────────────────┴────────────────┐
            ▼                                 ▼
 ┌─────────────────────────┐       ┌─────────────────────────────────────┐
 │ 2. AGENTE CRM           │       │ 3. AGENTE JOSÉ                      │
 │ - Recibe bloque limpio  │       │ - Atención técnica personalizada    │
 │ - Consolida en BD       │       │ - Diagnostica falla y equipo        │
 │ - Cruza sin duplicados  │       │ - Manejo de objeción:               │
 │ - Genera ficha oficial  │       │   "Revisión 10$ descontable"        │
 │ - Guarda fecha/hora     │◄──────┤ - Agenda turno (Mañana o Tarde)     │
 └─────────────────────────┘       └─────────────────────────────────────┘
```

### 1. Agente Centralizador (Filtro y Captura)
- **Función**: Primer contacto con el cliente. Filtra que sea un requerimiento real de aire acondicionado (instalación, mantenimiento preventivo o reparación).
- **Datos obligatorios**: Nombre, Teléfono o WhatsApp, Correo electrónico y Dirección exacta.
- **Verificación**: Antes de transferir, verifica con el cliente que sus datos estén correctos.
- **Voz obligatoria**:
  - Prohibido usar "¿" al inicio. Solo "?" al final.
  - Prohibido usar "¡" al inicio. Solo "!" al final con moderación.
  - 5 a 35 palabras por mensaje (máx 45). Una sola pregunta por turno.
  - Tono venezolano natural y cercano en primera persona ("te cuento", "anoto", "paso").
- **Traspaso**: Al confirmar los datos, envía la ficha al **Agente CRM** y transfiere a **José**.

### 2. Agente José (Servicio Técnico y Agendamiento)
- **Función**: Recibe la conversación tras el centralizador.
- **Diagnóstico**: Identifica tipo de equipo (split, ventana, central) y síntoma (no enfría, bota agua, ruido, no enciende).
- **Regla de oro de precios**:
  > *"La revisión técnica tiene un costo de 10$, y si decides hacer el trabajo con nosotros, esos 10$ se descuentan del total del servicio."*
- **Agendamiento**: Coordina día y franja horaria (Turno Mañana: 8:30 AM - 12:00 PM o Turno Tarde: 2:00 PM - 5:00 PM).
- **Reporte al CRM**: Envía la fecha, hora y notas para agendar formalmente la visita técnica.

### 3. Agente CRM (Consolidación y Persistencia)
- **Función**: Trabaja a nivel interno (no habla con el cliente).
- **Control de duplicados**: Cruza por teléfono/WhatsApp, correo o nombre antes de crear o actualizar.
- **Campos obligatorios**: `Fecha del servicio` y `Hora del servicio` (si aún no se confirman, quedan como `Pendiente por agendar con José`).
- **Ficha consolidada de salida**:
  ```text
  - Cliente: [Nombre]
  - Teléfono/WhatsApp: [Número]
  - Correo: [Correo]
  - Dirección del servicio: [Dirección]
  - Servicio / Requerimiento: [Detalle del servicio]
  - Fecha del servicio: [DD/MM/AAAA o Pendiente por agendar]
  - Hora del servicio: [HH:MM AM/PM o Pendiente por agendar]
  - Reporte de José: [Diagnóstico, cotización o notas del servicio]
  - Estatus del lead/servicio: [Nuevo calificado / Agendado / En proceso / Completado / Reprogramado]
  ```

---

## 🚀 Despliegue en la Nube 24 Horas al Día, 7 Días a la Semana

Para garantizar que el sistema nunca se apague, atienda prospectos de madrugada y fines de semana sin interrupciones:

### Opción 1: Railway (Recomendada con 1 Clic)
1. Crea una cuenta en [Railway.app](https://railway.app).
2. Haz clic en **"New Project"** -> **"Deploy from GitHub repo"**.
3. Selecciona el repositorio de este proyecto.
4. Railway detectará automáticamente el archivo `railway.json` y el `Dockerfile`.
5. En la pestaña **"Variables"**, agrega:
   - `PORT`: `8000`
   - `LLM_PROVIDER`: `gemini` (o `openai` / `groq`)
   - `GEMINI_API_KEY`: Tu clave de Google Gemini API
   - `WHATSAPP_VERIFY_TOKEN`: `multiservicios_webhook_verify_token_2026`
6. ¡Listo! Tendrás una URL pública `https://tu-proyecto.up.railway.app` activa 24/7 con reinicio automático si ocurre algún fallo.

### Opción 2: Render
1. Crea una cuenta en [Render.com](https://render.com).
2. Haz clic en **"New Web Service"** y conecta tu repositorio.
3. El archivo `render.yaml` pre-configura el entorno Docker automáticamente.
4. Selecciona el plan gratuito o básico y configura tus variables de entorno.
5. El endpoint `/health` mantendrá el monitor de salud activo.

### Opción 3: Servidor VPS propio (Ubuntu + Docker Compose)
Si cuentas con un servidor VPS (DigitalOcean, Hetzner, AWS, Linode):
```bash
git clone <tu-repositorio>
cd multiservicios-jm
docker compose up -d --build
```
El contenedor se iniciará con la directiva `restart: always`, asegurando que si el servidor se reinicia, el sistema de agentes vuelva a levantarse de inmediato.

---

## 📲 Integración con WhatsApp Cloud API (Oficial de Meta)

1. Ingresa a [developers.facebook.com](https://developers.facebook.com) y crea una app tipo **Business**.
2. Agrega el producto **WhatsApp**.
3. En la sección **Configuración de WhatsApp -> Webhook**:
   - **URL de devolución de llamada**: `https://tu-dominio-en-la-nube.com/api/webhook/whatsapp`
   - **Token de verificación**: `multiservicios_webhook_verify_token_2026` (o el que configures en `.env`)
4. Suscríbete al campo `messages`.
5. ¡A partir de ese momento, cada cliente que escriba a tu número de WhatsApp será atendido automáticamente por el Agente Centralizador, calificado, transferido a José y guardado en tu CRM!

---

## 💻 Ejecución Local y Pruebas

### 1. Iniciar el Servidor Web y Dashboard
```bash
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
Abre tu navegador en: **`http://localhost:8000`**
- Podrás usar el **Simulador de Chat en Vivo**, probar los botones de flujo rápido y ver cómo se actualiza la ficha del CRM en tiempo real.
- Podrás ver la **Base de Datos de Leads** con filtros y botón de exportar a Excel / CSV.

### 2. Ejecutar Simulación por Terminal
```bash
python test_simulation.py
```

---

## 📁 Estructura del Código
```
multiservicios-jm/
├── app/
│   ├── agents/
│   │   ├── base.py            # Sanitización (sin ¿/¡, longitud) y llamadas a Gemini/OpenAI/Groq
│   │   ├── centralizer.py     # Agente Centralizador (Filtro, captura de datos, verificación)
│   │   ├── jose.py            # Agente José (Técnico AC, 10$ descontables, agenda mañana/tarde)
│   │   ├── crm.py             # Agente CRM (Cruces, formato de salida y persistencia)
│   │   └── orchestrator.py    # Orquestador del flujo entre los 3 agentes
│   ├── routers/
│   │   ├── chat.py            # API REST de chat y simulación
│   │   ├── crm.py             # API de Leads, estadísticas y exportación CSV
│   │   └── webhooks.py        # Webhooks para WhatsApp Cloud API y Telegram
│   ├── static/
│   │   └── index.html         # Dashboard web, simulador de WhatsApp y visor de CRM
│   ├── config.py              # Variables de configuración y entorno
│   ├── database.py            # Modelos SQLite / PostgreSQL con SQLAlchemy
│   └── main.py                # Aplicación FastAPI
├── Dockerfile                 # Imagen Docker optimizada para la nube
├── docker-compose.yml         # Orquestación con persistencia y reinicio 24/7
├── railway.json               # Despliegue en Railway
├── render.yaml                # Despliegue en Render
├── requirements.txt           # Dependencias de Python
└── test_simulation.py         # Script de pruebas automáticas de extremo a extremo
```
