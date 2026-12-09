"""Resumen de informes médicos con el LLM.

El resumen es una ayuda de lectura para el equipo administrativo, no una valoración clínica:
el prompt prohíbe añadir información que no esté en el texto y pide señalar (sin recomendar
nada) las diferencias entre los fármacos que menciona el informe y la medicación registrada.
"""
from api.llm import MODELO, cliente

IDIOMAS = {"es": "español", "en": "inglés", "ar": "árabe", "fr": "francés"}

PROMPT = """Eres la asistente administrativa del equipo de Atención al Paciente Internacional.
Resume el informe médico siguiente en {idioma}, en 4 a 8 viñetas breves (empieza cada una con "- "):
motivo, hallazgos principales, diagnóstico si consta, tratamiento o plan, y seguimiento.

Reglas:
- Usa solo información que aparezca en el informe. Si algo no consta, no lo menciones.
- No des recomendaciones clínicas ni interpretes resultados más allá de lo escrito.
- Ten en cuenta la medicación activa registrada en la ficha (abajo). Añade al final una viñeta
  "Medicación:" que indique, solo como observación para el equipo, si el informe menciona
  fármacos que no están registrados o si hay fármacos registrados que el informe no menciona.
  Si no hay medicación registrada, dilo así.
- No incluyas datos identificativos del paciente (nombre, pasaporte, teléfono) en el resumen."""


def _medicacion_texto(medicacion):
    if not medicacion:
        return "(sin medicación activa registrada)"
    return "\n".join(
        f"- {m['nombre']} {m['dosis']}, {m['frecuencia']}" + (f", vía {m['via']}" if m.get("via") else "")
        for m in medicacion
    )


def resumir(informe, paciente, medicacion, idioma="es"):
    respuesta = cliente.chat.completions.create(
        model=MODELO,
        messages=[
            {"role": "system", "content": PROMPT.format(idioma=IDIOMAS.get(idioma, "español"))},
            {"role": "user", "content": (
                f"Tipo de informe: {informe['tipo']} · Fecha: {informe['fecha']} · Título: {informe['titulo']}\n\n"
                f"Medicación activa registrada:\n{_medicacion_texto(medicacion)}\n\n"
                f"Texto del informe:\n{informe['contenido']}"
            )},
        ],
        temperature=0.2,
    )
    texto = (respuesta.choices[0].message.content or "").strip()
    if not texto:
        raise ValueError("El modelo devolvió un resumen vacío")
    return texto
