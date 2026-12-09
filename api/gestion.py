"""Lógica de negocio de la gestión diaria (pacientes, citas, consultas, fianzas, facturas,
informes, medicación y videoconsultas).

La usan los dos caminos de escritura de Anisa:
- los endpoints de la API (formularios de la interfaz), en api/rutas_gestion.py
- las acciones aprobadas del asistente, en api/aprobaciones.py

Por eso estas funciones NO hacen commit: quien las llama registra la auditoría y confirma la
transacción, de forma que el cambio y su registro de auditoría se guardan juntos o no se guarda
ninguno.
"""
import os
import secrets
import unicodedata
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session, selectinload

from api import resumenes
from api.esquemas import ESTADOS_CITA_ACTIVOS
from api.models_orm import (
    Auditoria, Cita, Consulta, Factura, Fianza, InformeMedico, LineaFactura, Medicacion,
    Mensaje, Paciente, Videoconsulta,
)

JITSI_BASE_URL = os.getenv("JITSI_BASE_URL", "https://meet.jit.si").rstrip("/")
FORMATO_FECHA_HORA = "%Y-%m-%d %H:%M"


class ErrorNegocio(Exception):
    """Error esperado (dato inexistente, conflicto de agenda…). `codigo` permite a la interfaz
    mostrar el mensaje traducido; `mensaje` es la explicación en español para la API y el agente."""

    def __init__(self, codigo, mensaje, status=409):
        super().__init__(mensaje)
        self.codigo = codigo
        self.mensaje = mensaje
        self.status = status


def _ahora():
    return datetime.now().strftime(FORMATO_FECHA_HORA)


def _hoy():
    return date.today().isoformat()


# ---------- Conversión a dict (la forma que devuelven la API y las herramientas) ----------

def paciente_a_dict(p):
    return {
        "id": p.id, "nombre": p.nombre, "idioma": p.idioma, "pais": p.pais,
        "pasaporte": p.pasaporte, "telefono": p.telefono, "email": p.email,
        "aseguradora": p.aseguradora, "fecha_nacimiento": p.fecha_nacimiento,
        "notas": p.notas, "activo": p.activo is not False, "fecha_baja": p.fecha_baja,
    }


def cita_a_dict(c, videoconsulta_id=None):
    return {
        "id": c.id, "paciente_id": c.paciente_id,
        "paciente_nombre": c.paciente.nombre if c.paciente else None,
        "fecha": c.fecha, "duracion_min": c.duracion_min or 30,
        "especialidad": c.especialidad, "medico": c.medico, "estado": c.estado,
        "notas": c.notas, "videoconsulta_id": videoconsulta_id,
    }


def consulta_a_dict(c):
    return {
        "id": c.id, "paciente_id": c.paciente_id,
        "paciente_nombre": c.paciente.nombre if c.paciente else None,
        "cita_id": c.cita_id, "fecha": c.fecha, "motivo": c.motivo,
        "especialista": c.especialista, "notas": c.notas, "creado_en": c.creado_en,
    }


def fianza_a_dict(f):
    return {
        "id": f.id, "paciente_id": f.paciente_id,
        "paciente_nombre": f.paciente.nombre if f.paciente else None,
        "concepto": f.concepto, "importe": f.importe, "fecha": f.fecha,
        "estado": f.estado, "notas": f.notas,
    }


def _linea_a_dict(linea):
    return {
        "id": linea.id, "concepto": linea.concepto, "cantidad": linea.cantidad,
        "precio_unitario": linea.precio_unitario,
        "importe": round(linea.cantidad * linea.precio_unitario, 2),
    }


