from datetime import datetime, timedelta

from api.models_orm import Auditoria, Mensaje, Paciente, Usuario

from api.correo import enviar_correo


class PacienteNoEncontrado(Exception):
    pass


def _paciente_a_dict(p):
    return {
        "id": p.id, "nombre": p.nombre, "pais": p.pais, "idioma": p.idioma,
        "pasaporte": p.pasaporte, "telefono": p.telefono, "email": p.email,
        "aseguradora": p.aseguradora, "fecha_nacimiento": p.fecha_nacimiento,
        "notas": p.notas, "activo": p.activo is not False, "fecha_baja": p.fecha_baja,
    }


def _mensaje_a_dict(m):
    return {
        "id": m.id, "paciente_id": m.paciente_id, "tipo": m.tipo,
        "idioma": m.idioma, "texto": m.texto, "enviado_en": m.enviado_en,
        "estado_envio": m.estado_envio,
    }


def buscar_pacientes(db, nombre):
    from api.gestion import listar_pacientes  # misma búsqueda (sin tildes) que la página de pacientes
    return listar_pacientes(db, nombre, limite=50)


def obtener_paciente(db, paciente_id):
    paciente = db.query(Paciente).filter(Paciente.id == paciente_id).first()
    return _paciente_a_dict(paciente) if paciente else None


def registrar_mensaje(db, paciente_id, tipo, idioma, texto):
    paciente = db.query(Paciente).filter(Paciente.id == paciente_id).first()
    if paciente is None:
        raise PacienteNoEncontrado(f"No existe ningún paciente con id {paciente_id}")

    estado_envio = enviar_correo(paciente.email, tipo, texto)

    mensaje = Mensaje(
        paciente_id=paciente_id,
        tipo=tipo,
        idioma=idioma,
        texto=texto,
        enviado_en=datetime.now().strftime("%Y-%m-%d %H:%M"),
        estado_envio=estado_envio,
    )
    db.add(mensaje)
    db.commit()
    return _mensaje_a_dict(mensaje)



def mensajes_de_paciente(db, paciente_id):
    mensajes = (
        db.query(Mensaje)
        .filter(Mensaje.paciente_id == paciente_id)
        .order_by(Mensaje.enviado_en.desc())
        .all()
    )
    return [_mensaje_a_dict(m) for m in mensajes]


def _auditoria_a_dict(a):
    return {
        "id": a.id,
        "usuario_id": a.usuario_id,
        "usuario_nombre": a.usuario.nombre if a.usuario else None,
        "pregunta": a.pregunta,
        "respuesta": a.respuesta,
        "pasos": a.pasos,
        "creado_en": a.creado_en,
        "origen": a.origen,
    }


def registrar_auditoria(db, usuario_id, pregunta, respuesta, pasos):
    registro = Auditoria(
        origen="asistente",
        usuario_id=usuario_id,
        pregunta=pregunta,
        respuesta=respuesta,
        pasos=pasos,
        creado_en=datetime.now().strftime("%Y-%m-%d %H:%M"),
    )
    db.add(registro)
    db.commit()
    return _auditoria_a_dict(registro)


def listar_auditoria(db, limite=100):
    registros = db.query(Auditoria).order_by(Auditoria.id.desc()).limit(limite).all()
    return [_auditoria_a_dict(a) for a in registros]


def buscar_auditoria(db, filtro, limite=20):
    """Busca en el historial de auditoría por texto que aparezca en la pregunta o la respuesta."""
    patron = f"%{filtro}%"
    registros = (
        db.query(Auditoria)
        .filter((Auditoria.pregunta.ilike(patron)) | (Auditoria.respuesta.ilike(patron)))
        .order_by(Auditoria.id.desc())
        .limit(limite)
        .all()
    )
    return [_auditoria_a_dict(a) for a in registros]


def obtener_usuario_por_email(db, email):
    return db.query(Usuario).filter(Usuario.email == email).first()
