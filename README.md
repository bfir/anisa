# Anisa

> Copiloto interno multilingüe (ES · EN · AR · FR) para el equipo de Atención al Paciente
> Internacional de un hospital.

Anisa **no es una app para pacientes**: es una herramienta de trabajo para el personal
administrativo que gestiona pacientes internacionales. Desde la interfaz se lleva el día a día
completo (fichas de pacientes, agenda, consultas, medicación, informes, fianzas, facturas y
videoconsultas), y un asistente en lenguaje natural puede preparar esas mismas acciones para que
una persona las apruebe.

**Estado:** demo funcional, desplegada · **Datos 100 % sintéticos** — ningún dato real de pacientes.

## 🔗 Demo en vivo

- **Panel:** https://anisa-rho.vercel.app
- **API:** https://anisa.onrender.com/docs

> La API está en el plan gratuito de Render y "duerme" tras un rato de inactividad — la
> primera petición puede tardar ~50 segundos en responder mientras arranca.

Credenciales de prueba: `coordinador@anisa.dev` / `coord123`.

### Roles

| Rol | Consultar | Crear y modificar datos, enviar mensajes, aprobar acciones del asistente | Leer la auditoría |
|---|---|---|---|
| `administrativo` (personal administrativo) | ✅ | ✅ | — |
| `coordinador` | ✅ | ✅ | — |
| `admin` | ✅ | ✅ | ✅ |

Cualquier otro rol solo puede consultar. `admin` y `administrativo` no tienen credenciales
públicas: sus contraseñas se definen con `ADMIN_PASSWORD` y `ADMINISTRATIVO_PASSWORD` al generar
los datos (si no están definidas, el script genera una aleatoria y la muestra una vez).

---

## El problema

En un servicio de pacientes internacionales, el personal gestiona a diario:

- **Barreras de idioma** — pacientes que hablan español, árabe, inglés o francés.
- **Seguimiento de citas** — recordar quién tiene cita pronto, y reprogramar o cancelar sobre la marcha.
- **Documentación y pagos** — qué pacientes tienen importes pendientes con la aseguradora.

Todo repartido entre varias herramientas y hojas de cálculo, y con tiempos de respuesta ajustados.

## Qué hace Anisa

Todo lo siguiente se hace **desde la interfaz, con formularios**, y también está disponible por API:

- **Pacientes** — alta, edición, listado con búsqueda (nombre, email o pasaporte, sin importar
  tildes), ficha completa y baja lógica (la baja cancela sus citas activas y conserva el historial;
  se puede reactivar).
- **Ficha del paciente** con pestañas: datos, citas, consultas, medicación, informes, fianzas,
  facturas, videoconsultas y mensajes.
- **Agenda (calendario)** — vistas de mes, semana y día con las citas del departamento; crear una
  cita pulsando un hueco, moverla arrastrándola, editarla, confirmarla o cancelarla; filtros por
  especialista y estado (pendiente, confirmada, cancelada, completada); al pulsar una cita se ven
  los datos del paciente y el detalle. La API rechaza citas en el pasado y solapes en la agenda de
  un mismo especialista.
- **Consultas** — registrar (paciente, fecha, motivo, especialista, notas y cita vinculada
  opcional), editar y ver el historial en la ficha.
- **Fianzas** — registrar (importe, fecha, estado), marcar como pagada o devuelta (solo se puede
  devolver lo pagado) y editar.
- **Facturas** — crear con varios conceptos (cantidad × precio), marcar como pagada o pendiente,
  editar mientras está pendiente, y verla en formato de factura imprimible. Numeración
  `F-AAAA-NNNNN`.
- **Informes médicos** — registrar el texto del informe y **resumirlo con el LLM**. El resumen se
  guarda junto al informe y tiene en cuenta la medicación activa (señala, sin recomendar nada, si
  el informe menciona fármacos no registrados o al revés). Editar el texto invalida el resumen.