def factura_a_dict(f, con_paciente=False):
    lineas = [_linea_a_dict(linea) for linea in f.lineas]
    concepto = lineas[0]["concepto"] if lineas else ""
    if len(lineas) > 1:
        concepto += f" (+{len(lineas) - 1})"
    datos = {
        "id": f.id, "numero": f.numero, "paciente_id": f.paciente_id,
        "paciente_nombre": f.paciente.nombre if f.paciente else None,
        "fecha_emision": f.fecha_emision, "estado": f.estado, "fecha_pago": f.fecha_pago,
        "notas": f.notas, "total": round(sum(linea["importe"] for linea in lineas), 2),
        "concepto": concepto, "lineas": lineas,
    }
    if con_paciente and f.paciente:
        datos["paciente"] = paciente_a_dict(f.paciente)
    return datos


def informe_a_dict(i):
    return {
        "id": i.id, "paciente_id": i.paciente_id, "titulo": i.titulo, "tipo": i.tipo,
        "fecha": i.fecha, "contenido": i.contenido, "resumen": i.resumen,
        "resumen_generado_en": i.resumen_generado_en, "creado_en": i.creado_en,
    }


def medicacion_a_dict(m):
    return {
        "id": m.id, "paciente_id": m.paciente_id, "nombre": m.nombre, "dosis": m.dosis,
        "frecuencia": m.frecuencia, "via": m.via, "fecha_inicio": m.fecha_inicio,
        "fecha_fin": m.fecha_fin, "activa": m.activa is not False, "notas": m.notas,
    }


def enlace_sala(sala):
    return f"{JITSI_BASE_URL}/{sala}"


def videoconsulta_a_dict(v):
    return {
        "id": v.id, "paciente_id": v.paciente_id,
        "paciente_nombre": v.paciente.nombre if v.paciente else None,
        "cita_id": v.cita_id, "medico": v.medico, "fecha": v.fecha, "sala": v.sala,
        "enlace": enlace_sala(v.sala), "estado": v.estado,
    }


# ---------- Auditoría de acciones ----------

def registrar_accion(db: Session, usuario_id, herramienta, argumentos, resultado, origen="interfaz"):
    """Deja constancia de una acción de escritura. No hace commit: va en la misma transacción
    que el cambio que registra."""
    db.add(Auditoria(
        usuario_id=usuario_id,
        pregunta=f"Acción: {herramienta}",
        respuesta="Completada",
        pasos=[{"herramienta": herramienta, "argumentos": argumentos, "resultado": resultado, "error": None}],
        creado_en=_ahora(),
        origen=origen,
    ))


# ---------- Pacientes ----------

def _paciente(db, paciente_id, exigir_activo=False):
    paciente = db.get(Paciente, paciente_id)
    if paciente is None:
        raise ErrorNegocio("paciente_no_encontrado", f"No existe ningún paciente con id {paciente_id}", 404)
    if exigir_activo and paciente.activo is False:
        raise ErrorNegocio("paciente_de_baja", f"El paciente {paciente.nombre} está dado de baja", 409)
    return paciente


def _normalizar(texto):
    """Minúsculas y sin tildes: "García" y "garcia" deben encontrarse igual (los nombres de
    pacientes internacionales llegan escritos de muchas formas)."""
    descompuesto = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in descompuesto if not unicodedata.combining(c)).lower()


def listar_pacientes(db, q=None, incluir_bajas=False, limite=200):
    consulta = db.query(Paciente)
    if not incluir_bajas:
        consulta = consulta.filter(Paciente.activo.isnot(False))
    pacientes = consulta.order_by(Paciente.nombre).all()
    if q and q.strip():
        # Cada palabra buscada tiene que aparecer en nombre, email o pasaporte, en cualquier orden.
        # Se filtra en Python para ignorar tildes sin depender de extensiones de Postgres; con el
        # volumen de un departamento (miles de pacientes, no millones) es suficiente.
        palabras = _normalizar(q).split()
        pacientes = [
            p for p in pacientes
            if all(palabra in _normalizar(f"{p.nombre} {p.email} {p.pasaporte}") for palabra in palabras)
        ]
    return [paciente_a_dict(p) for p in pacientes[:limite]]


def crear_paciente(db, datos):
    paciente = Paciente(**datos, activo=True)
    db.add(paciente)
    db.flush()
    return paciente_a_dict(paciente)


