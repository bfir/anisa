import os
import random
import secrets
from datetime import datetime, timedelta

from faker import Faker

from dotenv import load_dotenv
load_dotenv()

from api.database import SessionLocal
from api.models_orm import (
    Auditoria, Cita, Consulta, Factura, Fianza, InformeMedico, LineaFactura, Medicacion, Mensaje,
    CorreoEntrante, Pago, Paciente, Usuario, Videoconsulta,
)
from scripts.sembrar_buzon import sembrar as sembrar_buzon

fake = Faker("es_ES")
Faker.seed(42)
random.seed(42)

IDIOMAS = ["es", "en", "ar", "fr"]
ESPECIALIDADES = ["Cardiología", "Traumatología", "Dermatología",
                  "Oftalmología", "Ginecología", "Neurología"]
ASEGURADORAS = ["Bupa Global", "Cigna", "Allianz Care", "AXA", "GeoBlue"]
CONCEPTOS = [("Primera consulta", 180), ("Consulta de seguimiento", 120),
             ("Prueba diagnóstica", 350), ("Intervención", 2400), ("Análisis clínicos", 90)]
MOTIVOS = ["Revisión anual", "Seguimiento de tratamiento", "Valoración de resultados",
           "Dolor persistente", "Segunda opinión", "Control postoperatorio"]
# Medicación sintética y genérica (no procede de ningún paciente real).
MEDICAMENTOS = [("Paracetamol", "1 g", "cada 8 h", "oral"), ("Omeprazol", "20 mg", "cada 24 h", "oral"),
                ("Atorvastatina", "20 mg", "cada 24 h", "oral"), ("Metformina", "850 mg", "cada 12 h", "oral"),
                ("Enoxaparina", "40 mg", "cada 24 h", "subcutanea"), ("Salbutamol", "100 mcg", "a demanda", "inhalada")]


def limpiar_tablas(db):
    """Borra todo lo que hubiera antes, para partir de cero en cada ejecución."""
    # Primero lo que apunta a otras tablas (claves foráneas), después lo apuntado.
    db.query(CorreoEntrante).delete()
    for modelo in (Videoconsulta, Consulta, InformeMedico, Medicacion, LineaFactura, Factura, Fianza):
        db.query(modelo).delete()
    db.query(Auditoria).delete()  # referencia a usuarios: hay que borrarla antes
    db.query(Mensaje).delete()
    db.query(Cita).delete()
    db.query(Pago).delete()
    db.query(Paciente).delete()
    db.query(Usuario).delete()

    db.commit()


def crear_pacientes_demo(db):
    demo = [
        ("Fátima Al Mansouri", "Emiratos Árabes Unidos", "ar", "1990-04-12", "Daman Health Insurance"),
        ("Laura García", "España", "es", "1985-11-02", "Sanitas"),
        ("James Cole", "Reino Unido", "en", "1978-06-30", "Bupa Global"),
        ("Camille Dubois", "Francia", "fr", "1992-09-15", "AXA"),
    ]
    for nombre, pais, idioma, fecha_nacimiento, aseguradora in demo:
        paciente = Paciente(
            nombre=nombre,
            pais=pais,
            idioma=idioma,
            pasaporte="DEMO0000",
            telefono="+34600000000",
            email=f"{nombre.split()[0].lower()}@demo.test",
            aseguradora=aseguradora,
            fecha_nacimiento=fecha_nacimiento,
        )
        db.add(paciente)
    db.commit()


def crear_citas(db, paciente_id):
    for _ in range(random.randint(1, 4)):
        dias = random.randint(-30, 30)
        dia = datetime.now() + timedelta(days=dias)
        fecha = dia.replace(hour=random.randint(9, 17), minute=random.choice([0, 30]))
        if dias < 0:
            estado = "completada"
        else:
            estado = random.choice(["confirmada", "confirmada", "pendiente"])
        if random.random() < 0.1:
            estado = "cancelada"
        cita = Cita(
            paciente_id=paciente_id,
            fecha=fecha.strftime("%Y-%m-%d %H:%M"),
            especialidad=random.choice(ESPECIALIDADES),
            medico=f"Dr. {fake.last_name()}",
            estado=estado,
            duracion_min=random.choice([30, 30, 45, 60]),
        )
        db.add(cita)
        db.flush()
        if estado == "completada":
            db.add(Consulta(
                paciente_id=paciente_id, cita_id=cita.id, fecha=cita.fecha,
                motivo=random.choice(MOTIVOS), especialista=cita.medico,
                notas="Consulta sintética de demostración.", creado_en=cita.fecha,
            ))
        elif estado != "cancelada" and random.random() < 0.15:
            db.add(Videoconsulta(
                paciente_id=paciente_id, cita_id=cita.id, medico=cita.medico, fecha=cita.fecha,
                sala=f"anisa-demo-{secrets.token_hex(10)}", estado="programada", creado_en=cita.fecha,
            ))


