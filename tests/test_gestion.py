"""Tests de la gestión diaria (API de formularios) y de las acciones del asistente con aprobación.
Usan SQLite en memoria y datos sintéticos; el LLM se sustituye por funciones de prueba."""
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from api import agente, aprobaciones, resumenes
from api.auth import get_current_user
from api.database import Base, get_db
from api.main import app
from api.models_orm import Auditoria, Cita, Factura, Paciente, Usuario, Videoconsulta


def _fecha(dias, hora="10:00"):
    return f"{(datetime.now() + timedelta(days=dias)).strftime('%Y-%m-%d')} {hora}"


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all([
            Usuario(id=1, nombre="Admin Demo", email="admin@example.test", rol="admin", password_hash="x"),
            Usuario(id=2, nombre="Administrativa Demo", email="adm@example.test", rol="administrativo", password_hash="x"),
            Usuario(id=3, nombre="Lectura", email="read@example.test", rol="lector", password_hash="x"),
            Paciente(id=1, nombre="Paciente Sintético", email="p1@example.test", idioma="en", activo=True),
            Paciente(id=2, nombre="Otra Paciente", email="p2@example.test", idioma="fr", activo=True),
        ])
        session.commit()
        yield session
    engine.dispose()


@pytest.fixture
def cliente(db):
    usuario = {"id": 2}
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: db.get(Usuario, usuario["id"])
    with TestClient(app) as client:
        client.como = lambda usuario_id: usuario.update(id=usuario_id)
        yield client
    app.dependency_overrides.clear()


def _cita(cliente, **cambios):
    datos = {"paciente_id": 1, "fecha": _fecha(2), "especialidad": "Cardiología", "medico": "Dra. Demo", **cambios}
    return cliente.post("/citas", json=datos)


# ---------- Pacientes ----------

def test_crear_editar_y_buscar_paciente_queda_auditado(cliente, db):
    respuesta = cliente.post("/pacientes", json={
        "nombre": "  Nuevo Paciente ", "idioma": "ar", "email": "nuevo@example.test", "telefono": "+971 50 000 0000",
        "fecha_nacimiento": "1980-05-01", "pais": "",
    })
    assert respuesta.status_code == 201
    paciente = respuesta.json()
    assert paciente["nombre"] == "Nuevo Paciente" and paciente["pais"] is None and paciente["activo"] is True

    editado = cliente.put(f"/pacientes/{paciente['id']}", json={"nombre": "Nuevo Paciente", "idioma": "en"})
    assert editado.status_code == 200 and editado.json()["idioma"] == "en"
    assert [p["id"] for p in cliente.get("/pacientes", params={"q": "nuevo"}).json()] == [paciente["id"]]

    registros = db.query(Auditoria).filter(Auditoria.origen == "interfaz").all()
    assert [r.pasos[0]["herramienta"] for r in registros] == ["crear_paciente", "actualizar_paciente"]
    assert registros[0].usuario_id == 2


@pytest.mark.parametrize(("campo", "valor"), [("email", "no-es-un-email"), ("idioma", "de"), ("fecha_nacimiento", "2999-01-01"), ("nombre", "A")])
def test_paciente_invalido_devuelve_422(cliente, campo, valor):
    datos = {"nombre": "Paciente Válido", "idioma": "es", campo: valor}
    respuesta = cliente.post("/pacientes", json=datos)
    assert respuesta.status_code == 422
    assert campo in str(respuesta.json()["detail"])


def test_campos_desconocidos_se_rechazan(cliente):
    assert cliente.post("/pacientes", json={"nombre": "Paciente", "idioma": "es", "nacionalidad": "x"}).status_code == 422


def test_permisos_lector_no_escribe_administrativo_si(cliente):
    cliente.como(3)
    assert cliente.get("/pacientes").status_code == 200
    assert cliente.post("/pacientes", json={"nombre": "Paciente", "idioma": "es"}).status_code == 403
    cliente.como(2)
    assert cliente.post("/pacientes", json={"nombre": "Paciente", "idioma": "es"}).status_code == 201


def test_baja_cancela_citas_y_bloquea_nuevas(cliente, db):
    cita = _cita(cliente).json()
    baja = cliente.post("/pacientes/1/baja")
    assert baja.status_code == 200 and baja.json()["activo"] is False
    assert db.get(Cita, cita["id"]).estado == "cancelada"
    assert all(p["id"] != 1 for p in cliente.get("/pacientes").json())
    assert any(p["id"] == 1 for p in cliente.get("/pacientes", params={"incluir_bajas": True}).json())
    error = _cita(cliente, fecha=_fecha(3))
    assert error.status_code == 409 and error.json()["detail"]["codigo"] == "paciente_de_baja"
    assert cliente.post("/pacientes/1/reactivar").json()["activo"] is True