def actualizar_paciente(db, paciente_id, cambios):
    paciente = _paciente(db, paciente_id)
    for campo, valor in cambios.items():
        setattr(paciente, campo, valor)
    db.flush()
    return paciente_a_dict(paciente)


def dar_de_baja_paciente(db, paciente_id):
    paciente = _paciente(db, paciente_id)
    if paciente.activo is False:
        raise ErrorNegocio("paciente_de_baja", "El paciente ya está dado de baja", 409)
    paciente.activo = False
    paciente.fecha_baja = _hoy()
    # Una baja no debe dejar citas vivas en la agenda.
    for cita in db.query(Cita).filter(Cita.paciente_id == paciente_id, Cita.estado.in_(ESTADOS_CITA_ACTIVOS)):
        cita.estado = "cancelada"
    db.flush()
    return paciente_a_dict(paciente)


def reactivar_paciente(db, paciente_id):
    paciente = _paciente(db, paciente_id)
    paciente.activo = True
    paciente.fecha_baja = None
    db.flush()
    return paciente_a_dict(paciente)


def ficha_paciente(db, paciente_id):
    paciente = _paciente(db, paciente_id)
    videos = db.query(Videoconsulta).filter(Videoconsulta.paciente_id == paciente_id).order_by(Videoconsulta.fecha.desc()).all()
    video_por_cita = {v.cita_id: v.id for v in videos if v.estado != "cancelada"}
    citas = db.query(Cita).filter(Cita.paciente_id == paciente_id).order_by(Cita.fecha.desc()).all()
    return {
        "paciente": paciente_a_dict(paciente),
        "citas": [cita_a_dict(c, video_por_cita.get(c.id)) for c in citas],
        "consultas": listar_consultas(db, paciente_id),
        "medicacion": listar_medicacion(db, paciente_id),
        "informes": listar_informes(db, paciente_id),
        "fianzas": listar_fianzas(db, paciente_id=paciente_id),
        "facturas": listar_facturas(db, paciente_id=paciente_id),
        "videoconsultas": [videoconsulta_a_dict(v) for v in videos],
        "mensajes": [
            {"id": m.id, "paciente_id": m.paciente_id, "tipo": m.tipo, "idioma": m.idioma,
             "texto": m.texto, "enviado_en": m.enviado_en, "estado_envio": m.estado_envio}
            for m in db.query(Mensaje).filter(Mensaje.paciente_id == paciente_id).order_by(Mensaje.enviado_en.desc())
        ],
    }


# ---------- Citas ----------

def _cita(db, cita_id):
    cita = db.get(Cita, cita_id)
    if cita is None:
        raise ErrorNegocio("cita_no_encontrada", f"No existe ninguna cita con id {cita_id}", 404)
    return cita


def _videos_por_cita(db, citas):
    ids = [c.id for c in citas]
    if not ids:
        return {}
    videos = db.query(Videoconsulta).filter(Videoconsulta.cita_id.in_(ids), Videoconsulta.estado != "cancelada")
    return {v.cita_id: v.id for v in videos}


def listar_citas(db, desde=None, hasta=None, medico=None, estado=None, paciente_id=None, limite=1000):
    consulta = db.query(Cita).options(selectinload(Cita.paciente))
    if desde:
        consulta = consulta.filter(Cita.fecha >= desde)
    if hasta:
        # `hasta` es inclusivo: "2026-12-31" debe incluir las citas de ese día.
        consulta = consulta.filter(Cita.fecha <= (hasta if len(hasta) > 10 else f"{hasta} 23:59"))
    if medico:
        consulta = consulta.filter(Cita.medico == medico)
    if estado:
        consulta = consulta.filter(Cita.estado == estado)
    if paciente_id:
        consulta = consulta.filter(Cita.paciente_id == paciente_id)
    citas = consulta.order_by(Cita.fecha).limit(limite).all()
    videos = _videos_por_cita(db, citas)
    return [cita_a_dict(c, videos.get(c.id)) for c in citas]


