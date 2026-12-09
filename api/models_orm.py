from pgvector.sqlalchemy import Vector
from sqlalchemy import Boolean, Column, Float, ForeignKey, Integer, JSON, String, Text, true
from sqlalchemy.orm import relationship

from api.database import Base

DIMENSION_EMBEDDING = 1024  # Cohere embed-multilingual-v3.0

# Fechas: se guardan como texto ("YYYY-MM-DD" o "YYYY-MM-DD HH:MM"), igual que desde el
# principio del proyecto. Ese formato ordena bien como texto y la validación está en Pydantic.


class Paciente(Base):
    __tablename__ = "pacientes"

    id = Column(Integer, primary_key=True)
    nombre = Column(String)
    idioma = Column(String)
    pasaporte = Column(String)
    pais = Column(String)
    telefono = Column(String)
    email = Column(String)
    aseguradora = Column(String)
    fecha_nacimiento = Column(String)
    notas = Column(Text, nullable=True)
    # Dar de baja no borra: el historial (citas, facturas, auditoría) tiene que seguir existiendo.
    activo = Column(Boolean, nullable=False, default=True, server_default=true())
    fecha_baja = Column(String, nullable=True)


class Cita(Base):
    __tablename__ = "citas"

    id = Column(Integer, primary_key=True)
    paciente_id = Column(Integer, ForeignKey("pacientes.id"))
    fecha = Column(String)
    especialidad = Column(String)
    medico = Column(String)
    estado = Column(String)  # pendiente | confirmada | cancelada | completada
    duracion_min = Column(Integer, nullable=False, default=30, server_default="30")
    notas = Column(Text, nullable=True)
    paciente = relationship("Paciente")


class Pago(Base):
    """Tabla heredada. Desde la migración de facturación, sus filas se copiaron a `facturas`
    y la aplicación ya no la lee ni la escribe; se conserva para no perder datos."""
    __tablename__ = "pagos"

    id = Column(Integer, primary_key=True)
    paciente_id = Column(Integer, ForeignKey("pacientes.id"))
    concepto = Column(String)
    importe = Column(Float)
    estado = Column(String)
    fecha_emision = Column(String)
    paciente = relationship("Paciente")


class Mensaje(Base):
    __tablename__ = "mensajes"
    id = Column(Integer, primary_key=True)
    paciente_id = Column(Integer, ForeignKey("pacientes.id"))
    tipo = Column(String)
    idioma = Column(String)
    texto = Column(String)
    enviado_en = Column(String)
    estado_envio = Column(String, nullable=True)


class Usuario(Base):
    __tablename__ = "usuarios"
    id = Column(Integer, primary_key=True)
    nombre = Column(String)
    email = Column(String)
    password_hash = Column(String)
    rol = Column(String)  # admin | coordinador | administrativo


