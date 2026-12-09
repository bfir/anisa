"""Añade al buzón cuatro correos de ejemplo (sintéticos) para la demo, sin tocar el resto de datos.

    python -m scripts.sembrar_buzon

Se puede ejecutar varias veces: cada correo lleva un Message-ID fijo y no se duplica. Pasan por
la misma función que el webhook, así que se vinculan a la ficha y se clasifican igual que un
correo real."""
from datetime import datetime, timedelta

from dotenv import load_dotenv
load_dotenv()

from api import buzon
from api.database import SessionLocal


def correos_demo(ahora=None):
    ahora = ahora or datetime.now()
    hace = lambda **kw: (ahora - timedelta(**kw)).strftime("%Y-%m-%d %H:%M")
    return [
        {"mensaje_id": "demo-buzon-1", "remitente_email": "fátima@demo.test", "recibido_en": hace(minutes=40),
         "asunto": "طلب موعد مراجعة",
         "cuerpo": "مرحباً، أود حجز موعد مراجعة في قسم طب العيون. يناسبني الصباح في الأسبوع القادم. شكراً لكم."},
        {"mensaje_id": "demo-buzon-2", "remitente_email": "james@demo.test", "recibido_en": hace(hours=1, minutes=5),
         "asunto": "Question about my invoice",
         "cuerpo": "Hello, could you confirm whether my last invoice includes the follow-up consultation? "
                   "My insurer is asking for an itemised copy. Thank you, James"},
        {"mensaje_id": "demo-buzon-3", "remitente_email": "claire.dubois@example.org", "remitente_nombre": "Claire Dubois",
         "recibido_en": hace(days=1, hours=2), "asunto": "Question sur un traitement",
         "cuerpo": "Bonjour, je dois passer une IRM la semaine prochaine. Dois-je arrêter mon traitement "
                   "avant l'examen ? Merci d'avance. Claire Dubois"},
        {"mensaje_id": "demo-buzon-4", "remitente_email": "consultas.demo@example.org", "remitente_nombre": "Remitente de ejemplo",
         "recibido_en": hace(days=1, hours=5), "asunto": "Información sobre segunda opinión",
         "cuerpo": "Buenas tardes, quería saber qué documentación necesitan para pedir una segunda "
                   "opinión en Neurología desde el extranjero. Un saludo."},
    ]


def sembrar(db):
    nuevos = 0
    for datos in correos_demo():
        _, nuevo = buzon.recibir_correo(db, datos)
        nuevos += nuevo
    db.commit()
    return nuevos


def main():
    db = SessionLocal()
    try:
        print(f"Correos de ejemplo añadidos al buzón: {sembrar(db)}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
