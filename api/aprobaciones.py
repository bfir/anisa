"""Aprobación humana de las acciones del asistente.

El agente nunca escribe directamente: cada herramienta de escritura llama a `proponer`, que valida
los argumentos con el mismo esquema Pydantic que usan los formularios y guarda la propuesta en
`auditoria` (estado "pendiente", caduca a los 15 minutos). Solo cuando el operador pulsa Aprobar,
`decidir` ejecuta la acción con la misma lógica de api/gestion.py que usa la interfaz, y deja en ese
mismo registro de auditoría la herramienta, los datos, el resultado y quién aprobó.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Callable

from fastapi import HTTPException
from sqlalchemy.orm import Session

from api import db as db_module
from api import gestion
from api.auth import ROLES_OPERATIVOS
from api.esquemas import (
    ESTADOS_CITA_ACTIVOS, CitaDatos, ConsultaDatos, FacturaDatos, FacturaEstadoAgente, FianzaDatos,
    InformeDatos, MedicacionDatos, PacienteCambios, PacienteDatos, ResumirInformeAgente,
    VideoconsultaDatos,
)
from api.models_orm import Auditoria, Cita, Factura, InformeMedico, Usuario
from api.modelos import AccionPropuesta, CitaPropuesta, MensajePropuesto

MINUTOS_CADUCIDAD = 15


@dataclass(frozen=True)
class TipoAccion:
    esquema: type
    descripcion: str
    # Ejecuta la acción ya aprobada (sin commit). Recibe (db, argumentos, usuario_id).
    ejecutar: Callable | None = None
    # Devuelve el id del paciente afectado para mostrarlo en la propuesta (o None).
    paciente_de: Callable = lambda db, argumentos: argumentos.get("paciente_id")


def _paciente_de_factura(db, argumentos):
    factura = db.get(Factura, argumentos["factura_id"])
    if factura is None:
        raise ValueError(f"No existe ninguna factura con id {argumentos['factura_id']}")
    return factura.paciente_id


def _paciente_de_informe(db, argumentos):
    informe = db.get(InformeMedico, argumentos["informe_id"])
    if informe is None:
        raise ValueError(f"No existe ningún informe con id {argumentos['informe_id']}")
    return informe.paciente_id


def _paciente_de_cita(db, argumentos):
    cita = db.get(Cita, argumentos["cita_id"])
    if cita is None or cita.estado not in ESTADOS_CITA_ACTIVOS:
        raise ValueError("La cita no existe o ya no está activa (pendiente o confirmada)")
    return cita.paciente_id


ACCIONES = {
    "enviar_mensaje": TipoAccion(
        MensajePropuesto,
        "Prepara un mensaje en el idioma del paciente (recordatorio de cita, aviso de pago o informativo).",
    ),
    "modificar_cita": TipoAccion(
        CitaPropuesta,
        "Propone reprogramar (mover), cancelar o confirmar una cita existente.",
        paciente_de=_paciente_de_cita,
    ),
    "crear_paciente": TipoAccion(
        PacienteDatos, "Propone dar de alta un paciente nuevo.",
        lambda db, a, u: gestion.crear_paciente(db, a), paciente_de=lambda db, a: None,
    ),
    "actualizar_paciente": TipoAccion(
        PacienteCambios, "Propone corregir datos de un paciente. Envía solo los campos que cambian.",
        lambda db, a, u: gestion.actualizar_paciente(db, a["paciente_id"], {k: v for k, v in a.items() if k != "paciente_id"}),
    ),
    "crear_cita": TipoAccion(
        CitaDatos, "Propone agendar una cita nueva (comprueba solapes con la agenda del especialista).",
        lambda db, a, u: gestion.crear_cita(db, a),
    ),
    "registrar_consulta": TipoAccion(
        ConsultaDatos, "Propone registrar una consulta realizada (motivo, especialista, notas).",
        lambda db, a, u: gestion.crear_consulta(db, a, u),
    ),
    "registrar_fianza": TipoAccion(
        FianzaDatos, "Propone registrar una fianza del paciente.",
        lambda db, a, u: gestion.crear_fianza(db, a),
    ),
    "crear_factura": TipoAccion(
        FacturaDatos, "Propone crear una factura con sus conceptos e importes.",
        lambda db, a, u: gestion.crear_factura(db, a),
    ),
    "marcar_factura": TipoAccion(
        FacturaEstadoAgente, "Propone marcar una factura como pagada o pendiente.",
        lambda db, a, u: gestion.cambiar_estado_factura(db, a["factura_id"], a["estado"], a.get("fecha_pago")),
        paciente_de=_paciente_de_factura,
    ),
    "registrar_informe": TipoAccion(
        InformeDatos, "Propone guardar el texto de un informe médico en la ficha del paciente.",
        lambda db, a, u: gestion.crear_informe(db, a, u),
    ),
    "resumir_informe": TipoAccion(
        ResumirInformeAgente, "Propone generar y guardar el resumen de un informe ya registrado.",
        lambda db, a, u: gestion.resumir_informe(db, a["informe_id"], a["idioma"]),
        paciente_de=_paciente_de_informe,
    ),
    "registrar_medicacion": TipoAccion(
        MedicacionDatos, "Propone añadir una medicación a la ficha del paciente.",
        lambda db, a, u: gestion.crear_medicacion(db, a),
    ),
    "crear_videoconsulta": TipoAccion(
        VideoconsultaDatos, "Propone crear la sala de videoconsulta de una cita existente.",
        lambda db, a, u: gestion.crear_videoconsulta(db, a, u),
        paciente_de=_paciente_de_cita,
    ),
}
HERRAMIENTAS_ACCION = set(ACCIONES)


def _ahora():
    return datetime.utcnow().isoformat(timespec="seconds")


def _pendientes(db, usuario_id):
    return db.query(Auditoria).filter(
        Auditoria.usuario_id == usuario_id,
        Auditoria.pasos[0]["aprobacion"]["estado"].as_string() == "pendiente",
    )


def _abiertas(db, usuario_id):
    estado = Auditoria.pasos[0]["aprobacion"]["estado"].as_string()
    return db.query(Auditoria).filter(
        Auditoria.usuario_id == usuario_id,
        (estado == "en_curso") | (
            (estado == "pendiente")
            & (Auditoria.pasos[0]["aprobacion"]["expira_en"].as_string() > _ahora())
        ),
    )


def _propuesta(registro):
    return AccionPropuesta.model_validate(registro.pasos[0]["aprobacion"])


def _guardar(registro, propuesta, error=None):
    propuesta.error = error
    registro.pasos = [{
        "herramienta": propuesta.herramienta,
        "argumentos": propuesta.argumentos,
        "resultado": propuesta.resultado,
        "error": error,
        "aprobacion": propuesta.model_dump(),
    }]
    registro.respuesta = f"Aprobación: {propuesta.estado}"


def _resumen_paciente(db, paciente_id):
    paciente = db_module.obtener_paciente(db, paciente_id)
    if paciente is None:
        raise ValueError("El paciente no existe")
    return {clave: paciente[clave] for clave in ("id", "nombre", "email", "idioma")}


def proponer(db: Session, usuario_id, pregunta, idioma, herramienta, argumentos):
    usuario = db.query(Usuario).filter(Usuario.id == usuario_id).first()
    if usuario is None or usuario.rol not in ROLES_OPERATIVOS:
        raise ValueError("La acción requiere un operador identificado")
    tipo = ACCIONES.get(herramienta)
    if tipo is None:
        raise ValueError("Herramienta no aprobable")

    cambio = tipo.esquema.model_validate(argumentos)
    if herramienta == "enviar_mensaje" and not cambio.texto.strip():
        raise ValueError("El mensaje está vacío")
    if herramienta == "actualizar_paciente":
        argumentos = cambio.model_dump(exclude_unset=True)
        if len(argumentos) < 2:
            raise ValueError("No hay ningún cambio que proponer")
    else:
        argumentos = cambio.model_dump()

    paciente_id = tipo.paciente_de(db, argumentos)
    paciente = _resumen_paciente(db, paciente_id) if paciente_id else None
    cita = None
    if herramienta in ("modificar_cita", "crear_videoconsulta"):
        cita = gestion.cita_a_dict(db.get(Cita, argumentos["cita_id"]))

    for registro in _abiertas(db, usuario_id).order_by(Auditoria.id.desc()).limit(100):
        anterior = _propuesta(registro)
        if anterior.estado == "en_curso" and anterior.herramienta == herramienta and anterior.argumentos == argumentos:
            raise ValueError("Hay una acción igual en curso; comprueba su estado")
        if (
            anterior.expira_en > _ahora()
            and anterior.herramienta == herramienta
            and anterior.argumentos == argumentos
            and anterior.paciente == paciente
            and anterior.cita == cita
        ):
            return anterior.model_dump()

    registro = Auditoria(
        usuario_id=usuario_id, pregunta=pregunta, origen="asistente",
        creado_en=datetime.now().strftime("%Y-%m-%d %H:%M"),
    )
    db.add(registro)
    db.flush()
    propuesta = AccionPropuesta(
        id=registro.id, herramienta=herramienta, argumentos=argumentos,
        paciente=paciente, cita=cita, estado="pendiente", idioma=idioma,
        expira_en=(datetime.utcnow() + timedelta(minutes=MINUTOS_CADUCIDAD)).isoformat(timespec="seconds"),
    )
    _guardar(registro, propuesta)
    db.commit()
    return propuesta.model_dump()


def obtener(db: Session, usuario_id, accion_id):
    registro = db.query(Auditoria).filter(
        Auditoria.id == accion_id, Auditoria.usuario_id == usuario_id,
    ).first()
    if registro is None or not registro.pasos or "aprobacion" not in registro.pasos[0]:
        raise HTTPException(status_code=404, detail="Propuesta no encontrada")
    propuesta = _propuesta(registro)
    if propuesta.estado == "pendiente" and propuesta.expira_en <= _ahora():
        propuesta.estado = "caducada"
    return propuesta


def listar(db: Session, usuario_id):
    return [
        _propuesta(registro)
        for registro in _abiertas(db, usuario_id).order_by(Auditoria.id.desc()).limit(100)
    ]


def _ejecutar_modificar_cita(db, propuesta):
    """Cambio de cita condicionado: solo se aplica si la cita sigue exactamente como cuando se
    propuso (si alguien la tocó entretanto, la propuesta falla en vez de sobrescribir)."""
    cambio = CitaPropuesta.model_validate(propuesta.argumentos)
    esperada = propuesta.cita
    if cambio.accion == "reprogramar":
        gestion._comprobar_agenda(db, esperada["medico"], cambio.nueva_fecha, esperada["duracion_min"], excluir_id=cambio.cita_id)
    nuevo = {
        "cancelar": {"estado": "cancelada", "fecha": esperada["fecha"]},
        "confirmar": {"estado": "confirmada", "fecha": esperada["fecha"]},
        "reprogramar": {"estado": esperada["estado"], "fecha": cambio.nueva_fecha},
    }[cambio.accion]
    actualizadas = db.query(Cita).filter(
        Cita.id == cambio.cita_id, Cita.paciente_id == esperada["paciente_id"],
        Cita.fecha == esperada["fecha"], Cita.estado == esperada["estado"],
        Cita.medico == esperada["medico"], Cita.especialidad == esperada["especialidad"],
    ).update(nuevo, synchronize_session=False)
    if actualizadas != 1:
        raise ValueError("La cita ha cambiado; solicita una nueva propuesta")
    if cambio.accion == "cancelar":
        gestion._cancelar_videos_de_cita(db, cambio.cita_id)
    db.commit()
    return gestion.cita_a_dict(db.get(Cita, cambio.cita_id))


def decidir(db: Session, usuario_id, accion_id, decision):
    propuesta = obtener(db, usuario_id, accion_id)
    if propuesta.estado != "pendiente":
        raise HTTPException(status_code=409, detail="La propuesta ya no está pendiente")
    usuario = db.get(Usuario, usuario_id)
    propuesta.estado = "rechazada" if decision == "rechazar" else "en_curso"
    propuesta.decidido_en = _ahora()
    propuesta.decidido_por = {"id": usuario_id, "nombre": usuario.nombre if usuario else None}
    pasos = [{
        "herramienta": propuesta.herramienta, "argumentos": propuesta.argumentos,
        "resultado": None, "error": None, "aprobacion": propuesta.model_dump(),
    }]
    # Se "reclama" la propuesta con un UPDATE condicionado: si dos clics llegan a la vez, solo
    # uno la encuentra pendiente, y la acción no puede ejecutarse dos veces.
    reclamadas = _pendientes(db, usuario_id).filter(
        Auditoria.id == accion_id,
        Auditoria.pasos[0]["aprobacion"]["expira_en"].as_string() > _ahora(),
    ).update({
        Auditoria.pasos: pasos, Auditoria.respuesta: f"Aprobación: {propuesta.estado}",
    }, synchronize_session=False)
    db.commit()
    if reclamadas != 1:
        raise HTTPException(status_code=409, detail="La propuesta ya no está pendiente")
    if decision == "rechazar":
        return propuesta

    error = None
    try:
        if propuesta.paciente:
            paciente = db_module.obtener_paciente(db, propuesta.paciente["id"])
            if paciente is None or any(paciente[clave] != valor for clave, valor in propuesta.paciente.items()):
                raise ValueError("El paciente ha cambiado; solicita una nueva propuesta")
        if propuesta.herramienta == "enviar_mensaje":
            propuesta.resultado = db_module.registrar_mensaje(db, **propuesta.argumentos)
            propuesta.estado = "completada" if propuesta.resultado["estado_envio"] == "enviado" else "fallida"
            if propuesta.estado == "fallida":
                error = "No se ha enviado el correo"
        elif propuesta.herramienta == "modificar_cita":
            propuesta.resultado = _ejecutar_modificar_cita(db, propuesta)
            propuesta.estado = "completada"
        else:
            propuesta.resultado = ACCIONES[propuesta.herramienta].ejecutar(db, dict(propuesta.argumentos), usuario_id)
            db.commit()
            propuesta.estado = "completada"
    except gestion.ErrorNegocio as excepcion:
        db.rollback()
        propuesta.estado = "fallida"
        error = excepcion.mensaje
    except Exception:
        db.rollback()
        propuesta.estado = "fallida"
        error = "No se ha confirmado la acción; revisa los datos antes de solicitar otra"
    registro = db.get(Auditoria, accion_id)
    _guardar(registro, propuesta, error)
    db.commit()
    return propuesta