# ---------- Citas ----------

def test_citas_crear_mover_filtrar_y_cancelar(cliente):
    cita = _cita(cliente, duracion_min=45, estado="confirmada")
    assert cita.status_code == 201
    cita = cita.json()
    movida = cliente.patch(f"/citas/{cita['id']}", json={"fecha": _fecha(4, "12:30").replace(" ", "T")})
    assert movida.status_code == 200 and movida.json()["fecha"] == _fecha(4, "12:30")

    dia = _fecha(4)[:10]
    assert len(cliente.get("/citas", params={"desde": dia, "hasta": dia}).json()) == 1
    assert cliente.get("/citas", params={"desde": dia, "hasta": dia, "medico": "Otro"}).json() == []
    assert cliente.get("/citas", params={"estado": "pendiente"}).json() == []
    assert cliente.get("/citas/medicos").json() == ["Dra. Demo"]

    assert cliente.post(f"/citas/{cita['id']}/cancelar").json()["estado"] == "cancelada"
    otra_vez = cliente.post(f"/citas/{cita['id']}/cancelar")
    assert otra_vez.status_code == 409 and otra_vez.json()["detail"]["codigo"] == "cita_no_editable"


def test_cita_solapada_o_pasada_se_rechaza(cliente):
    assert _cita(cliente, fecha=_fecha(2, "10:00"), duracion_min=60).status_code == 201
    solape = _cita(cliente, paciente_id=2, fecha=_fecha(2, "10:30"))
    assert solape.status_code == 409 and solape.json()["detail"]["codigo"] == "conflicto_agenda"
    assert _cita(cliente, paciente_id=2, fecha=_fecha(2, "11:00")).status_code == 201
    assert _cita(cliente, paciente_id=2, fecha=_fecha(2, "10:30"), medico="Dr. Otro").status_code == 201
    pasada = _cita(cliente, fecha=_fecha(-1))
    assert pasada.status_code == 422 and pasada.json()["detail"]["codigo"] == "fecha_pasada"


# ---------- Consultas, fianzas, facturas ----------

def test_consultas_historial_y_cita_de_otro_paciente(cliente):
    cita_otro = _cita(cliente, paciente_id=2).json()
    error = cliente.post("/consultas", json={"paciente_id": 1, "cita_id": cita_otro["id"], "fecha": _fecha(-2), "motivo": "Revisión", "especialista": "Dra. Demo"})
    assert error.status_code == 422 and error.json()["detail"]["codigo"] == "cita_otro_paciente"
    creada = cliente.post("/consultas", json={"paciente_id": 1, "fecha": _fecha(-2), "motivo": "Revisión anual", "especialista": "Dra. Demo", "notas": "Sin incidencias"})
    assert creada.status_code == 201
    editada = cliente.patch(f"/consultas/{creada.json()['id']}", json={"motivo": "Revisión semestral"})
    assert editada.json()["motivo"] == "Revisión semestral" and editada.json()["notas"] == "Sin incidencias"
    assert [c["motivo"] for c in cliente.get("/consultas", params={"paciente_id": 1}).json()] == ["Revisión semestral"]


def test_fianzas_estados_validos(cliente):
    fianza = cliente.post("/fianzas", json={"paciente_id": 1, "importe": 500, "fecha": "2026-01-10"}).json()
    assert fianza["estado"] == "pendiente" and fianza["concepto"] == "Fianza"
    devuelta = cliente.patch(f"/fianzas/{fianza['id']}", json={"estado": "devuelta"})
    assert devuelta.status_code == 409 and devuelta.json()["detail"]["codigo"] == "transicion_fianza"
    assert cliente.patch(f"/fianzas/{fianza['id']}", json={"estado": "pagada"}).json()["estado"] == "pagada"
    assert cliente.patch(f"/fianzas/{fianza['id']}", json={"estado": "devuelta"}).json()["estado"] == "devuelta"
    assert cliente.post("/fianzas", json={"paciente_id": 1, "importe": -5, "fecha": "2026-01-10"}).status_code == 422


