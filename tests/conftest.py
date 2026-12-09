"""Configuración común de los tests.

Los módulos de api/ leen variables de entorno al importarse (DATABASE_URL, SECRET_KEY…). Si hay
un .env se usa; si no (por ejemplo en CI), se ponen valores de prueba para que los tests unitarios,
que usan SQLite en memoria y simulan el LLM y el correo, puedan ejecutarse sin servicios externos."""
import os

from dotenv import load_dotenv

load_dotenv()
for variable, valor in {
    "DATABASE_URL": "sqlite://",
    "SECRET_KEY": "clave-solo-para-tests",
    "GROQ_API_KEY": "gsk-test",
    "RESEND_API_KEY": "re-test",
    "EMAIL_DEMO_DESTINO": "demo@example.test",
    "COHERE_API_KEY": "cohere-test",
}.items():
    os.environ.setdefault(variable, valor)
