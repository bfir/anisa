"""Endpoints del buzón (correos externos que llegan a la clínica).

- POST /buzon/entrante lo llama el proveedor de correo, no una persona: se autentica con el
  secreto compartido BUZON_WEBHOOK_SECRET en la cabecera X-Buzon-Secret. Sin esa variable, la
  entrada está desactivada (503).
- El resto requiere sesión; leer basta con estar dentro y cambiar algo requiere un rol operativo.
  Cada cambio queda en la auditoría, como en la gestión diaria."""
import hmac
import os
from typing import Literal

from fastapi import APIRouter, Body, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from api import buzon, gestion
from api.database import get_db
from api.esquemas import Entrada
from api.models_orm import Usuario
from api.rutas_gestion import Lector, Operador, _escribir, _leer

router = APIRouter(prefix="/buzon", tags=["buzón"])

Carpeta = Literal["entrada", "cita", "tratamiento", "facturacion", "otro", "sin_ficha", "respondidos", "archivados"]


class EstadoCorreo(Entrada):
    estado: Literal["nuevo", "leido", "respondido", "archivado"]


class CategoriaCorreo(Entrada):
    categoria: Literal["cita", "tratamiento", "facturacion", "otro"]


class VincularCorreo(Entrada):
    paciente_id: int | None = Field(default=None, gt=0)


class RespuestaCorreo(Entrada):
    texto: str = Field(min_length=1, max_length=5000)


class CorreoOut(BaseModel):
    id: int
    remitente_email: str
    remitente_nombre: str | None = None
    asunto: str | None = None
    recibido_en: str
    idioma: str | None = None
    categoria: str
    estado: str
    paciente_id: int | None = None
    paciente_nombre: str | None = None
    extracto: str
    analizado: bool


class PacienteCorreo(BaseModel):
    id: int
    nombre: str | None = None
    idioma: str | None = None
    pais: str | None = None
    aseguradora: str | None = None


class CorreoDetalle(CorreoOut):
    cuerpo: str
    traduccion: str | None = None
    resumen: str | None = None
    propuesta: str | None = None
    borrador: str | None = None
    analizado_en: str | None = None
    respuesta: str | None = None
    respondido_en: str | None = None
    paciente: PacienteCorreo | None = None


class ResumenBuzon(BaseModel):
    sin_leer: int
    carpetas: dict[str, int]


def _secreto_valido(recibido):
    esperado = os.getenv("BUZON_WEBHOOK_SECRET")
    if not esperado:
        raise HTTPException(status_code=503, detail="El buzón no tiene configurada la entrada de correo")
    if not recibido or not hmac.compare_digest(recibido.encode(), esperado.encode()):
        raise HTTPException(status_code=401, detail="Secreto no válido")


@router.post("/entrante", status_code=200)
def correo_entrante(datos: dict = Body(...), x_buzon_secret: str | None = Header(default=None),
                    db: Session = Depends(get_db)):
    _secreto_valido(x_buzon_secret)
    try:
        correo, nuevo = buzon.recibir_correo(db, datos)
        if nuevo:
            gestion.registrar_accion(db, None, "recibir_correo",
                                     {"remitente": correo["remitente_email"]}, {"id": correo["id"]}, origen="correo")
        db.commit()
    except gestion.ErrorNegocio as error:
        db.rollback()
        raise HTTPException(status_code=error.status, detail={"codigo": error.codigo, "mensaje": error.mensaje})
    return {"id": correo["id"], "nuevo": nuevo}


@router.get("", response_model=list[CorreoOut])
def listar(carpeta: Carpeta = "entrada", db: Session = Depends(get_db), usuario: Usuario = Lector):
    return buzon.listar_correos(db, carpeta)


@router.get("/resumen", response_model=ResumenBuzon)
def resumen(db: Session = Depends(get_db), usuario: Usuario = Lector):
    return buzon.resumen_buzon(db)


@router.get("/{correo_id}", response_model=CorreoDetalle)
def detalle(correo_id: int, db: Session = Depends(get_db), usuario: Usuario = Lector):
    return _leer(lambda: buzon.obtener_correo(db, correo_id))


@router.post("/{correo_id}/estado", response_model=CorreoDetalle)
def estado(correo_id: int, cuerpo: EstadoCorreo, db: Session = Depends(get_db), usuario: Usuario = Operador):
    return _escribir(db, usuario, "estado_correo", {"correo_id": correo_id, "estado": cuerpo.estado},
                     lambda: buzon.cambiar_estado(db, correo_id, cuerpo.estado))


@router.post("/{correo_id}/categoria", response_model=CorreoDetalle)
def categoria(correo_id: int, cuerpo: CategoriaCorreo, db: Session = Depends(get_db), usuario: Usuario = Operador):
    return _escribir(db, usuario, "categoria_correo", {"correo_id": correo_id, "categoria": cuerpo.categoria},
                     lambda: buzon.cambiar_categoria(db, correo_id, cuerpo.categoria))


@router.post("/{correo_id}/vincular", response_model=CorreoDetalle)
def vincular(correo_id: int, cuerpo: VincularCorreo, db: Session = Depends(get_db), usuario: Usuario = Operador):
    return _escribir(db, usuario, "vincular_correo", {"correo_id": correo_id, "paciente_id": cuerpo.paciente_id},
                     lambda: buzon.vincular_paciente(db, correo_id, cuerpo.paciente_id))


@router.post("/{correo_id}/analizar", response_model=CorreoDetalle)
def analizar(correo_id: int, db: Session = Depends(get_db), usuario: Usuario = Operador):
    return _escribir(db, usuario, "analizar_correo", {"correo_id": correo_id},
                     lambda: buzon.analizar(db, correo_id))


@router.post("/{correo_id}/responder", response_model=CorreoDetalle)
def responder(correo_id: int, cuerpo: RespuestaCorreo, db: Session = Depends(get_db), usuario: Usuario = Operador):
    return _escribir(db, usuario, "responder_correo", {"correo_id": correo_id},
                     lambda: buzon.responder(db, correo_id, cuerpo.texto, usuario.id))