def citas_proximas(db, dias=7):
    ahora = datetime.now()
    citas = (
        db.query(Cita).options(selectinload(Cita.paciente))
        .filter(Cita.estado.in_(ESTADOS_CITA_ACTIVOS))
        .filter(Cita.fecha >= ahora.strftime(FORMATO_FECHA_HORA))
        .filter(Cita.fecha <= (ahora + timedelta(days=dias)).strftime(FORMATO_FECHA_HORA))
        .order_by(Cita.fecha).all()
    )
    videos = _videos_por_cita(db, citas)
    return [cita_a_dict(c, videos.get(c.id)) for c in citas]


def listar_medicos(db):
    filas = db.query(Cita.medico).filter(Cita.medico.isnot(None)).distinct().all()
    return sorted({fila[0] for fila in filas if fila[0]})


def _comprobar_fecha_futura(fecha):
    if fecha < _ahora():
        raise ErrorNegocio("fecha_pasada", "La fecha de la cita debe ser futura", 422)


def _comprobar_agenda(db, medico, fecha, duracion, excluir_id=None):
    """Un especialista no puede tener dos citas activas que se solapen."""
    inicio = datetime.strptime(fecha, FORMATO_FECHA_HORA)
    fin = inicio + timedelta(minutes=duracion)
    candidatas = db.query(Cita).filter(
        Cita.medico == medico,
        Cita.estado.in_(ESTADOS_CITA_ACTIVOS),
        Cita.fecha.like(f"{fecha[:10]}%"),
    )
    for otra in candidatas:
        if otra.id == excluir_id:
            continue
        otra_inicio = datetime.strptime(otra.fecha[:16], FORMATO_FECHA_HORA)
        otra_fin = otra_inicio + timedelta(minutes=otra.duracion_min or 30)
        if inicio < otra_fin and otra_inicio < fin:
            raise ErrorNegocio(
                "conflicto_agenda",
                f"{medico} ya tiene una cita de {otra.fecha[11:16]} a {otra_fin.strftime('%H:%M')} ese día",
                409,
            )


def crear_cita(db, datos):
    _paciente(db, datos["paciente_id"], exigir_activo=True)
    _comprobar_fecha_futura(datos["fecha"])
    _comprobar_agenda(db, datos["medico"], datos["fecha"], datos["duracion_min"])
    cita = Cita(**datos)
    db.add(cita)
    db.flush()
    return cita_a_dict(cita)


def editar_cita(db, cita_id, cambios):
    cita = _cita(db, cita_id)
    cambia_agenda = any(campo in cambios for campo in ("fecha", "duracion_min", "medico"))
    if cita.estado in ("cancelada", "completada") and (cambia_agenda or cambios.get("estado") in ESTADOS_CITA_ACTIVOS):
        raise ErrorNegocio("cita_no_editable", f"La cita está {cita.estado}; crea una nueva en su lugar", 409)
    if "fecha" in cambios and cambios["fecha"] != cita.fecha:
        _comprobar_fecha_futura(cambios["fecha"])
    nuevo_estado = cambios.get("estado", cita.estado)
    if cambia_agenda and nuevo_estado in ESTADOS_CITA_ACTIVOS:
        _comprobar_agenda(
            db, cambios.get("medico", cita.medico), cambios.get("fecha", cita.fecha),
            cambios.get("duracion_min", cita.duracion_min or 30), excluir_id=cita.id,
        )
    for campo, valor in cambios.items():
        setattr(cita, campo, valor)
    if nuevo_estado == "cancelada":
        _cancelar_videos_de_cita(db, cita.id)
    db.flush()
    videos = _videos_por_cita(db, [cita])
    return cita_a_dict(cita, videos.get(cita.id))


def cancelar_cita(db, cita_id):
    cita = _cita(db, cita_id)
    if cita.estado not in ESTADOS_CITA_ACTIVOS:
        raise ErrorNegocio("cita_no_editable", f"La cita ya está {cita.estado}", 409)
    cita.estado = "cancelada"
    _cancelar_videos_de_cita(db, cita.id)
    db.flush()
    return cita_a_dict(cita)


