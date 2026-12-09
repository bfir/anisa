"""Tests del buzón: entrada por webhook (formato propio y de Postmark), vinculación con la ficha,
clasificación, carpetas, análisis con el LLM simulado y respuesta (con el envío simulado)."""
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from api import buzon
from api.auth import get_current_user
from api.database import Base, get_db
from api.main import app
from api.models_orm import Auditoria, CorreoEntrante, Mensaje, Paciente, Usuario

SECRETO = "secreto-de-prueba"


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all([
            Usuario(id=2, nombre="Administrativa Demo", email="adm@example.test", rol="administrativo", password_hash="x"),
            Usuario(id=3, nombre="Lectura", email="read@example.test", rol="lector", password_hash="x"),
            Paciente(id=1, nombre="Paciente Árabe", email="Fatima@Example.test", idioma="ar", activo=True),
        ])
        session.commit()
        yield session
    engine.dispose()


@pytest.fixture
def cliente(db, monkeypatch):
    monkeypatch.setenv("BUZON_WEBHOOK_SECRET", SECRETO)
    usuario = {"id": 2}
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: db.get(Usuario, usuario["id"])
    with TestClient(app) as client:
        client.como = lambda usuario_id: usuario.update(id=usuario_id)
        yield client
    app.dependency_overrides.clear()


def _entrar(cliente, datos, secreto=SECRETO):
    return cliente.post("/buzon/entrante", json=datos, headers={"X-Buzon-Secret": secreto} if secreto else {})


def test_webhook_exige_secreto(cliente, monkeypatch):
    datos = {"remitente_email": "a@example.test", "asunto": "Hola", "cuerpo": "Texto"}
    assert _entrar(cliente, datos, secreto=None).status_code == 401
    assert _entrar(cliente, datos, secreto="otro").status_code == 401
    monkeypatch.delenv("BUZON_WEBHOOK_SECRET")
    assert _entrar(cliente, datos).status_code == 503


def test_entrada_vincula_ficha_y_clasifica(cliente, db):
    r = _entrar(cliente, {"remitente_email": "fatima@example.test", "asunto": "طلب موعد مراجعة",
                          "cuerpo": "مرحباً، أود حجز موعد مراجعة في قسم طب العيون."})
    assert r.status_code == 200 and r.json()["nuevo"] is True
    correo = db.get(CorreoEntrante, r.json()["id"])
    assert correo.paciente_id == 1 and correo.idioma == "ar" and correo.categoria == "cita"
    assert correo.estado == "nuevo" and correo.remitente_nombre == "Paciente Árabe"
    assert db.query(Auditoria).filter(Auditoria.origen == "correo").count() == 1


def test_entrada_formato_postmark_y_sin_duplicados(cliente, db):
    datos = {"From": "Claire Dubois <claire@example.test>", "FromName": "Claire Dubois",
             "FromFull": {"Email": "claire@example.test", "Name": "Claire Dubois"},
             "Subject": "Question sur une facture", "TextBody": "Bonjour, j'ai une question sur ma facture.",
             "MessageID": "abc-123", "Date": "Wed, 09 Dec 2026 09:12:00 +0100"}
    primero = _entrar(cliente, datos).json()
    segundo = _entrar(cliente, datos).json()
    assert primero["id"] == segundo["id"] and segundo["nuevo"] is False
    correo = db.get(CorreoEntrante, primero["id"])
    assert correo.paciente_id is None and correo.categoria == "facturacion"
    assert correo.remitente_nombre == "Claire Dubois"


def test_entrada_rechaza_sin_remitente(cliente):
    assert _entrar(cliente, {"asunto": "x", "cuerpo": "y"}).status_code == 422


def test_carpetas_y_resumen(cliente):
    _entrar(cliente, {"remitente_email": "fatima@example.test", "asunto": "Cita", "cuerpo": "Quiero una cita"})
    _entrar(cliente, {"remitente_email": "x@example.test", "asunto": "Hola", "cuerpo": "Una duda sobre el tratamiento"})
    assert len(cliente.get("/buzon").json()) == 2
    assert [c["categoria"] for c in cliente.get("/buzon?carpeta=cita").json()] == ["cita"]
    assert len(cliente.get("/buzon?carpeta=sin_ficha").json()) == 1
    resumen = cliente.get("/buzon/resumen").json()
    assert resumen["sin_leer"] == 2 and resumen["carpetas"]["tratamiento"] == 1

    correo_id = cliente.get("/buzon?carpeta=cita").json()[0]["id"]
    assert cliente.post(f"/buzon/{correo_id}/estado", json={"estado": "archivado"}).status_code == 200
    assert len(cliente.get("/buzon").json()) == 1
    assert len(cliente.get("/buzon?carpeta=archivados").json()) == 1


def test_lector_no_puede_cambiar(cliente):
    correo_id = _entrar(cliente, {"remitente_email": "x@example.test", "cuerpo": "Hola"}).json()["id"]
    cliente.como(3)
    assert cliente.get(f"/buzon/{correo_id}").status_code == 200
    assert cliente.post(f"/buzon/{correo_id}/estado", json={"estado": "leido"}).status_code == 403


def test_vincular_y_desvincular(cliente):
    correo_id = _entrar(cliente, {"remitente_email": "otro@example.test", "cuerpo": "Hola"}).json()["id"]
    r = cliente.post(f"/buzon/{correo_id}/vincular", json={"paciente_id": 1})
    assert r.json()["paciente"]["id"] == 1 and r.json()["idioma"] == "ar"
    assert cliente.post(f"/buzon/{correo_id}/vincular", json={"paciente_id": 99}).status_code == 404
    assert cliente.post(f"/buzon/{correo_id}/vincular", json={}).json()["paciente"] is None


def test_analizar_guarda_ayuda_de_lectura(cliente, monkeypatch):
    correo_id = _entrar(cliente, {"remitente_email": "fatima@example.test", "cuerpo": "مرحباً"}).json()["id"]
    monkeypatch.setattr(buzon, "_llamar_llm", lambda correo: json.dumps({
        "categoria": "cita", "idioma": "ar", "traduccion": "Hola", "resumen": "Pide cita",
        "propuesta": "Crear una cita", "borrador": "مرحباً"}))
    r = cliente.post(f"/buzon/{correo_id}/analizar").json()
    assert r["traduccion"] == "Hola" and r["propuesta"] == "Crear una cita" and r["analizado"]

    def falla(correo):
        raise RuntimeError("sin red")
    monkeypatch.setattr(buzon, "_llamar_llm", falla)
    assert cliente.post(f"/buzon/{correo_id}/analizar").status_code == 503


def test_responder_envia_y_guarda_en_historial(cliente, db, monkeypatch):
    enviados = []
    monkeypatch.setattr(buzon, "enviar_correo", lambda email, tipo, texto, asunto=None: enviados.append((email, asunto)) or "enviado")
    correo_id = _entrar(cliente, {"remitente_email": "fatima@example.test", "asunto": "Cita", "cuerpo": "Hola"}).json()["id"]
    r = cliente.post(f"/buzon/{correo_id}/responder", json={"texto": "Gracias, lo gestionamos."})
    assert r.status_code == 200 and r.json()["estado"] == "respondido"
    assert enviados == [("fatima@example.test", "Re: Cita")]
    assert db.query(Mensaje).filter(Mensaje.paciente_id == 1).count() == 1

    monkeypatch.setattr(buzon, "enviar_correo", lambda *a, **k: "fallido")
    assert cliente.post(f"/buzon/{correo_id}/responder", json={"texto": "Otra"}).status_code == 502