def crear_facturacion(db, paciente_id):
    for _ in range(random.randint(0, 3)):
        estado = random.choice(["pendiente", "pagada"])
        fecha = fake.date_this_year().strftime("%Y-%m-%d")
        factura = Factura(
            paciente_id=paciente_id, fecha_emision=fecha, estado=estado,
            fecha_pago=fecha if estado == "pagada" else None, creado_en=fecha,
            lineas=[
                LineaFactura(concepto=concepto, cantidad=1, precio_unitario=float(precio))
                for concepto, precio in random.sample(CONCEPTOS, random.randint(1, 3))
            ],
        )
        db.add(factura)
        db.flush()
        factura.numero = f"F-{fecha[:4]}-{factura.id:05d}"
    if random.random() < 0.3:
        db.add(Fianza(
            paciente_id=paciente_id, concepto="Fianza de ingreso", importe=random.choice([500.0, 1000.0, 1500.0]),
            fecha=fake.date_this_year().strftime("%Y-%m-%d"), estado=random.choice(["pendiente", "pagada", "devuelta"]),
        ))


def crear_historia(db, paciente_id):
    hoy = datetime.now().strftime("%Y-%m-%d")
    for nombre, dosis, frecuencia, via in random.sample(MEDICAMENTOS, random.randint(0, 3)):
        db.add(Medicacion(
            paciente_id=paciente_id, nombre=nombre, dosis=dosis, frecuencia=frecuencia, via=via,
            fecha_inicio=fake.date_between(start_date="-2y", end_date="-1m").strftime("%Y-%m-%d"),
            activa=True, creado_en=hoy,
        ))
    if random.random() < 0.4:
        especialidad = random.choice(ESPECIALIDADES)
        db.add(InformeMedico(
            paciente_id=paciente_id, titulo=f"Informe de {especialidad.lower()}", tipo="consulta",
            fecha=fake.date_between(start_date="-6m", end_date="today").strftime("%Y-%m-%d"),
            contenido=(
                f"INFORME SINTÉTICO DE DEMOSTRACIÓN ({especialidad}).\n"
                "Motivo de consulta: revisión programada.\n"
                "Exploración: sin hallazgos relevantes.\n"
                "Pruebas: analítica dentro de la normalidad.\n"
                "Juicio clínico: paciente estable.\n"
                "Tratamiento: continuar con la medicación habitual.\n"
                "Seguimiento: nueva revisión en 6 meses."
            ),
            creado_en=hoy,
        ))


def crear_usuarios_demo(db):
    from api.auth import hash_password
    # La contraseña de admin NO se publica: se lee de ADMIN_PASSWORD o se genera
    # una aleatoria y se muestra una sola vez por consola.
    admin_password = os.getenv("ADMIN_PASSWORD")
    if not admin_password:
        admin_password = secrets.token_urlsafe(12)
        print(f"ADMIN_PASSWORD no definida. Contraseña de admin generada: {admin_password}")
    # Igual para la cuenta de personal administrativo (ADMINISTRATIVO_PASSWORD).
    administrativo_password = os.getenv("ADMINISTRATIVO_PASSWORD")
    if not administrativo_password:
        administrativo_password = secrets.token_urlsafe(12)
        print(f"ADMINISTRATIVO_PASSWORD no definida. Contraseña generada: {administrativo_password}")
    usuarios = [
        ("Admin", "admin@anisa.dev", admin_password, "admin"),
        ("Coordinador", "coordinador@anisa.dev", "coord123", "coordinador"),
        ("Administrativo", "administrativo@anisa.dev", administrativo_password, "administrativo"),
    ]
    for nombre, email, password, rol in usuarios:
        db.add(Usuario(
            nombre=nombre,
            email=email,
            password_hash=hash_password(password),
            rol=rol,
        ))
    db.commit()


def main():
    db = SessionLocal()

    limpiar_tablas(db)
    crear_pacientes_demo(db)
    crear_usuarios_demo(db)

    for _ in range(40):
        paciente = Paciente(
            nombre=fake.name(),
            pais=fake.country(),
            idioma=random.choice(IDIOMAS),
            pasaporte=fake.bothify("??######").upper(),
            telefono=fake.phone_number(),
            email=fake.safe_email(),
            aseguradora=random.choice(ASEGURADORAS),
            fecha_nacimiento=fake.date_of_birth(minimum_age=18, maximum_age=85).strftime("%Y-%m-%d"),
        )
        db.add(paciente)
        db.commit()  # necesario ya, para que paciente.id exista antes de usarlo abajo

        crear_citas(db, paciente.id)
        crear_facturacion(db, paciente.id)
        crear_historia(db, paciente.id)

    # Los 4 pacientes fijos de la demo también tienen agenda, facturas e historia.
    for paciente in db.query(Paciente).filter(Paciente.pasaporte == "DEMO0000"):
        crear_citas(db, paciente.id)
        crear_facturacion(db, paciente.id)
        crear_historia(db, paciente.id)

    db.commit()
    sembrar_buzon(db)

    for modelo, nombre in [
        (Paciente, "pacientes"), (Cita, "citas"), (Consulta, "consultas"), (Factura, "facturas"),
        (Fianza, "fianzas"), (Medicacion, "medicaciones"), (InformeMedico, "informes"),
        (Videoconsulta, "videoconsultas"), (Mensaje, "mensajes"), (CorreoEntrante, "correos del buzón"), (Usuario, "usuarios"),
    ]:
        total = db.query(modelo).count()
        print(f"{nombre}: {total} filas")

    db.close()


if __name__ == "__main__":
    main()