def _cancelar_videos_de_cita(db, cita_id):
    for video in db.query(Videoconsulta).filter(Videoconsulta.cita_id == cita_id, Videoconsulta.estado == "programada"):
        video.estado = "cancelada"


# ---------- Consultas ----------

def _comprobar_cita_del_paciente(db, cita_id, paciente_id):
    if cita_id is None:
        return
    cita = _cita(db, cita_id)
    if cita.paciente_id != paciente_id:
        raise ErrorNegocio("cita_otro_paciente", "La cita indicada pertenece a otro paciente", 422)


def listar_consultas(db, paciente_id=None, limite=500):
    consulta = db.query(Consulta).options(selectinload(Consulta.paciente))
    if paciente_id:
        consulta = consulta.filter(Consulta.paciente_id == paciente_id)
    return [consulta_a_dict(c) for c in consulta.order_by(Consulta.fecha.desc()).limit(limite)]


def crear_consulta(db, datos, usuario_id=None):
    _paciente(db, datos["paciente_id"], exigir_activo=True)
    _comprobar_cita_del_paciente(db, datos.get("cita_id"), datos["paciente_id"])
    consulta = Consulta(**datos, creado_por=usuario_id, creado_en=_ahora())
    db.add(consulta)
    db.flush()
    return consulta_a_dict(consulta)


def editar_consulta(db, consulta_id, cambios):
    consulta = db.get(Consulta, consulta_id)
    if consulta is None:
        raise ErrorNegocio("consulta_no_encontrada", f"No existe ninguna consulta con id {consulta_id}", 404)
    if "cita_id" in cambios:
        _comprobar_cita_del_paciente(db, cambios["cita_id"], consulta.paciente_id)
    for campo, valor in cambios.items():
        setattr(consulta, campo, valor)
    db.flush()
    return consulta_a_dict(consulta)


# ---------- Fianzas ----------

TRANSICIONES_FIANZA = {
    "pendiente": {"pendiente", "pagada"},
    "pagada": {"pagada", "devuelta", "pendiente"},
    "devuelta": {"devuelta", "pagada"},
}


def listar_fianzas(db, paciente_id=None, estado=None, limite=500):
    consulta = db.query(Fianza).options(selectinload(Fianza.paciente))
    if paciente_id:
        consulta = consulta.filter(Fianza.paciente_id == paciente_id)
    if estado:
        consulta = consulta.filter(Fianza.estado == estado)
    return [fianza_a_dict(f) for f in consulta.order_by(Fianza.fecha.desc()).limit(limite)]


def crear_fianza(db, datos):
    _paciente(db, datos["paciente_id"], exigir_activo=True)
    fianza = Fianza(**datos, creado_en=_ahora())
    db.add(fianza)
    db.flush()
    return fianza_a_dict(fianza)


def editar_fianza(db, fianza_id, cambios):
    fianza = db.get(Fianza, fianza_id)
    if fianza is None:
        raise ErrorNegocio("fianza_no_encontrada", f"No existe ninguna fianza con id {fianza_id}", 404)
    nuevo = cambios.get("estado", fianza.estado)
    if nuevo not in TRANSICIONES_FIANZA[fianza.estado]:
        raise ErrorNegocio(
            "transicion_fianza", f"Una fianza {fianza.estado} no puede pasar a {nuevo} (solo se devuelve lo pagado)", 409,
        )
    for campo, valor in cambios.items():
        setattr(fianza, campo, valor)
    db.flush()
    return fianza_a_dict(fianza)


# ---------- Facturas ----------

def _factura(db, factura_id):
    factura = db.get(Factura, factura_id)
    if factura is None:
        raise ErrorNegocio("factura_no_encontrada", f"No existe ninguna factura con id {factura_id}", 404)
    return factura


