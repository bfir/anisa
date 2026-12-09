"""Cliente de Groq compartido por el agente (api/agente.py) y los resúmenes de informes
(api/resumenes.py), para tener una sola configuración del modelo."""
import os

from dotenv import load_dotenv
from groq import Groq

load_dotenv()

cliente = Groq(api_key=os.environ["GROQ_API_KEY"])
MODELO = "openai/gpt-oss-120b"
