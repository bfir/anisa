import json
from datetime import date

from api import aprobaciones
from api import gestion
from api import rag
from api.esquemas import ESTADOS_CITA_ACTIVOS
from api.llm import MODELO, cliente  # noqa: F401  (los tests sustituyen cliente.chat.completions.create)

MAX_PASOS = 8  # evita bucles infinitos si el modelo no deja de pedir herramientas


# ---------- Herramientas de lectura (se ejecutan directamente) ----------

def _ficha_para_agente(db, paciente_id):
    """La ficha completa, recortada a lo útil para responder (sin textos larguísimos)."""
    ficha = gestion.ficha_paciente(db, paciente_id)
    hoy = date.today().isoformat()
    return {
        "paciente": ficha["paciente"],
        "medicacion_activa": [m for m in ficha["medicacion"] if m["activa"]],
        "medicacion_anterior": [m for m in ficha["medicacion"] if not m["activa"]][:5],
        "proximas_citas": [c for c in ficha["citas"] if c["fecha"] >= hoy and c["estado"] in ESTADOS_CITA_ACTIVOS],
        "citas_anteriores": [c for c in ficha["citas"] if c["fecha"] < hoy][:5],
        "consultas_recientes": ficha["consultas"][:5],
        "informes": [
            {**{k: i[k] for k in ("id", "titulo", "tipo", "fecha", "resumen")}, "extracto": i["contenido"][:600]}
            for i in ficha["informes"][:5]
        ],
        "facturas_pendientes": [f for f in ficha["facturas"] if f["estado"] == "pendiente"],
        "fianzas": ficha["fianzas"],
        "videoconsultas_programadas": [v for v in ficha["videoconsultas"] if v["estado"] == "programada"],
    }


def _compacto(valor):
    """Quita los campos vacíos (None, "", []) del resultado antes de enviarlo al modelo: con el
    límite de tokens por minuto de Groq, cada campo cuenta."""
    if isinstance(valor, dict):
        return {k: _compacto(v) for k, v in valor.items() if v not in (None, "", [])}
    if isinstance(valor, list):
        return [_compacto(v) for v in valor]
    return valor


def _herramientas_lectura(db):
    return {
        "buscar_pacientes": lambda nombre, **_: gestion.listar_pacientes(db, nombre, limite=20),
        "ficha_paciente": lambda paciente_id, **_: _ficha_para_agente(db, paciente_id),
        "listar_citas": lambda desde=None, hasta=None, medico=None, estado=None, paciente_id=None, **_: gestion.listar_citas(
            db, desde, hasta, medico, estado, paciente_id, limite=60,
        ),
        "citas_proximas": lambda dias=7, **_: gestion.citas_proximas(db, dias),
        "listar_medicos": lambda **_: gestion.listar_medicos(db),
        "facturas_pendientes": lambda **_: gestion.listar_facturas(db, estado="pendiente", limite=50),
        "consultar_documentacion": lambda pregunta, **_: rag.buscar_contexto(db, pregunta),
    }


def _funcion(nombre, descripcion, propiedades=None, requeridos=()):
    return {
        "type": "function",
        "function": {
            "name": nombre,
            "description": descripcion,
            "parameters": {"type": "object", "properties": propiedades or {}, "required": list(requeridos)},
        },
    }


DEFINICIONES_LECTURA = [
    _funcion("buscar_pacientes", "Busca pacientes activos por nombre, email o pasaporte. Devuelve su id.",
             {"nombre": {"type": "string", "description": "Texto a buscar"}}, ["nombre"]),
    _funcion("ficha_paciente",
             "Ficha completa de un paciente: datos, medicación activa, citas, consultas, informes "
             "(con su resumen), facturas pendientes, fianzas y videoconsultas. Úsala antes de responder "
             "cualquier cosa sobre un paciente concreto.",
             {"paciente_id": {"type": "integer"}}, ["paciente_id"]),
    _funcion("listar_citas", "Citas en un rango de fechas (máx. 60), filtrables por paciente, especialista o estado.",
             {"paciente_id": {"type": "integer"},
              "desde": {"type": "string", "description": "AAAA-MM-DD"},
              "hasta": {"type": "string", "description": "AAAA-MM-DD (incluido)"},
              "medico": {"type": "string"},
              "estado": {"type": "string", "enum": ["pendiente", "confirmada", "cancelada", "completada"]}},
             ["desde", "hasta"]),
    _funcion("citas_proximas", "Citas pendientes o confirmadas de los próximos N días.",
             {"dias": {"type": "integer", "description": "Número de días hacia adelante"}}),
    _funcion("listar_medicos", "Lista de especialistas que aparecen en la agenda."),
    _funcion("facturas_pendientes", "Facturas pendientes de cobro, con paciente, conceptos y total."),
    _funcion("consultar_documentacion",
             "Busca en la documentación de referencia del equipo (políticas de aseguradoras: cobertura, "
             "documentación requerida, preautorización, copagos). Devuelve fragmentos con su documento y "
             "sección de origen, que debes citar en la respuesta.",
             {"pregunta": {"type": "string", "description": "La pregunta o tema a buscar, en lenguaje natural"}},
             ["pregunta"]),
]


