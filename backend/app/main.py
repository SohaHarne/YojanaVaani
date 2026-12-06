import json
from pathlib import Path
from typing import Any, Literal
from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.rules_engine import build_checklist, evaluate_schemes, find_nearest_offices

DATA_DIR = Path(__file__).resolve().parent / "data"


def _load_json(filename: str, fallback: list[dict[str, Any]]) -> list[dict[str, Any]]:
    path = DATA_DIR / filename
    if not path.exists():
        return fallback
    return json.loads(path.read_text(encoding="utf-8"))


DEFAULT_SCHEMES: list[dict[str, Any]] = [
    {
        "id": "pm_kisan_sample",
        "name": {
            "en": "PM-KISAN Income Support",
            "hi": "पीएम-किसान सम्मान निधि",
            "mr": "पीएम-किसान सन्मान निधी",
        },
        "category": "agriculture",
        "benefit": {
            "en": "Rs. 6,000 per year in three installments",
            "hi": "तीन किस्तों में प्रति वर्ष ₹6,000",
            "mr": "तीन हप्त्यांत प्रति वर्ष ₹6,000",
        },
        "rules": [
            {"field": "occupation", "op": "eq", "value": "farmer"},
            {"field": "land_acres", "op": "gte", "value": 0.01},
            {"field": "is_govt_employee", "op": "eq", "value": False},
        ],
        "documents": ["aadhaar", "land_record_7_12", "bank_passbook"],
        "apply_at": ["csc", "tehsil_office"],
        "official_url": "https://pmkisan.gov.in/",
        "last_verified": "2026-12-06",
    }
]

DEFAULT_OFFICES: list[dict[str, Any]] = [
    {
        "id": "office_wagholi_csc",
        "type": "csc",
        "name": {
            "en": "Wagholi Aaple Sarkar CSC",
            "hi": "वाघोली आपले सरकार सेवा केंद्र",
            "mr": "वाघोली आपले सरकार सेवा केंद्र",
        },
        "address": "Wagholi Main Road, Pune, Maharashtra",
        "lat": 18.5802,
        "lng": 73.9787,
        "timings": "Mon-Sat 09:30-18:30",
        "services": ["income_certificate", "scheme_applications", "document_scan"],
    }
]

SCHEMES: list[dict[str, Any]] = _load_json("schemes.json", DEFAULT_SCHEMES)
OFFICES: list[dict[str, Any]] = _load_json("offices.json", DEFAULT_OFFICES)

app = FastAPI(title="YojanaVaani API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class EligibilityRequest(BaseModel):
    profile: dict[str, Any] = Field(default_factory=dict)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1)
    language: Literal["en", "hi", "mr"] = "en"
    profile: dict = Field(default_factory=dict)
    history: list[dict] = Field(default_factory=list)

@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "app": "YojanaVaani"}


@app.post("/eligibility")
def eligibility(payload: EligibilityRequest) -> dict[str, Any]:
    return evaluate_schemes(payload.profile, SCHEMES)


@app.get("/checklist")
def checklist(scheme_ids: str = Query(default="")) -> dict[str, Any]:
    selected_ids = {s.strip() for s in scheme_ids.split(",") if s.strip()}
    matched = [s for s in SCHEMES if s["id"] in selected_ids]
    return build_checklist(matched)


@app.get("/offices")
def offices(
    lat: float = Query(...),
    lng: float = Query(...),
    service: str | None = Query(default=None),
    limit: int = Query(default=3, ge=1, le=20),
) -> dict[str, Any]:
    return {"offices": find_nearest_offices(lat, lng, OFFICES, service=service, limit=limit)}


@app.post("/chat")
def chat(payload: ChatRequest) -> dict[str, Any]:
    # Lightweight fallback extractor if ai_assistant.py or GEMINI_API_KEY is not configured yet
    try:
        from app.ai_assistant import run_chat_turn

        initial_eval = evaluate_schemes(payload.profile, SCHEMES)
        turn = run_chat_turn(
            message=payload.message,
            language=payload.language,
            current_profile=payload.profile,
            eligibility_result=initial_eval,
            schemes_context=SCHEMES,
            offices_context=OFFICES,
            conversation_history=payload.history,

        )
        updated_profile = turn["updated_profile"]
        reply = turn["reply"]
   
    except Exception:
        updated_profile = dict(payload.profile)

        # Keep the chatbot useful even when Gemini is unavailable.
        fallback_replies = {
            "en": (
                "I'm having trouble connecting to the AI service right now. "
                "Your information is still available. Please tell me your "
                "age, occupation, annual income, or land ownership so I can "
                "help you explore relevant schemes."
            ),
            "hi": (
                "अभी AI सेवा से जुड़ने में समस्या हो रही है। "
                "आपकी जानकारी सुरक्षित है। कृपया अपनी उम्र, व्यवसाय, "
                "वार्षिक आय या जमीन की जानकारी बताएं।"
            ),
            "mr": (
                "सध्या AI सेवेशी जोडण्यात अडचण येत आहे. "
                "तुमची माहिती सुरक्षित आहे. कृपया तुमचे वय, व्यवसाय, "
                "वार्षिक उत्पन्न किंवा जमिनीची माहिती सांगा."
            ),
        }

        reply = fallback_replies.get(
            payload.language,
            fallback_replies["en"],
        )


    final_eval = evaluate_schemes(updated_profile, SCHEMES)
    checklist_data = build_checklist(final_eval["eligible"])
    return {
        "reply": reply,
        "profile": updated_profile,
        "eligibility": final_eval,
        "checklist": checklist_data,
    }