def test_factura_total_numero_y_estado(cliente):
    respuesta = cliente.post("/facturas", json={"paciente_id": 1, "fecha_emision": "2026-03-01", "lineas": [
        {"concepto": "Consulta", "cantidad": 2, "precio_unitario": 150},
        {"concepto": "Análisis", "precio_unitario": 80.5},
    ]})
    assert respuesta.status_code == 201
    factura = respuesta.json()
    assert factura["total"] == 380.5 and factura["numero"] == f"F-2026-{factura['id']:05d}"
    assert factura["paciente"]["nombre"] == "Paciente Sintético"
    assert cliente.post("/facturas", json={"paciente_id": 1, "fecha_emision": "2026-03-01", "lineas": []}).status_code == 422

    pagada = cliente.post(f"/facturas/{factura['id']}/estado", json={"estado": "pagada"}).json()
    assert pagada["estado"] == "pagada" and pagada["fecha_pago"]
    bloqueada = cliente.patch(f"/facturas/{factura['id']}", json={"notas": "x"})
    assert bloqueada.status_code == 409
    cliente.post(f"/facturas/{factura['id']}/estado", json={"estado": "pendiente"})
    editada = cliente.patch(f"/facturas/{factura['id']}", json={"lineas": [{"concepto": "Consulta", "precio_unitario": 100}]})
    assert editada.json()["total"] == 100
    assert [f["id"] for f in cliente.get("/facturas", params={"estado": "pendiente"}).json()] == [factura["id"]]


# ---------- Informes y medicación ----------

def test_informe_resumen_tiene_en_cuenta_la_medicacion(cliente, monkeypatch):
    llamadas = []
    monkeypatch.setattr(resumenes, "resumir", lambda informe, paciente, medicacion, idioma: llamadas.append((medicacion, idioma)) or "- Resumen sintético")
    cliente.post("/medicaciones", json={"paciente_id": 1, "nombre": "Metformina", "dosis": "850 mg", "frecuencia": "cada 12 h", "via": "oral", "fecha_inicio": "2025-01-01"})
    suspendida = cliente.post("/medicaciones", json={"paciente_id": 1, "nombre": "Ibuprofeno", "dosis": "400 mg", "frecuencia": "cada 8 h", "fecha_inicio": "2025-01-01"}).json()
    cambio = cliente.patch(f"/medicaciones/{suspendida['id']}", json={"activa": False})
    assert cambio.json()["activa"] is False and cambio.json()["fecha_fin"]

    informe = cliente.post("/informes", json={"paciente_id": 1, "titulo": "Informe de alta", "tipo": "alta", "fecha": "2026-02-01", "contenido": "Paciente sintético dado de alta tras revisión cardiológica sin hallazgos."}).json()
    resumido = cliente.post(f"/informes/{informe['id']}/resumir", json={"idioma": "fr"})
    assert resumido.status_code == 200 and resumido.json()["resumen"] == "- Resumen sintético"
    assert [m["nombre"] for m in llamadas[0][0]] == ["Metformina"] and llamadas[0][1] == "fr"

    editado = cliente.patch(f"/informes/{informe['id']}", json={"contenido": "Texto corregido del informe sintético, más largo de veinte caracteres."})
    assert editado.json()["resumen"] is None

    def fallar(*_):
        raise RuntimeError("proveedor caído")
    monkeypatch.setattr(resumenes, "resumir", fallar)
    error = cliente.post(f"/informes/{informe['id']}/resumir", json={})
    assert error.status_code == 503 and error.json()["detail"]["codigo"] == "llm_no_disponible"


def test_medicacion_fechas_invalidas(cliente):
    respuesta = cliente.post("/medicaciones", json={"paciente_id": 1, "nombre": "X", "dosis": "1", "frecuencia": "1", "fecha_inicio": "2026-02-01", "fecha_fin": "2026-01-01"})
    assert respuesta.status_code == 422


# ---------- Videoconsultas y ficha ----------

def test_videoconsulta_vinculada_a_cita(cliente, db):
    cita = _cita(cliente).json()
    video = cliente.post("/videoconsultas", json={"cita_id": cita["id"]})
    assert video.status_code == 201
    video = video.json()
    assert video["paciente_id"] == 1 and video["medico"] == "Dra. Demo"
    assert video["enlace"].startswith("https://meet.jit.si/anisa-demo-") and "Sint" not in video["sala"]
    assert cliente.post("/videoconsultas", json={"cita_id": cita["id"]}).status_code == 409
    assert cliente.get("/citas").json()[0]["videoconsulta_id"] == video["id"]
    cliente.post(f"/citas/{cita['id']}/cancelar")
    assert db.get(Videoconsulta, video["id"]).estado == "cancelada"


