from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from dotenv import load_dotenv
from openai import OpenAI
import json, io

load_dotenv()
client = OpenAI()

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class UserSelection(BaseModel):
    context: str                 # "mail" | "web"
    selected: list[str]          # elementos marcados por el usuario

class SpeakRequest(BaseModel):
    text: str

MAIL_PHISHING = {"link", "email", "attachment", "urgent_text", "spoofed_domain"}
WEB_PHISHING  = {"fake_url", "form_extra", "fake_button", "fake_lock", "too_good_offer", "spoofed_domain"}

TEXTS = {
    "link": "El enlace apunta a otro dominio.",
    "email": "El remitente usa un dominio falso.",
    "attachment": "Adjunto con doble extensión peligrosa.",
    "urgent_text": "La urgencia busca que actúes sin revisar.",
    "spoofed_domain": "Se finge un dominio legítimo.",
    "fake_url": "URL insegura que imita a la marca.",
    "form_extra": "Pide datos que no corresponde (PIN, CVV, etc.).",
    "fake_button": "Botón falso para robar credenciales.",
    "fake_lock": "Candado dibujado, no real.",
    "too_good_offer": "Oferta exagerada para engancharte.",
}

def _normalize_steps(missed: list[str], ai_steps: list[dict]) -> list[dict]:
    """Devuelve pasos SOLO para 'missed', en el mismo orden.
       Usa texto/delay de la IA si existen, si no usa fallback + delay incremental."""
    steps = []
    seen = {s.get("action"): s for s in (ai_steps or [])}  # búsqueda rápida por action
    for i, elem in enumerate(missed):
        action = f"highlight_{elem}"
        s = seen.get(action)
        text = (s.get("text").strip() if s and s.get("text") else TEXTS.get(elem, "Elemento sospechoso."))
        # si la IA no mandó delay, usamos incremento 2000 ms
        delay = int(s.get("delay")) if s and isinstance(s.get("delay"), (int, float)) else i * 2000
        steps.append({"text": text, "action": action, "delay": max(0, delay)})
    return steps

@app.post("/evaluate")
def evaluate(selection: UserSelection):
    if selection.context == "mail":
        correct = MAIL_PHISHING
    elif selection.context == "web":
        correct = WEB_PHISHING
    else:
        return {"error": "contexto inválido (use 'mail' o 'web')"}

    missed = list(correct - set(selection.selected))
    hits   = list(correct & set(selection.selected))

    # prompt: IA concisa, UN paso por cada "No detectados"
    prompt = f"""
Eres un maestro digital para entrenar a detectar phishing en: {selection.context}.
El usuario detectó {len(hits)} de {len(correct)} elementos.
Detectados: {hits}
No detectados: {missed}

Responde SOLO con JSON válido exactamente así:

{{
  "steps": [
    {{
      "text": "Frase MUY breve (máx 12 palabras) explicando por qué es phishing.",
      "action": "highlight_<elemento>",    // usa highlight_ + nombre EXACTO de 'No detectados'
      "delay": 0                           // primer paso 0; luego +2000, +4000, etc.
    }}
  ],
  "summary": "Resumen final conciso y motivador."
}}

Reglas:
- Crea UN paso por cada elemento de 'No detectados', en el mismo orden.
- No inventes pasos adicionales.
- 'action' debe ser exactamente highlight_<elemento>.
- Mensajes cortos y directos.
"""

    try:
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "Responde SOLO con JSON válido y conciso."},
                {"role": "user", "content": prompt}
            ],
            response_format={"type": "json_object"},
        )
        raw = resp.choices[0].message.content
        parsed = json.loads(raw)

        ai_steps = parsed.get("steps", [])
        steps = _normalize_steps(missed, ai_steps)

        # si no hay faltantes, no devuelvas pasos
        if not steps:
            return {
                "steps": [],
                "summary": "¡Excelente! Detectaste todos los indicadores de phishing."
            }

        # valida summary
        summary = parsed.get("summary") or f"Detectaste {len(hits)} de {len(correct)}. Revisa los resaltados."
        return {"steps": steps, "summary": summary}

    except Exception:
        # Fallback 100% determinista
        steps = []
        for i, elem in enumerate(missed):
            steps.append({
                "text": TEXTS.get(elem, "Elemento sospechoso."),
                "action": f"highlight_{elem}",
                "delay": i * 2000
            })
        summary = f"Detectaste {len(hits)} de {len(correct)}. Revisa los resaltados."
        return {"steps": steps, "summary": summary, "fallback": True}

@app.post("/speak")
def speak(req: SpeakRequest):
    audio = client.audio.speech.create(
        model="gpt-4o-mini-tts",
        voice="alloy",
        input=req.text
    )
    return StreamingResponse(io.BytesIO(audio.read()), media_type="audio/wav")