# ---------- Herramientas de escritura (solo proponen; se ejecutan al aprobarlas) ----------

def _simplificar(esquema, definiciones):
    """Convierte el JSON Schema de Pydantic en uno más simple para el modelo: resuelve las
    referencias ($ref), quita los títulos y convierte "X o null" en "X"."""
    if isinstance(esquema, list):
        return [_simplificar(e, definiciones) for e in esquema]
    if not isinstance(esquema, dict):
        return esquema
    if "$ref" in esquema:
        return _simplificar(definiciones[esquema["$ref"].split("/")[-1]], definiciones)
    if "anyOf" in esquema:
        opciones = [o for o in esquema["anyOf"] if o.get("type") != "null"]
        admite_null = len(opciones) < len(esquema["anyOf"])
        if len(opciones) == 1:
            base = {k: v for k, v in esquema.items() if k not in ("anyOf", "default")}
            simple = _simplificar({**opciones[0], **base}, definiciones)
            # Groq valida los argumentos contra el esquema: si el campo es opcional, el modelo
            # tiene que poder mandar null (si no, la llamada entera falla con 400).
            if admite_null and isinstance(simple.get("type"), str):
                simple["type"] = [simple["type"], "null"]
                if "enum" in simple:
                    simple["enum"] = [*simple["enum"], None]
            return simple
    return {
        clave: _simplificar(valor, definiciones)
        for clave, valor in esquema.items()
        if clave not in OMITIR_EN_ESQUEMA and not (clave == "default" and valor is None)
    }


# Lo que no aporta al modelo y ocupa tokens: los límites se validan igualmente con Pydantic al
# proponer, y si algo no cumple, el error vuelve al modelo para que lo corrija.
OMITIR_EN_ESQUEMA = {
    "title", "$defs", "additionalProperties", "maxLength", "minLength", "maximum", "minimum",
    "exclusiveMinimum", "maxItems", "minItems",
}


def _definicion_accion(nombre, tipo):
    esquema = tipo.esquema.model_json_schema()
    parametros = _simplificar(esquema, esquema.get("$defs", {}))
    parametros["type"] = "object"
    parametros.setdefault("properties", {})
    parametros.pop("description", None)
    parametros["required"] = esquema.get("required", [])
    return {
        "type": "function",
        "function": {
            "name": nombre,
            "description": tipo.descripcion + " Requiere aprobación humana: solo prepara la propuesta.",
            "parameters": parametros,
        },
    }


DEFINICIONES_HERRAMIENTAS = DEFINICIONES_LECTURA + [
    _definicion_accion(nombre, tipo) for nombre, tipo in aprobaciones.ACCIONES.items()
]


def construir_herramientas(db, usuario_id=None, pregunta="", idioma="es"):
    herramientas = _herramientas_lectura(db)
    for nombre in aprobaciones.ACCIONES:
        herramientas[nombre] = lambda _nombre=nombre, **argumentos: aprobaciones.proponer(
            db, usuario_id, pregunta, idioma, _nombre, argumentos
        )
    return herramientas


SYSTEM_PROMPT = """Eres Anisa, la asistente del equipo de Atención al Paciente Internacional de un hospital.
Hoy es {hoy}. Responde de forma breve y clara en {idioma_respuesta}.

Puedes consultar pacientes, su ficha (incluida la medicación), la agenda, las facturas pendientes y la
documentación de aseguradoras. También puedes preparar acciones: dar de alta o corregir pacientes,
agendar, mover, confirmar o cancelar citas, registrar consultas, fianzas, facturas, informes y
medicación, resumir informes, crear videoconsultas y redactar mensajes.

Reglas:
- Toda acción de escritura requiere aprobación explícita del operador, pero esa aprobación la da con un
  botón en la interfaz, no por chat. Por eso, cuando te pidan una acción y tengas los datos
  obligatorios, LLAMA DIRECTAMENTE a la herramienta de escritura: ella crea la propuesta que el
  operador aprueba o descarta. No describas la acción en texto ni pidas "¿confirmas?" en el chat.
  Nunca afirmes que algo ya se ha hecho.
- Para las citas de un paciente concreto usa ficha_paciente (o listar_citas con paciente_id), no la
  agenda de todo el departamento.
- Antes de proponer una acción sobre un paciente, identifícalo con buscar_pacientes; si hay varios
  candidatos o falta un dato obligatorio (fecha, especialista, importe…), pregunta en vez de inventarlo.
- Las fechas van en formato AAAA-MM-DD y las horas en AAAA-MM-DD HH:MM. Interpreta "mañana", "el
  lunes", etc. a partir de la fecha de hoy.
- Cuando respondas sobre un paciente, consulta su ficha y ten en cuenta la medicación activa
  registrada (por ejemplo, menciónala si es relevante para una cita o un informe). No des consejo
  clínico: las dudas sobre medicación o interacciones son para el médico.
- Redacta los mensajes al paciente en el idioma del paciente.
- Si usas consultar_documentacion, cita el documento y la sección de donde sale la información; si
  no encuentra nada relevante, dilo claramente en vez de inventar una respuesta."""


