"""Endpoints de la gestión diaria. Cada escritura:
1. valida el cuerpo con Pydantic (api/esquemas.py) → 422 con el campo exacto si algo falla,
2. ejecuta la lógica de api/gestion.py,
3. registra la acción en `auditoria` (origen "interfaz") en la misma transacción.

Leer requiere sesión iniciada; escribir requiere un rol operativo (ver api/auth.py)."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from api import gestion
from api.auth import get_current_user, puede_actuar
from api.database import get_db
from api.esquemas import (
    CitaDatos, CitaEditar, CitaOut, ConsultaDatos, ConsultaEditar, ConsultaOut, EstadoCita,
    EstadoFactura, EstadoFianza, FacturaDatos, FacturaEditar, FacturaEstado, FacturaOut,
    FianzaDatos, FianzaEditar, FianzaOut, FichaPaciente, InformeDatos, InformeEditar, InformeOut,
    MedicacionDatos, MedicacionEditar, MedicacionOut, PacienteDatos, PacienteOut, ResumirInforme,
    VideoconsultaDatos, VideoconsultaEstado, VideoconsultaOut,
)
from api.gestion import ErrorNegocio
from api.models_orm import Usuario

router = APIRouter()

# Campos que sí pueden vaciarse a propósito en una edición parcial. El resto, si llega vacío,
# se ignora (p. ej. no se puede dejar una cita sin médico).
ANULABLES = {
    "notas", "fecha_fin", "via", "cita_id", "pais", "pasaporte", "telefono", "email",
    "aseguradora", "fecha_nacimiento",
}


def _error_http(error: ErrorNegocio):
    return HTTPException(status_code=error.status, detail={"codigo": error.codigo, "mensaje": error.mensaje})


def _cambios(modelo):
    return {
        campo: valor for campo, valor in modelo.model_dump(exclude_unset=True).items()
        if valor is not None or campo in ANULABLES
    }


def _leer(funcion):
    try:
        return funcion()
    except ErrorNegocio as error:
        raise _error_http(error)


def _escribir(db: Session, usuario: Usuario, herramienta, argumentos, funcion):
    try:
        resultado = funcion()
        gestion.registrar_accion(db, usuario.id, herramienta, argumentos, resultado)
        db.commit()
        return resultado
    except ErrorNegocio as error:
        db.rollback()
        raise _error_http(error)
    except Exception:
        db.rollback()
        raise


Lector = Depends(get_current_user)
Operador = Depends(puede_actuar)


# ---------- Pacientes ----------

@router.get("/pacientes", response_model=list[PacienteOut])
def listar_pacientes(q: str | None = None, incluir_bajas: bool = False, db: Session = Depends(get_db), usuario: Usuario = Lector):
    return gestion.listar_pacientes(db, q, incluir_bajas)


@router.post("/pacientes", response_model=PacienteOut, status_code=status.HTTP_201_CREATED)
def crear_paciente(datos: PacienteDatos, db: Session = Depends(get_db), usuario: Usuario = Operador):
    argumentos = datos.model_dump()
    return _escribir(db, usuario, "crear_paciente", argumentos, lambda: gestion.crear_paciente(db, argumentos))


@router.put("/pacientes/{paciente_id}", response_model=PacienteOut)
def editar_paciente(paciente_id: int, datos: PacienteDatos, db: Session = Depends(get_db), usuario: Usuario = Operador):
    argumentos = datos.model_dump()
    return _escribir(db, usuario, "actualizar_paciente", {"paciente_id": paciente_id, **argumentos},
                     lambda: gestion.actualizar_paciente(db, paciente_id, argumentos))


@router.post("/pacientes/{paciente_id}/baja", response_model=PacienteOut)
def dar_de_baja(paciente_id: int, db: Session = Depends(get_db), usuario: Usuario = Operador):
    return _escribir(db, usuario, "baja_paciente", {"paciente_id": paciente_id},
                     lambda: gestion.dar_de_baja_paciente(db, paciente_id))


@router.post("/pacientes/{paciente_id}/reactivar", response_model=PacienteOut)
def reactivar(paciente_id: int, db: Session = Depends(get_db), usuario: Usuario = Operador):
    return _escribir(db, usuario, "reactivar_paciente", {"paciente_id": paciente_id},
                     lambda: gestion.reactivar_paciente(db, paciente_id))


@router.get("/pacientes/{paciente_id}/ficha", response_model=FichaPaciente)
def ficha(paciente_id: int, db: Session = Depends(get_db), usuario: Usuario = Lector):
    return _leer(lambda: gestion.ficha_paciente(db, paciente_id))


# ---------- Citas ----------

@router.get("/citas", response_model=list[CitaOut])
def listar_citas(
    desde: str | None = Query(None, description="AAAA-MM-DD"), hasta: str | None = Query(None, description="AAAA-MM-DD (incluido)"),
    medico: str | None = None, estado: EstadoCita | None = None, paciente_id: int | None = None,
    db: Session = Depends(get_db), usuario: Usuario = Lector,
):
    return gestion.listar_citas(db, desde, hasta, medico, estado, paciente_id)


@router.get("/citas/medicos", response_model=list[str])
def medicos(db: Session = Depends(get_db), usuario: Usuario = Lector):
    return gestion.listar_medicos(db)


@router.post("/citas", response_model=CitaOut, status_code=status.HTTP_201_CREATED)
def crear_cita(datos: CitaDatos, db: Session = Depends(get_db), usuario: Usuario = Operador):
    argumentos = datos.model_dump()
    return _escribir(db, usuario, "crear_cita", argumentos, lambda: gestion.crear_cita(db, argumentos))


@router.patch("/citas/{cita_id}", response_model=CitaOut)
def editar_cita(cita_id: int, cambios: CitaEditar, db: Session = Depends(get_db), usuario: Usuario = Operador):
    argumentos = _cambios(cambios)
    return _escribir(db, usuario, "editar_cita", {"cita_id": cita_id, **argumentos},
                     lambda: gestion.editar_cita(db, cita_id, argumentos))


@router.post("/citas/{cita_id}/cancelar", response_model=CitaOut)
def cancelar_cita(cita_id: int, db: Session = Depends(get_db), usuario: Usuario = Operador):
    return _escribir(db, usuario, "cancelar_cita", {"cita_id": cita_id}, lambda: gestion.cancelar_cita(db, cita_id))


# ---------- Consultas ----------

@router.get("/consultas", response_model=list[ConsultaOut])
def listar_consultas(paciente_id: int | None = None, db: Session = Depends(get_db), usuario: Usuario = Lector):
    return gestion.listar_consultas(db, paciente_id)


@router.post("/consultas", response_model=ConsultaOut, status_code=status.HTTP_201_CREATED)
def crear_consulta(datos: ConsultaDatos, db: Session = Depends(get_db), usuario: Usuario = Operador):
    argumentos = datos.model_dump()
    return _escribir(db, usuario, "registrar_consulta", argumentos, lambda: gestion.crear_consulta(db, argumentos, usuario.id))


@router.patch("/consultas/{consulta_id}", response_model=ConsultaOut)
def editar_consulta(consulta_id: int, cambios: ConsultaEditar, db: Session = Depends(get_db), usuario: Usuario = Operador):
    argumentos = _cambios(cambios)
    return _escribir(db, usuario, "editar_consulta", {"consulta_id": consulta_id, **argumentos},
                     lambda: gestion.editar_consulta(db, consulta_id, argumentos))


# ---------- Fianzas ----------

@router.get("/fianzas", response_model=list[FianzaOut])
def listar_fianzas(paciente_id: int | None = None, estado: EstadoFianza | None = None, db: Session = Depends(get_db), usuario: Usuario = Lector):
    return gestion.listar_fianzas(db, paciente_id, estado)


@router.post("/fianzas", response_model=FianzaOut, status_code=status.HTTP_201_CREATED)
def crear_fianza(datos: FianzaDatos, db: Session = Depends(get_db), usuario: Usuario = Operador):
    argumentos = datos.model_dump()
    return _escribir(db, usuario, "registrar_fianza", argumentos, lambda: gestion.crear_fianza(db, argumentos))


@router.patch("/fianzas/{fianza_id}", response_model=FianzaOut)
def editar_fianza(fianza_id: int, cambios: FianzaEditar, db: Session = Depends(get_db), usuario: Usuario = Operador):
    argumentos = _cambios(cambios)
    return _escribir(db, usuario, "editar_fianza", {"fianza_id": fianza_id, **argumentos},
                     lambda: gestion.editar_fianza(db, fianza_id, argumentos))


# ---------- Facturas ----------

@router.get("/facturas", response_model=list[FacturaOut])
def listar_facturas(paciente_id: int | None = None, estado: EstadoFactura | None = None, db: Session = Depends(get_db), usuario: Usuario = Lector):
    return gestion.listar_facturas(db, paciente_id, estado)


@router.get("/facturas/{factura_id}", response_model=FacturaOut)
def obtener_factura(factura_id: int, db: Session = Depends(get_db), usuario: Usuario = Lector):
    return _leer(lambda: gestion.obtener_factura(db, factura_id))


@router.post("/facturas", response_model=FacturaOut, status_code=status.HTTP_201_CREATED)
def crear_factura(datos: FacturaDatos, db: Session = Depends(get_db), usuario: Usuario = Operador):
    argumentos = datos.model_dump()
    return _escribir(db, usuario, "crear_factura", argumentos, lambda: gestion.crear_factura(db, argumentos))


@router.patch("/facturas/{factura_id}", response_model=FacturaOut)
def editar_factura(factura_id: int, cambios: FacturaEditar, db: Session = Depends(get_db), usuario: Usuario = Operador):
    argumentos = _cambios(cambios)
    return _escribir(db, usuario, "editar_factura", {"factura_id": factura_id, **argumentos},
                     lambda: gestion.editar_factura(db, factura_id, dict(argumentos)))


@router.post("/facturas/{factura_id}/estado", response_model=FacturaOut)
def estado_factura(factura_id: int, cambio: FacturaEstado, db: Session = Depends(get_db), usuario: Usuario = Operador):
    return _escribir(db, usuario, "marcar_factura", {"factura_id": factura_id, **cambio.model_dump()},
                     lambda: gestion.cambiar_estado_factura(db, factura_id, cambio.estado, cambio.fecha_pago))


# ---------- Informes médicos ----------

@router.get("/pacientes/{paciente_id}/informes", response_model=list[InformeOut])
def listar_informes(paciente_id: int, db: Session = Depends(get_db), usuario: Usuario = Lector):
    return gestion.listar_informes(db, paciente_id)


@router.post("/informes", response_model=InformeOut, status_code=status.HTTP_201_CREATED)
def crear_informe(datos: InformeDatos, db: Session = Depends(get_db), usuario: Usuario = Operador):
    argumentos = datos.model_dump()
    return _escribir(db, usuario, "registrar_informe", argumentos, lambda: gestion.crear_informe(db, argumentos, usuario.id))


@router.patch("/informes/{informe_id}", response_model=InformeOut)
def editar_informe(informe_id: int, cambios: InformeEditar, db: Session = Depends(get_db), usuario: Usuario = Operador):
    argumentos = _cambios(cambios)
    return _escribir(db, usuario, "editar_informe", {"informe_id": informe_id, **argumentos},
                     lambda: gestion.editar_informe(db, informe_id, argumentos))


@router.post("/informes/{informe_id}/resumir", response_model=InformeOut)
def resumir_informe(informe_id: int, cuerpo: ResumirInforme, db: Session = Depends(get_db), usuario: Usuario = Operador):
    return _escribir(db, usuario, "resumir_informe", {"informe_id": informe_id, "idioma": cuerpo.idioma},
                     lambda: gestion.resumir_informe(db, informe_id, cuerpo.idioma))


# ---------- Medicación ----------

@router.get("/pacientes/{paciente_id}/medicacion", response_model=list[MedicacionOut])
def listar_medicacion(paciente_id: int, db: Session = Depends(get_db), usuario: Usuario = Lector):
    return gestion.listar_medicacion(db, paciente_id)


@router.post("/medicaciones", response_model=MedicacionOut, status_code=status.HTTP_201_CREATED)
def crear_medicacion(datos: MedicacionDatos, db: Session = Depends(get_db), usuario: Usuario = Operador):
    argumentos = datos.model_dump()
    return _escribir(db, usuario, "registrar_medicacion", argumentos, lambda: gestion.crear_medicacion(db, argumentos))


@router.patch("/medicaciones/{medicacion_id}", response_model=MedicacionOut)
def editar_medicacion(medicacion_id: int, cambios: MedicacionEditar, db: Session = Depends(get_db), usuario: Usuario = Operador):
    argumentos = _cambios(cambios)
    return _escribir(db, usuario, "editar_medicacion", {"medicacion_id": medicacion_id, **argumentos},
                     lambda: gestion.editar_medicacion(db, medicacion_id, argumentos))


# ---------- Videoconsultas ----------

@router.get("/videoconsultas", response_model=list[VideoconsultaOut])
def listar_videoconsultas(desde: str | None = None, paciente_id: int | None = None, db: Session = Depends(get_db), usuario: Usuario = Lector):
    return gestion.listar_videoconsultas(db, desde, paciente_id)


@router.get("/videoconsultas/{videoconsulta_id}", response_model=VideoconsultaOut)
def obtener_videoconsulta(videoconsulta_id: int, db: Session = Depends(get_db), usuario: Usuario = Lector):
    return _leer(lambda: gestion.obtener_videoconsulta(db, videoconsulta_id))


@router.post("/videoconsultas", response_model=VideoconsultaOut, status_code=status.HTTP_201_CREATED)
def crear_videoconsulta(datos: VideoconsultaDatos, db: Session = Depends(get_db), usuario: Usuario = Operador):
    argumentos = datos.model_dump()
    return _escribir(db, usuario, "crear_videoconsulta", argumentos,
                     lambda: gestion.crear_videoconsulta(db, argumentos, usuario.id))


@router.post("/videoconsultas/{videoconsulta_id}/estado", response_model=VideoconsultaOut)
def estado_videoconsulta(videoconsulta_id: int, cambio: VideoconsultaEstado, db: Session = Depends(get_db), usuario: Usuario = Operador):
    return _escribir(db, usuario, "estado_videoconsulta", {"videoconsulta_id": videoconsulta_id, "estado": cambio.estado},
                     lambda: gestion.cambiar_estado_videoconsulta(db, videoconsulta_id, cambio.estado))