class Auditoria(Base):
    """Registro permanente de lo que pasa en Anisa: preguntas al asistente (con sus herramientas
    y propuestas de acción) y cada acción de escritura hecha desde la interfaz."""
    __tablename__ = "auditoria"
    id = Column(Integer, primary_key=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"))
    pregunta = Column(String)
    respuesta = Column(String)
    pasos = Column(JSON)
    creado_en = Column(String)
    origen = Column(String, nullable=True)  # "asistente" | "interfaz" (NULL en registros antiguos)
    usuario = relationship("Usuario")


class Consulta(Base):
    """Una consulta ya realizada (o registrada) con un especialista."""
    __tablename__ = "consultas"
    id = Column(Integer, primary_key=True)
    paciente_id = Column(Integer, ForeignKey("pacientes.id"), nullable=False, index=True)
    cita_id = Column(Integer, ForeignKey("citas.id"), nullable=True)
    fecha = Column(String, nullable=False)
    motivo = Column(String, nullable=False)
    especialista = Column(String, nullable=False)
    notas = Column(Text, nullable=True)
    creado_por = Column(Integer, ForeignKey("usuarios.id"), nullable=True)
    creado_en = Column(String)
    paciente = relationship("Paciente")


class Fianza(Base):
    __tablename__ = "fianzas"
    id = Column(Integer, primary_key=True)
    paciente_id = Column(Integer, ForeignKey("pacientes.id"), nullable=False, index=True)
    concepto = Column(String, nullable=False)
    importe = Column(Float, nullable=False)
    fecha = Column(String, nullable=False)
    estado = Column(String, nullable=False)  # pendiente | pagada | devuelta
    notas = Column(Text, nullable=True)
    creado_en = Column(String)
    paciente = relationship("Paciente")


class Factura(Base):
    __tablename__ = "facturas"
    id = Column(Integer, primary_key=True)
    numero = Column(String, unique=True)
    paciente_id = Column(Integer, ForeignKey("pacientes.id"), nullable=False, index=True)
    fecha_emision = Column(String, nullable=False)
    estado = Column(String, nullable=False)  # pendiente | pagada
    fecha_pago = Column(String, nullable=True)
    notas = Column(Text, nullable=True)
    creado_en = Column(String)
    paciente = relationship("Paciente")
    lineas = relationship(
        "LineaFactura", cascade="all, delete-orphan", order_by="LineaFactura.id",
    )


class LineaFactura(Base):
    __tablename__ = "factura_lineas"
    id = Column(Integer, primary_key=True)
    factura_id = Column(Integer, ForeignKey("facturas.id", ondelete="CASCADE"), nullable=False, index=True)
    concepto = Column(String, nullable=False)
    cantidad = Column(Integer, nullable=False, default=1)
    precio_unitario = Column(Float, nullable=False)


class InformeMedico(Base):
    """Informe clínico del paciente (texto) y, opcionalmente, su resumen generado con el LLM."""
    __tablename__ = "informes"
    id = Column(Integer, primary_key=True)
    paciente_id = Column(Integer, ForeignKey("pacientes.id"), nullable=False, index=True)
    titulo = Column(String, nullable=False)
    tipo = Column(String, nullable=False)
    fecha = Column(String, nullable=False)
    contenido = Column(Text, nullable=False)
    resumen = Column(Text, nullable=True)
    resumen_generado_en = Column(String, nullable=True)
    creado_por = Column(Integer, ForeignKey("usuarios.id"), nullable=True)
    creado_en = Column(String)
    paciente = relationship("Paciente")


class Medicacion(Base):
    __tablename__ = "medicaciones"
    id = Column(Integer, primary_key=True)
    paciente_id = Column(Integer, ForeignKey("pacientes.id"), nullable=False, index=True)
    nombre = Column(String, nullable=False)
    dosis = Column(String, nullable=False)
    frecuencia = Column(String, nullable=False)
    via = Column(String, nullable=True)
    fecha_inicio = Column(String, nullable=False)
    fecha_fin = Column(String, nullable=True)
    activa = Column(Boolean, nullable=False, default=True, server_default=true())
    notas = Column(Text, nullable=True)
    creado_en = Column(String)
    paciente = relationship("Paciente")


class Videoconsulta(Base):
    """Sala de vídeo (Jitsi Meet) asociada a una cita. El nombre de la sala es aleatorio y no
    contiene ningún dato del paciente."""
    __tablename__ = "videoconsultas"
    id = Column(Integer, primary_key=True)
    paciente_id = Column(Integer, ForeignKey("pacientes.id"), nullable=False, index=True)
    cita_id = Column(Integer, ForeignKey("citas.id"), nullable=False, index=True)
    medico = Column(String, nullable=False)
    fecha = Column(String, nullable=False)
    sala = Column(String, nullable=False, unique=True)
    estado = Column(String, nullable=False)  # programada | finalizada | cancelada
    creado_por = Column(Integer, ForeignKey("usuarios.id"), nullable=True)
    creado_en = Column(String)
    paciente = relationship("Paciente")
    cita = relationship("Cita")


class DocumentoChunk(Base):
    """Un fragmento (sección) de un documento de referencia (p. ej. la política de una
    aseguradora) junto a su embedding, para búsqueda semántica (RAG). Los documentos de origen
    viven en data/documentos/ y se cargan con scripts/ingestar_documentos.py."""
    __tablename__ = "documento_chunks"
    id = Column(Integer, primary_key=True)
    documento = Column(String)   # nombre del archivo de origen, p. ej. "bupa_global.md"
    titulo = Column(String)      # título legible, p. ej. "Bupa Global"
    seccion = Column(String)     # encabezado "##" de esa sección, p. ej. "Documentación requerida"
    texto = Column(String)
    embedding = Column(Vector(DIMENSION_EMBEDDING))


class CorreoEntrante(Base):
    """Correo que llega al buzón de la clínica desde fuera (pacientes o desconocidos): solicitudes
    de cita, dudas sobre tratamientos, facturación… Entra por el webhook del proveedor de correo
    (ver api/buzon.py). Si el remitente coincide con el email de una ficha, queda vinculado."""
    __tablename__ = "correos_entrantes"
    id = Column(Integer, primary_key=True)
    mensaje_id = Column(String, nullable=True, unique=True)  # Message-ID: evita duplicados si el proveedor reintenta
    remitente_email = Column(String, nullable=False, index=True)
    remitente_nombre = Column(String, nullable=True)
    asunto = Column(String, nullable=True)
    cuerpo = Column(Text, nullable=False)
    recibido_en = Column(String, nullable=False, index=True)
    idioma = Column(String, nullable=True)
    categoria = Column(String, nullable=False, default="otro")  # cita | tratamiento | facturacion | otro
    estado = Column(String, nullable=False, default="nuevo")   # nuevo | leido | respondido | archivado
    paciente_id = Column(Integer, ForeignKey("pacientes.id"), nullable=True, index=True)
    # Lo rellena el asistente al analizar el correo (ayuda de lectura; no ejecuta nada).
    traduccion = Column(Text, nullable=True)
    resumen = Column(Text, nullable=True)
    propuesta = Column(Text, nullable=True)
    borrador = Column(Text, nullable=True)
    analizado_en = Column(String, nullable=True)
    respuesta = Column(Text, nullable=True)
    respondido_en = Column(String, nullable=True)
    respondido_por = Column(Integer, ForeignKey("usuarios.id"), nullable=True)
    paciente = relationship("Paciente")