- **Medicación** — por paciente (nombre, dosis, frecuencia, vía, fechas); se puede suspender.
- **Videoconsultas** — vinculadas a un paciente y a una cita, con una sala de
  [Jitsi Meet](https://meet.jit.si) (gratuita) embebida en la página y un enlace para compartir.
  El nombre de la sala es aleatorio y no contiene datos del paciente.
- **Mensajes reales** — redacta y envía por correo (vía Resend) recordatorios o avisos en el
  idioma del paciente, con historial de envío.
- **Buzón** — los correos que escriben pacientes o personas externas (solicitudes de cita, dudas
  sobre tratamientos, facturación) llegan a una bandeja con carpetas. Cada correo se vincula a la
  ficha cuyo email coincide con el remitente y se clasifica al recibirlo. El asistente puede
  traducirlo, resumirlo, proponer el siguiente paso y redactar un borrador de respuesta en el
  idioma del remitente; nada se crea ni se envía sin que una persona lo haga (ver «Buzón» más abajo).
- **Facturación** — listado de facturas y fianzas de todo el departamento, con filtros por estado.
- **Validación y errores claros** — todos los datos se validan con Pydantic en el backend; la
  interfaz marca el campo concreto que falla y traduce los errores de negocio (solape de agenda,
  paciente de baja…).
- **Un asistente conversacional** (Groq + *tool calling*) que consulta datos y **prepara acciones
  reales** (ver [Asistente con aprobación humana](#asistente-con-aprobación-humana)).
- **Auditoría persistida** — cada acción de escritura hecha desde la interfaz (quién, qué datos,
  qué resultado) y cada pregunta y propuesta del asistente (herramienta, datos, resultado y quién
  la aprobó o descartó) queda en la tabla `auditoria`.
- **Interfaz en cuatro idiomas** — español, inglés, árabe (de derecha a izquierda) y francés.
- **Login con JWT** — cada usuario del equipo inicia sesión y todas las rutas de la API
  requieren su token.
- **Consulta de documentación de aseguradoras (RAG)** — el asistente puede buscar en políticas
  de cobertura, documentación requerida y preautorización de 7 aseguradoras, citando siempre
  el documento y la sección de origen. Ver [RAG sobre documentación](#rag-sobre-documentación-de-aseguradoras).
- **Servidor MCP** — los mismos datos de documentación y auditoría, expuestos de forma
  estandarizada a cualquier cliente compatible con el [Model Context Protocol](https://modelcontextprotocol.io)
  (Claude Desktop, MCP Inspector...). Ver [Servidor MCP](#servidor-mcp).

## Cómo funciona

```
React (Vercel)  ──HTTP + JWT──▶  FastAPI (api/main.py + api/rutas_gestion.py)
                                        │
                     formularios ───────┤                    ┌──▶ Postgres (Supabase)
                                        ▼                    │      (+ pgvector)
                           api/gestion.py (lógica de negocio) ┤
                                        ▲                    └──▶ tabla auditoria
     acción aprobada (api/aprobaciones.py)
                                        ▲
                Asistente (api/agente.py) ──▶ Groq (LLM, tool calling)
                                        │
                                        ├──▶ consultar_documentacion ──▶ Cohere (embeddings)
                                        └──▶ Resend (correo real, solo mensajes)

Cliente MCP (Claude Desktop, Inspector...) ──stdio──▶ mcp_server.py ──▶ misma Postgres (solo lectura)
```

Los formularios y el asistente comparten **una sola capa de lógica** (`api/gestion.py`) y los
mismos esquemas de validación (`api/esquemas.py`): una cita creada desde el calendario y una cita
creada por el asistente pasan exactamente por las mismas comprobaciones.

El asistente es un **agente**: un modelo de lenguaje (vía Groq) interpreta la petición del
usuario y decide qué herramientas ejecutar, encadena los pasos necesarios y devuelve el
resultado. El bucle tiene un límite de 8 pasos y captura errores de cada herramienta para no
romper la petición si algo falla a mitad de camino.

## Stack

| Capa | Tecnología |
|---|---|
| Frontend | React + Vite + React Router + Tailwind CSS v4 |
| API | FastAPI + Pydantic |
| Autenticación | JWT (PyJWT) + contraseñas con argon2 (passlib) |
| Base de datos | PostgreSQL (Supabase) vía SQLAlchemy, migraciones con Alembic |
| Asistente | Groq (LLM) con *tool calling* escrito a mano |
| Correo | Resend (envío real, en modo sandbox a una única bandeja de pruebas) |
| RAG | Cohere (`embed-multilingual-v3.0`, API alojada) + pgvector (extensión de Postgres) |
| Integración | Servidor MCP (SDK oficial de Python) |
| Tests | pytest |
| Despliegue | Render (API) + Vercel (frontend) + Supabase (base de datos) |

## Ejecutar en local

### API

```powershell
git clone https://github.com/bfir/anisa.git
cd anisa
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Crea un archivo `.env` en la raíz con:
```
DATABASE_URL=postgresql://...tu-conexión-a-supabase...
GROQ_API_KEY=tu_clave
SECRET_KEY=una_cadena_aleatoria_larga
RESEND_API_KEY=tu_clave
EMAIL_DEMO_DESTINO=tu_email_de_pruebas
ADMIN_PASSWORD=una_contraseña_segura
```

Opcional en `.env`: `ADMINISTRATIVO_PASSWORD` (contraseña del usuario `administrativo`),
`JITSI_BASE_URL` (servidor de videoconsultas; por defecto `https://meet.jit.si`) y
`BUZON_WEBHOOK_SECRET` (secreto compartido con el proveedor de correo entrante; sin él, la entrada
del buzón está desactivada).

Prepara la base de datos:
```powershell
# Base de datos que YA tiene las tablas de Anisa: aplica las migraciones pendientes
alembic upgrade head

# Base de datos VACÍA (p. ej. un proyecto nuevo de Supabase): crea todo y marca Alembic al día
python -m scripts.inicializar_bd
```

Genera los datos sintéticos (pacientes, citas, consultas, facturas, fianzas, medicación,
informes, videoconsultas y usuarios demo). **Borra los datos existentes.** Los scripts de
`scripts/` (y los tests) necesitan además las dependencias de desarrollo:
```powershell
pip install -r requirements-dev.txt
python -m scripts.generar_datos
```

Para cambiar solo la contraseña de `admin` sin regenerar los datos (usa `ADMIN_PASSWORD` del `.env`):
```powershell
python -m scripts.cambiar_password_admin
```

Arranca la API:
```powershell
uvicorn api.main:app --reload
```

La API estará en `http://localhost:8000/docs`.

### Migraciones (Alembic)

El esquema ya no se crea solo (`Base.metadata.create_all` se retiró): cualquier cambio a
`api/models_orm.py` necesita su migración explícita.

```powershell
# después de cambiar un modelo en api/models_orm.py
alembic revision --autogenerate -m "descripción del cambio"
# revisa el archivo generado en alembic/versions/ antes de aplicarlo
alembic upgrade head
```

`alembic/env.py` toma `DATABASE_URL` de `.env` — no hay ninguna contraseña en `alembic.ini` ni en
el repo.

### Frontend

```powershell
cd frontend
npm install
```

Crea `frontend/.env` con:
```
VITE_API_URL=http://localhost:8000
```

```powershell
npm run dev
```

El panel estará en `http://localhost:5173`.

## RAG sobre documentación de aseguradoras

El asistente tiene una herramienta de solo lectura, `consultar_documentacion`, que busca
semánticamente (no por palabras clave) en 7 documentos sintéticos de políticas de aseguradoras
(`data/documentos/`). Cada pregunta se compara contra fragmentos ya convertidos en vectores
(embeddings) guardados en Postgres con pgvector, y el asistente cita siempre el documento y la
sección de donde sale la información.

Se probó primero con un modelo local (`sentence-transformers`, multilingüe) y se midió su coste
real antes de decidir: **627 MB de RAM** solo por tenerlo cargado, por encima del límite de
512 MB del plan gratuito de Render. Se sustituyó por la API alojada de Cohere
(`embed-multilingual-v3.0`), que no consume memoria en el propio servicio.

**Evaluación (`pytest tests/`), sobre 20 preguntas con respuesta de referencia marcada a mano,
2 de ellas deliberadamente sin respuesta para comprobar que el asistente no se la inventa:**

| Métrica | Resultado |
|---|---|
| Recall@5 de la recuperación | 100 % (18/18 preguntas con respuesta real) |
| Fidelidad (todo lo dicho está en el contexto recuperado, juzgado por un LLM) | 17-19/20 según la tanda* |
| Corrección (coincide con la respuesta de referencia, juzgado por un LLM) | 19-20/20 según la tanda* |
| Recuperación vectorial vs. híbrida (vector + BM25, comparadas con datos) | Empate 100 % en recall@1/3/5 — se mantiene la vectorial por ser más simple |

\* El asistente no usa `temperature=0`, así que el resultado exacto varía ligeramente entre
ejecuciones; siempre se ha mantenido por encima del umbral de aceptación (80 % y 70 % respectivamente).

**Latencia medida** (llamando al servidor MCP como lo haría un cliente real, sesión ya iniciada):
- `buscar_docs`: ~3.6 s por consulta — dominado por la llamada de red a la API de Cohere.
- `consultar_auditoria`: ~0.1-0.4 s por consulta — es solo una consulta SQL, sin llamada externa.

**Coste medido** (no estimado a ojo — verificado contra la página de precios de Cohere a fecha de
este commit): `embed-multilingual-v3.0` cuesta **0,10 $ por millón de tokens de entrada**. Una
pregunta típica (~25 tokens) cuesta por tanto unos **0,0000025 $** — en la práctica, gratis a esta
escala; a un millón de preguntas, costaría unos 2,50 $. `consultar_auditoria` no tiene coste de
API, solo el coste fijo ya existente de Supabase.

## Servidor MCP

Además del asistente conversacional, los mismos datos de solo lectura se exponen por
[MCP](https://modelcontextprotocol.io) (`mcp_server.py`), el protocolo abierto para conectar
herramientas a clientes de IA de forma estandarizada — así Claude Desktop, el MCP Inspector, o
cualquier otro cliente compatible, pueden usarlos sin pasar por el asistente de Anisa. Expone dos
herramientas, ambas de solo lectura (nunca envían mensajes ni modifican citas):

- `buscar_docs(pregunta)` — igual que la herramienta del asistente, busca en la documentación de
  aseguradoras.
- `consultar_auditoria(filtro)` — busca en el historial de preguntas ya hechas al asistente, por
  texto contenido en la pregunta o la respuesta.

**Probarlo con el Inspector visual** (requiere Node.js, ya instalado en este equipo):
```powershell
mcp dev mcp_server.py
```
Abre una interfaz web donde se pueden listar y ejecutar las herramientas a mano.

**Probarlo como lo haría un cliente real**, sin interfaz gráfica (así se verificó en el desarrollo):
un cliente MCP en Python (`mcp.client.stdio.stdio_client` + `mcp.ClientSession`) que arranca
`mcp_server.py` como subproceso, llama a `list_tools()` y a `call_tool(...)`, y lee la respuesta.

**Conectarlo a Claude Desktop:** añadir en su `claude_desktop_config.json`:
```json
{
  "mcpServers": {
    "anisa": {
      "command": "python",
      "args": ["C:/Users/bfir2/proyectos/anisa/mcp_server.py"]
    }
  }
}
```

**Limitación honesta:** este servidor MCP, igual que la API de FastAPI en su endpoint raíz, no
tiene autenticación — cualquiera que lo ejecute en su máquina puede llamarlo. Es aceptable porque
todo son datos sintéticos, pero en un sistema real habría que añadir verificación de token, como
ya tiene el resto de la API.

## Tests

```powershell
pytest tests/test_gestion.py tests/test_aprobaciones.py tests/test_agente_idioma.py
```

Usan SQLite en memoria y sustituyen el LLM y el correo por funciones de prueba, así que no
necesitan servicios externos (`tests/conftest.py` pone variables de entorno de prueba si no hay
`.env`). Cubren los endpoints de gestión (validación, permisos por rol, solapes de agenda,
estados de fianzas y facturas, resúmenes, videoconsultas, auditoría) y el flujo de aprobación
del asistente. Los tests de evaluación del RAG (`test_rag_eval.py`,
`test_comparacion_recuperacion.py`) sí llaman a Cohere, Groq y la base de datos real.

## Buzón (correo entrante)

Los correos externos entran por un webhook: `POST /buzon/entrante`, con el secreto
`BUZON_WEBHOOK_SECRET` en la cabecera `X-Buzon-Secret`. Acepta el JSON de correo entrante de
Postmark (`From`, `Subject`, `TextBody`, `MessageID`…) o un formato propio
(`remitente_email`, `remitente_nombre`, `asunto`, `cuerpo`, `mensaje_id`). Un mismo `Message-ID`
no se guarda dos veces, así que los reintentos del proveedor no duplican correos.

Para activarlo en producción:

1. Aplica la migración: `alembic upgrade head` (crea la tabla `correos_entrantes`).
2. Define `BUZON_WEBHOOK_SECRET` en el servidor de la API.
3. Crea una dirección en el dominio de la clínica (p. ej. `pacientes@…`) en un proveedor de correo
   entrante y apunta su webhook a `https://<api>/buzon/entrante` con esa cabecera. Con Postmark se
   hace desde *Inbound* (cambiando los registros MX del dominio); otros proveedores sirven si se
   adapta el formato en `api/buzon.py` (`normalizar_entrada`).
4. Opcional, para la demo: `python -m scripts.sembrar_buzon` añade cuatro correos de ejemplo sin
   tocar el resto de datos.

Al recibir un correo, Anisa lo vincula a la ficha con el mismo email, detecta el árabe por su
alfabeto y lo clasifica con palabras clave en los cuatro idiomas (sin LLM, para que la entrada no
dependa de un servicio externo). «Analizar con el asistente» pide al LLM traducción, resumen,
propuesta y borrador; el correo se trata como datos de un tercero y el prompt ignora cualquier
instrucción que contenga. Las respuestas, como el resto de mensajes de la demo, se envían al buzón
de pruebas (`EMAIL_DEMO_DESTINO`) y quedan en el historial de la ficha. Cada cambio (leído,
archivado, vinculado, analizado, respondido) se registra en la auditoría.

Antes de usarlo con correos reales de pacientes hay que decidir el plazo de conservación, cifrar
la base de datos y revisar quién puede leer el buzón: son datos de salud.

## Limitaciones conocidas

Este es un proyecto de portfolio en construcción activa. Con honestidad sobre lo que falta:

- **Sin CI** (hay tests con pytest, pero no se ejecutan automáticamente en cada cambio todavía).
- **Videoconsultas con el servicio público de Jitsi:** embebida en la página, `meet.jit.si` corta
  las llamadas a los 5 minutos y pide que la primera persona inicie sesión; para una consulta real
  hay que abrir la sala en otra pestaña (la interfaz lo indica). Una consulta médica real
  necesitaría un servidor de vídeo propio o contratado.
- **Una propuesta del asistente por petición:** en cuanto el asistente prepara una acción, la
  conversación se detiene para que el operador la revise. Lo que dependa de esa acción (p. ej.
  dar de alta a un paciente y después agendarle una cita) requiere una segunda petición.
- **Sin WhatsApp:** el asistente solo está disponible dentro de la aplicación. Conectar WhatsApp
  requiere una cuenta de Meta Business o de un proveedor como Twilio y tiene coste por mensaje.
- **Decisión deliberada:** los mensajes que el asistente propone y una persona aprueba se envían
  por correo real, igual que los manuales, para que el flujo sea completo. En esta demo el destino
  es siempre el buzón de pruebas configurado (`EMAIL_DEMO_DESTINO`), nunca el email del paciente.
- La búsqueda de pacientes filtra en Python para ignorar tildes; es suficiente para el volumen de
  un departamento, no para millones de registros.
- Importes guardados como `Float`; un sistema contable real usaría decimales exactos.
- La tabla antigua `pagos` se conserva solo como histórico: la migración de facturación copió sus
  filas a `facturas` y la aplicación ya no la usa.
- El servidor MCP no tiene autenticación (ver más arriba).

## Hoja de ruta

- [x] API de pacientes, citas, pagos y mensajes (FastAPI + Postgres)
- [x] Autenticación con JWT
- [x] Panel del equipo en React, desplegado
- [x] Envío real de correo (Resend)
- [x] Asistente con herramientas (Groq, tool calling)
- [x] Límite de pasos y manejo de errores en el bucle del asistente
- [x] Auditoría persistida de las acciones del asistente
- [x] RAG sobre documentación de aseguradoras (Cohere + pgvector), con evaluación cuantitativa
- [x] Servidor MCP de solo lectura (documentación + auditoría)
- [x] Tests automatizados (pytest)
- [x] Aprobación humana ("Aprobar / Descartar") antes de que el asistente ejecute una acción
- [x] Gestión completa desde la interfaz: pacientes, consultas, fianzas, facturas, informes,
      medicación y videoconsultas
- [x] Calendario (mes, semana, día) con arrastrar y soltar
- [x] Asistente que prepara acciones reales de escritura, siempre con aprobación humana
- [x] Interfaz en español, inglés, árabe (RTL) y francés
- [x] Buzón de correo entrante con triaje del asistente
- [ ] Integración continua (CI)
- [ ] Canal de WhatsApp (pendiente de decidir proveedor y coste)

## Asistente con aprobación humana

El asistente consulta directamente (búsqueda de pacientes, ficha con medicación, agenda,
facturas pendientes, especialistas, documentación de aseguradoras) y **prepara** acciones de
escritura, que solo se ejecutan si el operador pulsa «Aprobar y ejecutar»:

| Herramienta | Qué propone |
|---|---|
| `crear_paciente`, `actualizar_paciente` | Alta o corrección de datos de un paciente |
| `crear_cita`, `modificar_cita` | Agendar, mover, confirmar o cancelar una cita |
| `registrar_consulta` | Registrar una consulta realizada |
| `crear_factura`, `marcar_factura` | Crear una factura o marcarla como pagada/pendiente |
| `registrar_fianza` | Registrar una fianza |
| `registrar_informe`, `resumir_informe` | Guardar un informe o generar y guardar su resumen |
| `registrar_medicacion` | Añadir medicación a la ficha |
| `crear_videoconsulta` | Crear la sala de vídeo de una cita |
| `enviar_mensaje` | Enviar un mensaje en el idioma del paciente |

Los parámetros de cada herramienta se generan a partir de los mismos esquemas Pydantic que
validan los formularios. Al proponer, los argumentos se validan y la propuesta muestra el
paciente y los datos; al aprobar, la acción se ejecuta con la misma lógica que la interfaz, y en
auditoría quedan la herramienta, los datos, el resultado y quién aprobó. «Descartar» la cancela
sin ejecutar nada. Las propuestas pertenecen al usuario que las solicita y caducan a los 15 minutos.

La aprobación reserva la propuesta antes de ejecutar para impedir reenvíos por doble clic
o repetición de la petición. Una propuesta en curso cuyo resultado no se haya confirmado
debe revisarse antes de solicitar otra. Los cambios de cita comprueban que la cita sigue
igual que cuando se propuso. El correo mantiene el destino de pruebas de la demo.

API: `GET /agente/acciones`, `GET /agente/acciones/{id}` y
`POST /agente/acciones/{id}` con `{"decision": "aprobar"}` o
`{"decision": "rechazar"}`. Todas requieren un operador autenticado.

## Aviso

Proyecto formativo y de portfolio. **Todos los datos son ficticios y generados
automáticamente.** Anisa no se conecta a ningún sistema hospitalario real ni procesa
información real de pacientes.

## Licencia

MIT © 2026 Firdaous Boulahfa El Mourabit