IDIOMAS_RESPUESTA = {"es": "español", "en": "inglés", "ar": "árabe", "fr": "francés"}
ERRORES_PROVEEDOR = {
    "es": "No se ha podido obtener una respuesta del asistente. Revisa el estado de las citas y los mensajes antes de repetir la petición.",
    "en": "The assistant could not return a response. Check appointments and messages before repeating the request.",
    "ar": "تعذر على المساعد تقديم رد. تحقق من المواعيد والرسائل قبل تكرار الطلب.",
    "fr": "L’assistant n’a pas pu fournir de réponse. Vérifiez les rendez-vous et les messages avant de répéter la demande.",
}
ERRORES_LIMITE = {
    "es": "No he podido completar la petición tras varios pasos. Prueba a dividirla en una tarea más pequeña.",
    "en": "I could not complete the request after several steps. Try splitting it into a smaller task.",
    "ar": "تعذر إكمال الطلب بعد عدة خطوات. حاول تقسيمه إلى مهمة أصغر.",
    "fr": "Je n’ai pas pu terminer la demande après plusieurs étapes. Essayez de la diviser en une tâche plus simple.",
}
REVISION_ACCIONES = {
    "es": "He preparado las acciones. Revísalas y apruébalas o descártalas: todavía no se ha ejecutado nada.",
    "en": "I have prepared the actions. Review them and approve or discard each one. No messages have been sent and nothing has been changed yet.",
    "ar": "جهّزتُ الإجراءات. راجعها ووافق على كل إجراء أو ارفضه: لم يُنفَّذ أي شيء بعد.",
    "fr": "J’ai préparé les actions. Vérifiez-les et approuvez ou refusez chacune : rien n’a encore été exécuté.",
}


class ErrorAgente(RuntimeError):
    def __init__(self, mensaje, pasos):
        super().__init__(mensaje)
        self.pasos = pasos


def preguntar(pregunta, db, idioma="es", usuario_id=None):
    """Devuelve una tupla: (respuesta_final_en_texto, lista_de_pasos_dados)."""
    herramientas_disponibles = construir_herramientas(db, usuario_id, pregunta, idioma)
    mensajes = [
        {"role": "system", "content": SYSTEM_PROMPT.format(
            idioma_respuesta=IDIOMAS_RESPUESTA[idioma], hoy=date.today().strftime("%Y-%m-%d (%A)"),
        )},
        {"role": "user", "content": pregunta},
    ]
    pasos = []

    for _ in range(MAX_PASOS):
        respuesta = None
        for intento in range(2):  # un reintento: Groq falla a veces al generar la llamada a herramienta
            try:
                respuesta = cliente.chat.completions.create(
                    model=MODELO,
                    messages=mensajes,
                    tools=DEFINICIONES_HERRAMIENTAS,
                )
                break
            except Exception as excepcion:
                if intento == 1:
                    raise ErrorAgente(ERRORES_PROVEEDOR.get(idioma, ERRORES_PROVEEDOR["es"]), pasos) from excepcion
        mensaje = respuesta.choices[0].message

        if not mensaje.tool_calls:
            return mensaje.content, pasos

        mensajes.append(
            {
                "role": "assistant",
                "content": mensaje.content,
                "tool_calls": [
                    {
                        "id": llamada.id,
                        "type": "function",
                        "function": {
                            "name": llamada.function.name,
                            "arguments": llamada.function.arguments,
                        },
                    }
                    for llamada in mensaje.tool_calls
                ],
            }
        )

        for llamada in mensaje.tool_calls:
            # El modelo a veces deforma el nombre ("functions.listar_citas", espacios de ancho cero).
            nombre_funcion = llamada.function.name.replace("\u200b", "").strip().split(".")[-1]
            argumentos = None
            resultado = None
            error = None
            try:
                argumentos = json.loads(llamada.function.arguments)
                funcion = herramientas_disponibles[nombre_funcion]
                resultado = funcion(**argumentos)
            except Exception as excepcion:
                db.rollback()  # deja la sesión limpia si la herramienta falló a mitad de un commit
                error = excepcion.mensaje if isinstance(excepcion, gestion.ErrorNegocio) else str(excepcion)

            pasos.append(
                {
                    "herramienta": nombre_funcion,
                    "argumentos": argumentos,
                    "resultado": resultado,
                    "error": error,
                }
            )

            mensajes.append(
                {
                    "role": "tool",
                    "tool_call_id": llamada.id,
                    "content": json.dumps(
                        {"resultado": _compacto(resultado), "error": error}, ensure_ascii=False, default=str
                    ),
                }
            )

        if any(
            paso["herramienta"] in aprobaciones.HERRAMIENTAS_ACCION
            and paso["error"] is None
            for paso in pasos
        ):
            return REVISION_ACCIONES[idioma], pasos

    raise ErrorAgente(ERRORES_LIMITE.get(idioma, ERRORES_LIMITE["es"]), pasos)
