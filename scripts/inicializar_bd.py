"""Prepara una base de datos Postgres VACÍA para Anisa (por ejemplo, un proyecto nuevo de Supabase).

Uso:
    python -m scripts.inicializar_bd

Qué hace:
1. Activa la extensión pgvector (la necesita la tabla documento_chunks del RAG).
2. Crea todas las tablas a partir de los modelos (api/models_orm.py).
3. Marca la base de datos como "al día" en Alembic (alembic stamp head), para que las
   migraciones futuras partan de aquí.

En una base de datos que YA tiene las tablas de Anisa no hay que usar este script, sino:
    alembic upgrade head
"""
from dotenv import load_dotenv
load_dotenv()

from sqlalchemy import inspect, text

from alembic import command
from alembic.config import Config

from api.database import Base, engine
from api import models_orm  # noqa: F401  (registra los modelos)


def main():
    if inspect(engine).has_table("pacientes"):
        raise SystemExit("La base de datos ya tiene tablas. Usa `alembic upgrade head` en su lugar.")
    with engine.begin() as conexion:
        conexion.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(engine)
    command.stamp(Config("alembic.ini"), "head")
    print("Base de datos inicializada. Siguiente paso: python -m scripts.generar_datos")


if __name__ == "__main__":
    main()