def test_ficha_completa(cliente):
    _cita(cliente)
    cliente.post("/fianzas", json={"paciente_id": 1, "importe": 100, "fecha": "2026-01-01"})
    ficha = cliente.get("/pacientes/1/ficha")
    assert ficha.status_code == 200
    datos = ficha.json()
    assert set(datos) == {"paciente", "citas", "consultas", "medicacion", "informes", "fianzas", "facturas", "videoconsultas", "mensajes"}
    assert len(datos["citas"]) == 1 and len(datos["fianzas"]) == 1
    assert cliente.get("/pacientes/999/ficha").status_code == 404


# ---------- Asistente: acciones con aprobación ----------

def test_agente_propone_cita_y_solo_se_crea_al_aprobar(db):
    propuesta = aprobaciones.proponer(db, 2, "Agenda a la paciente", "es", "crear_cita", {
        "paciente_id": 1, "fecha": _fecha(5), "especialidad": "Dermatología", "medico": "Dr. Demo",
    })
    assert propuesta["estado"] == "pendiente" and propuesta["paciente"]["nombre"] == "Paciente Sintético"
    assert db.query(Cita).count() == 0
    resultado = aprobaciones.decidir(db, 2, propuesta["id"], "aprobar")
    assert resultado.estado == "completada" and resultado.decidido_por == {"id": 2, "nombre": "Administrativa Demo"}
    assert db.query(Cita).count() == 1
    paso = db.get(Auditoria, propuesta["id"]).pasos[0]
    assert paso["herramienta"] == "crear_cita" and paso["resultado"]["medico"] == "Dr. Demo"
    assert paso["aprobacion"]["decidido_por"]["nombre"] == "Administrativa Demo"


def test_agente_descartar_factura_no_la_crea(db):
    propuesta = aprobaciones.proponer(db, 1, "Factura", "es", "crear_factura", {
        "paciente_id": 1, "fecha_emision": "2026-03-01", "lineas": [{"concepto": "Consulta", "precio_unitario": 120}],
    })
    assert aprobaciones.decidir(db, 1, propuesta["id"], "rechazar").estado == "rechazada"
    assert db.query(Factura).count() == 0


def test_agente_alta_de_paciente_sin_paciente_previo(db):
    propuesta = aprobaciones.proponer(db, 1, "Alta", "en", "crear_paciente", {"nombre": "Paciente Nueva", "idioma": "ar"})
    assert propuesta["paciente"] is None
    assert aprobaciones.decidir(db, 1, propuesta["id"], "aprobar").resultado["nombre"] == "Paciente Nueva"


def test_agente_argumentos_invalidos_o_conflicto(db):
    with pytest.raises(ValidationError):
        aprobaciones.proponer(db, 1, "x", "es", "registrar_fianza", {"paciente_id": 1, "importe": "mucho", "fecha": "2026-01-01"})
    with pytest.raises(ValueError):
        aprobaciones.proponer(db, 3, "x", "es", "crear_paciente", {"nombre": "Paciente", "idioma": "es"})
    db.add(Cita(paciente_id=2, fecha=_fecha(6), especialidad="Cardiología", medico="Dr. Demo", estado="confirmada", duracion_min=30))
    db.commit()
    propuesta = aprobaciones.proponer(db, 1, "x", "es", "crear_cita", {"paciente_id": 1, "fecha": _fecha(6), "especialidad": "Cardiología", "medico": "Dr. Demo"})
    resultado = aprobaciones.decidir(db, 1, propuesta["id"], "aprobar")
    assert resultado.estado == "fallida" and "Dr. Demo ya tiene una cita" in resultado.error


def test_todas_las_herramientas_de_escritura_requieren_aprobacion():
    nombres = {d["function"]["name"]: d["function"] for d in agente.DEFINICIONES_HERRAMIENTAS}
    assert aprobaciones.HERRAMIENTAS_ACCION <= set(nombres)
    for nombre in aprobaciones.HERRAMIENTAS_ACCION:
        assert "Requiere aprobación humana" in nombres[nombre]["description"]
    assert agente.MAX_PASOS == 8


def test_busqueda_ignora_tildes_y_orden(cliente):
    assert [p["id"] for p in cliente.get("/pacientes", params={"q": "sintetico paciente"}).json()] == [1]
    assert [p["id"] for p in cliente.get("/pacientes/buscar", params={"nombre": "SINTÉTICO"}).json()] == [1]