def listar_facturas(db, paciente_id=None, estado=None, limite=500):
    consulta = db.query(Factura).options(selectinload(Factura.lineas), selectinload(Factura.paciente))
    if paciente_id:
        consulta = consulta.filter(Factura.paciente_id == paciente_id)
    if estado:
        consulta = consulta.filter(Factura.estado == estado)
    return [factura_a_dict(f) for f in consulta.order_by(Factura.fecha_emision.desc(), Factura.id.desc()).limit(limite)]


def obtener_factura(db, factura_id):
    return factura_a_dict(_factura(db, factura_id), con_paciente=True)


def crear_factura(db, datos):
    _paciente(db, datos["paciente_id"], exigir_activo=True)
    factura = Factura(
        paciente_id=datos["paciente_id"], fecha_emision=datos["fecha_emision"],
        estado=datos.get("estado", "pendiente"), notas=datos.get("notas"), creado_en=_ahora(),
        fecha_pago=_hoy() if datos.get("estado") == "pagada" else None,
        lineas=[LineaFactura(**linea) for linea in datos["lineas"]],
    )
    db.add(factura)
    db.flush()
    # El número sale del id para que sea único sin una secuencia aparte.
    factura.numero = f"F-{factura.fecha_emision[:4]}-{factura.id:05d}"
    db.flush()
    return factura_a_dict(factura, con_paciente=True)


def editar_factura(db, factura_id, cambios):
    factura = _factura(db, factura_id)
    if factura.estado == "pagada":
        raise ErrorNegocio("factura_no_editable", "Una factura pagada no se puede modificar; márcala como pendiente primero", 409)
    if "lineas" in cambios:
        factura.lineas = [LineaFactura(**linea) for linea in cambios.pop("lineas")]
    for campo, valor in cambios.items():
        setattr(factura, campo, valor)
    db.flush()
    return factura_a_dict(factura, con_paciente=True)


def cambiar_estado_factura(db, factura_id, estado, fecha_pago=None):
    factura = _factura(db, factura_id)
    factura.estado = estado
    factura.fecha_pago = (fecha_pago or _hoy()) if estado == "pagada" else None
    db.flush()
    return factura_a_dict(factura, con_paciente=True)


# ---------- Informes médicos ----------

def _informe(db, informe_id):
    informe = db.get(InformeMedico, informe_id)
    if informe is None:
        raise ErrorNegocio("informe_no_encontrado", f"No existe ningún informe con id {informe_id}", 404)
    return informe


def listar_informes(db, paciente_id):
    informes = db.query(InformeMedico).filter(InformeMedico.paciente_id == paciente_id).order_by(InformeMedico.fecha.desc(), InformeMedico.id.desc())
    return [informe_a_dict(i) for i in informes]


def crear_informe(db, datos, usuario_id=None):
    _paciente(db, datos["paciente_id"], exigir_activo=True)
    informe = InformeMedico(**datos, creado_por=usuario_id, creado_en=_ahora())
    db.add(informe)
    db.flush()
    return informe_a_dict(informe)


def editar_informe(db, informe_id, cambios):
    informe = _informe(db, informe_id)
    if "contenido" in cambios and cambios["contenido"] != informe.contenido:
        # El resumen anterior ya no corresponde al texto nuevo.
        informe.resumen = None
        informe.resumen_generado_en = None
    for campo, valor in cambios.items():
        setattr(informe, campo, valor)
    db.flush()
    return informe_a_dict(informe)


def resumir_informe(db, informe_id, idioma="es"):
    """Genera el resumen con el LLM (teniendo en cuenta la medicación activa) y lo guarda."""
    informe = _informe(db, informe_id)
    paciente = _paciente(db, informe.paciente_id)
    medicacion = [m for m in listar_medicacion(db, informe.paciente_id) if m["activa"]]
    try:
        texto = resumenes.resumir(informe_a_dict(informe), paciente_a_dict(paciente), medicacion, idioma)
    except Exception as error:
        raise ErrorNegocio("llm_no_disponible", "No se ha podido generar el resumen; inténtalo de nuevo más tarde", 503) from error
    informe.resumen = texto
    informe.resumen_generado_en = _ahora()
    db.flush()
    return informe_a_dict(informe)


