"""Esquemas Pydantic de la gestión diaria: pacientes, citas, consultas, fianzas, facturas,
informes, medicación y videoconsultas.

Los mismos esquemas validan dos entradas distintas: los formularios de la interfaz (vía la API)
y los argumentos que propone el asistente (vía aprobaciones). Así no hay dos reglas distintas
para lo mismo.
"""
import re
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, ValidationInfo, field_validator, model_validator

Idioma = Literal["es", "en", "ar", "fr"]
EstadoCita = Literal["pendiente", "confirmada", "cancelada", "completada"]
ESTADOS_CITA_ACTIVOS = ("pendiente", "confirmada")
EstadoFianza = Literal["pendiente", "pagada", "devuelta"]
EstadoFactura = Literal["pendiente", "pagada"]
EstadoVideoconsulta = Literal["programada", "finalizada", "cancelada"]
TipoInforme = Literal["consulta", "alta", "prueba", "quirurgico", "otro"]
ViaMedicacion = Literal["oral", "intravenosa", "intramuscular", "subcutanea", "topica", "inhalada", "otra"]


def _vacio_a_none(valor):
    if isinstance(valor, str):
        valor = valor.strip()
        return valor or None
    return valor


def _fecha(valor):
    valor = _vacio_a_none(valor)
    if valor is None:
        return None
    if isinstance(valor, datetime):
        return valor.date().isoformat()
    if isinstance(valor, date):
        return valor.isoformat()
    try:
        return datetime.strptime(str(valor), "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        raise ValueError("Fecha no válida (formato AAAA-MM-DD)")


def _fecha_hora(valor):
    """Acepta 'AAAA-MM-DD HH:MM' o el formato de <input type=datetime-local> ('AAAA-MM-DDTHH:MM')."""
    valor = _vacio_a_none(valor)
    if valor is None:
        return None
    texto = str(valor).replace("T", " ")[:16]
    try:
        return datetime.strptime(texto, "%Y-%m-%d %H:%M").strftime("%Y-%m-%d %H:%M")
    except ValueError:
        raise ValueError("Fecha y hora no válidas (formato AAAA-MM-DD HH:MM)")


Fecha = Annotated[str, BeforeValidator(_fecha), Field(description="AAAA-MM-DD")]
FechaHora = Annotated[str, BeforeValidator(_fecha_hora), Field(description="AAAA-MM-DD HH:MM")]
FechaOpcional = Annotated[str | None, BeforeValidator(_fecha), Field(description="AAAA-MM-DD")]
FechaHoraOpcional = Annotated[str | None, BeforeValidator(_fecha_hora), Field(description="AAAA-MM-DD HH:MM")]
Texto = Annotated[str, BeforeValidator(lambda v: v.strip() if isinstance(v, str) else v), Field(min_length=1, max_length=200)]
TextoOpcional = Annotated[Annotated[str, Field(max_length=200)] | None, BeforeValidator(_vacio_a_none)]
TextoLargo = Annotated[Annotated[str, Field(max_length=5000)] | None, BeforeValidator(_vacio_a_none)]


def _texto_opcional(minimo, maximo):
    return Annotated[Annotated[str, Field(min_length=minimo, max_length=maximo)] | None, BeforeValidator(_vacio_a_none)]

PATRON_TELEFONO = re.compile(r"^\+?[0-9 ()\-]{6,25}$")
PATRON_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Entrada(BaseModel):
    # Rechaza campos desconocidos: un formulario (o el modelo) con un campo mal escrito
    # debe dar error, no ignorarse en silencio.
    model_config = ConfigDict(extra="forbid")


# ---------- Pacientes ----------

class PacienteDatos(Entrada):
    nombre: Annotated[str, BeforeValidator(lambda v: v.strip() if isinstance(v, str) else v), Field(min_length=2, max_length=120)]
    idioma: Idioma
    pais: TextoOpcional = None
    pasaporte: TextoOpcional = None
    telefono: TextoOpcional = None
    email: TextoOpcional = None
    aseguradora: TextoOpcional = None
    fecha_nacimiento: FechaOpcional = None
    notas: TextoLargo = None

    @field_validator("telefono")
    @classmethod
    def validar_telefono(cls, valor):
        if valor and not PATRON_TELEFONO.match(valor):
            raise ValueError("Teléfono no válido")
        return valor

    @field_validator("email")
    @classmethod
    def validar_email(cls, valor):
        if valor and not PATRON_EMAIL.match(valor):
            raise ValueError("Email no válido")
        return valor

    @field_validator("fecha_nacimiento")
    @classmethod
    def validar_nacimiento(cls, valor):
        if valor and not ("1900-01-01" <= valor <= date.today().isoformat()):
            raise ValueError("Debe ser una fecha pasada")
        return valor


class PacienteCambios(PacienteDatos):
    """Cambios parciales de un paciente (lo usa el asistente: solo envía lo que cambia)."""
    paciente_id: int = Field(gt=0)
    nombre: _texto_opcional(2, 120) = None
    idioma: Idioma | None = None


# ---------- Citas ----------

class CitaDatos(Entrada):
    paciente_id: int = Field(gt=0)
    fecha: FechaHora
    duracion_min: int = Field(default=30, ge=5, le=480)
    especialidad: Texto
    medico: Texto
    estado: Literal["pendiente", "confirmada"] = "pendiente"
    notas: TextoLargo = None


class CitaEditar(Entrada):
    """Edición parcial: solo se cambian los campos enviados (mover una cita = enviar `fecha`)."""
    fecha: FechaHoraOpcional = None
    duracion_min: int | None = Field(default=None, ge=5, le=480)
    especialidad: TextoOpcional = None
    medico: TextoOpcional = None
    estado: EstadoCita | None = None
    notas: TextoLargo = None


# ---------- Consultas ----------

class ConsultaDatos(Entrada):
    paciente_id: int = Field(gt=0)
    cita_id: int | None = Field(default=None, gt=0)
    fecha: FechaHora
    motivo: Annotated[str, BeforeValidator(lambda v: v.strip() if isinstance(v, str) else v), Field(min_length=3, max_length=300)]
    especialista: Texto
    notas: TextoLargo = None


class ConsultaEditar(Entrada):
    cita_id: int | None = Field(default=None, gt=0)
    fecha: FechaHoraOpcional = None
    motivo: _texto_opcional(3, 300) = None
    especialista: TextoOpcional = None
    notas: TextoLargo = None


# ---------- Fianzas ----------

Importe = Annotated[float, Field(gt=0, le=1_000_000)]


class FianzaDatos(Entrada):
    paciente_id: int = Field(gt=0)
    concepto: Texto = "Fianza"
    importe: Importe
    fecha: Fecha
    estado: EstadoFianza = "pendiente"
    notas: TextoLargo = None

    @field_validator("estado")
    @classmethod
    def validar_estado(cls, valor):
        if valor == "devuelta":
            raise ValueError("Una fianza nueva no puede registrarse como devuelta")
        return valor


class FianzaEditar(Entrada):
    concepto: TextoOpcional = None
    importe: Importe | None = None
    fecha: FechaOpcional = None
    estado: EstadoFianza | None = None
    notas: TextoLargo = None


# ---------- Facturas ----------

class LineaFacturaDatos(Entrada):
    concepto: Texto
    cantidad: int = Field(default=1, ge=1, le=999)
    precio_unitario: float = Field(ge=0, le=1_000_000)


class FacturaDatos(Entrada):
    paciente_id: int = Field(gt=0)
    fecha_emision: Fecha
    lineas: list[LineaFacturaDatos] = Field(min_length=1, max_length=50)
    estado: EstadoFactura = "pendiente"
    notas: TextoLargo = None


class FacturaEditar(Entrada):
    fecha_emision: FechaOpcional = None
    lineas: list[LineaFacturaDatos] | None = Field(default=None, min_length=1, max_length=50)
    notas: TextoLargo = None


class FacturaEstado(Entrada):
    estado: EstadoFactura
    fecha_pago: FechaOpcional = None


class FacturaEstadoAgente(FacturaEstado):
    factura_id: int = Field(gt=0)


# ---------- Informes médicos ----------

class InformeDatos(Entrada):
    paciente_id: int = Field(gt=0)
    titulo: Annotated[str, BeforeValidator(lambda v: v.strip() if isinstance(v, str) else v), Field(min_length=3, max_length=200)]
    tipo: TipoInforme = "consulta"
    fecha: Fecha
    contenido: Annotated[str, BeforeValidator(lambda v: v.strip() if isinstance(v, str) else v), Field(min_length=20, max_length=30000)]


class InformeEditar(Entrada):
    titulo: _texto_opcional(3, 200) = None
    tipo: TipoInforme | None = None
    fecha: FechaOpcional = None
    contenido: _texto_opcional(20, 30000) = None


class ResumirInforme(Entrada):
    idioma: Idioma = "es"


class ResumirInformeAgente(ResumirInforme):
    informe_id: int = Field(gt=0)


# ---------- Medicación ----------

class MedicacionDatos(Entrada):
    paciente_id: int = Field(gt=0)
    nombre: Texto
    dosis: Annotated[str, BeforeValidator(lambda v: v.strip() if isinstance(v, str) else v), Field(min_length=1, max_length=100)]
    frecuencia: Annotated[str, BeforeValidator(lambda v: v.strip() if isinstance(v, str) else v), Field(min_length=1, max_length=100)]
    via: ViaMedicacion | None = None
    fecha_inicio: Fecha
    fecha_fin: FechaOpcional = None
    notas: TextoLargo = None

    @field_validator("fecha_fin")
    @classmethod
    def validar_fin(cls, valor, info: ValidationInfo):
        inicio = info.data.get("fecha_inicio")
        if valor and inicio and valor < inicio:
            raise ValueError("No puede ser anterior a la fecha de inicio")
        return valor


class MedicacionEditar(Entrada):
    nombre: TextoOpcional = None
    dosis: TextoOpcional = None
    frecuencia: TextoOpcional = None
    via: ViaMedicacion | None = None
    fecha_inicio: FechaOpcional = None
    fecha_fin: FechaOpcional = None
    activa: bool | None = None
    notas: TextoLargo = None


# ---------- Videoconsultas ----------

class VideoconsultaDatos(Entrada):
    cita_id: int = Field(gt=0, description="Cita a la que se vincula la videoconsulta")
    medico: TextoOpcional = None


class VideoconsultaEstado(Entrada):
    estado: EstadoVideoconsulta


# ---------- Respuestas ----------

class PacienteOut(BaseModel):
    id: int
    nombre: str | None = None
    idioma: str | None = None
    pais: str | None = None
    pasaporte: str | None = None
    telefono: str | None = None
    email: str | None = None
    aseguradora: str | None = None
    fecha_nacimiento: str | None = None
    notas: str | None = None
    activo: bool = True
    fecha_baja: str | None = None


class CitaOut(BaseModel):
    id: int
    paciente_id: int
    paciente_nombre: str | None = None
    fecha: str
    duracion_min: int = 30
    especialidad: str | None = None
    medico: str | None = None
    estado: str
    notas: str | None = None
    videoconsulta_id: int | None = None


class ConsultaOut(BaseModel):
    id: int
    paciente_id: int
    paciente_nombre: str | None = None
    cita_id: int | None = None
    fecha: str
    motivo: str
    especialista: str
    notas: str | None = None
    creado_en: str | None = None


class FianzaOut(BaseModel):
    id: int
    paciente_id: int
    paciente_nombre: str | None = None
    concepto: str
    importe: float
    fecha: str
    estado: str
    notas: str | None = None


class LineaFacturaOut(BaseModel):
    id: int
    concepto: str
    cantidad: int
    precio_unitario: float
    importe: float


class FacturaOut(BaseModel):
    id: int
    numero: str | None = None
    paciente_id: int
    paciente_nombre: str | None = None
    fecha_emision: str
    estado: str
    fecha_pago: str | None = None
    notas: str | None = None
    total: float
    concepto: str
    lineas: list[LineaFacturaOut] = Field(default_factory=list)
    paciente: PacienteOut | None = None


class InformeOut(BaseModel):
    id: int
    paciente_id: int
    titulo: str
    tipo: str
    fecha: str
    contenido: str
    resumen: str | None = None
    resumen_generado_en: str | None = None
    creado_en: str | None = None


class MedicacionOut(BaseModel):
    id: int
    paciente_id: int
    nombre: str
    dosis: str
    frecuencia: str
    via: str | None = None
    fecha_inicio: str
    fecha_fin: str | None = None
    activa: bool
    notas: str | None = None


class VideoconsultaOut(BaseModel):
    id: int
    paciente_id: int
    paciente_nombre: str | None = None
    cita_id: int
    medico: str
    fecha: str
    sala: str
    enlace: str
    estado: str


class FichaPaciente(BaseModel):
    paciente: PacienteOut
    citas: list[CitaOut]
    consultas: list[ConsultaOut]
    medicacion: list[MedicacionOut]
    informes: list[InformeOut]
    fianzas: list[FianzaOut]
    facturas: list[FacturaOut]
    videoconsultas: list[VideoconsultaOut]
    mensajes: list[dict]