# ---------- Medicación ----------

def listar_medicacion(db, paciente_id):
    filas = db.query(Medicacion).filter(Medicacion.paciente_id == paciente_id).order_by(Medicacion.activa.desc(), Medicacion.fecha_inicio.desc())
    return [medicacion_a_dict(m) for m in filas]


def crear_medicacion(db, datos):
    _paciente(db, datos["paciente_id"], exigir_activo=True)
    medicacion = Medicacion(**datos, activa=not datos.get("fecha_fin") or datos["fecha_fin"] >= _hoy(), creado_en=_ahora())
    db.add(medicacion)
    db.flush()
    return medicacion_a_dict(medicacion)


def editar_medicacion(db, medicacion_id, cambios):
    medicacion = db.get(Medicacion, medicacion_id)
    if medicacion is None:
        raise ErrorNegocio("medicacion_no_encontrada", f"No existe ninguna medicación con id {medicacion_id}", 404)
    for campo, valor in cambios.items():
        setattr(medicacion, campo, valor)
    if medicacion.fecha_fin and medicacion.fecha_fin < medicacion.fecha_inicio:
        raise ErrorNegocio("fechas_medicacion", "La fecha de fin no puede ser anterior a la de inicio", 422)
    if cambios.get("activa") is False and not medicacion.fecha_fin:
        medicacion.fecha_fin = _hoy()
    db.flush()
    return medicacion_a_dict(medicacion)


# ---------- Videoconsultas ----------

def listar_videoconsultas(db, desde=None, paciente_id=None, estado=None, limite=300):
    consulta = db.query(Videoconsulta).options(selectinload(Videoconsulta.paciente))
    if desde:
        consulta = consulta.filter(Videoconsulta.fecha >= desde)
    if paciente_id:
        consulta = consulta.filter(Videoconsulta.paciente_id == paciente_id)
    if estado:
        consulta = consulta.filter(Videoconsulta.estado == estado)
    return [videoconsulta_a_dict(v) for v in consulta.order_by(Videoconsulta.fecha).limit(limite)]


def obtener_videoconsulta(db, videoconsulta_id):
    video = db.get(Videoconsulta, videoconsulta_id)
    if video is None:
        raise ErrorNegocio("videoconsulta_no_encontrada", f"No existe ninguna videoconsulta con id {videoconsulta_id}", 404)
    return videoconsulta_a_dict(video)


def crear_videoconsulta(db, datos, usuario_id=None):
    cita = _cita(db, datos["cita_id"])
    if cita.estado not in ESTADOS_CITA_ACTIVOS:
        raise ErrorNegocio("cita_no_editable", f"La cita está {cita.estado}", 409)
    _paciente(db, cita.paciente_id, exigir_activo=True)
    existente = db.query(Videoconsulta).filter(
        Videoconsulta.cita_id == cita.id, Videoconsulta.estado == "programada",
    ).first()
    if existente:
        raise ErrorNegocio("videoconsulta_existente", "Esa cita ya tiene una videoconsulta programada", 409)
    video = Videoconsulta(
        paciente_id=cita.paciente_id, cita_id=cita.id, medico=datos.get("medico") or cita.medico,
        fecha=cita.fecha, sala=f"anisa-demo-{secrets.token_hex(10)}", estado="programada",
        creado_por=usuario_id, creado_en=_ahora(),
    )
    db.add(video)
    db.flush()
    return videoconsulta_a_dict(video)


def cambiar_estado_videoconsulta(db, videoconsulta_id, estado):
    video = db.get(Videoconsulta, videoconsulta_id)
    if video is None:
        raise ErrorNegocio("videoconsulta_no_encontrada", f"No existe ninguna videoconsulta con id {videoconsulta_id}", 404)
    video.estado = estado
    db.flush()
    return videoconsulta_a_dict(video)
