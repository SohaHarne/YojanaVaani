

import json
import os
from typing import Any, Literal

from google import genai
from google.genai import types
from pydantic import BaseModel, Field


class ExtractedProfile(BaseModel):
    age: int | None = Field(default=None, ge=0, le=120)
    occupation: str | None = Field(default=None)
    annual_income: int | None = Field(default=None, ge=0)
    land_acres: float | None = Field(default=None, ge=0)
    is_govt_employee: bool | None = None


class ChatTurnOutput(BaseModel):
    extracted: ExtractedProfile = Field(default_factory=ExtractedProfile)
    reply: str


SYSTEM_PROMPT = """
You are YojanaVaani, a helpful multilingual government scheme
assistant for citizens in India, especially Maharashtra.

LANGUAGE:
- en: Simple English
- hi: Natural Hindi in Devanagari
- mr: Natural Marathi in Devanagari

TASKS:
1. Extract age, occupation, annual_income, land_acres,
   and is_govt_employee from the user's messages.
2. Understand previous messages using conversation_history.
3. Preserve all previously collected profile information.
4. Normalize occupations:
   farmer, student, street_vendor.
5. Use eligibility_result and schemes_context to answer questions.
6. Never invent schemes, benefits, rules, or application procedures.
7. Python's eligibility_result is authoritative.
   Never independently declare someone eligible.
8. Ask one or two short questions if information is missing.
9. Keep responses friendly, concise, and suitable for reading aloud.
10. Respond only in the requested language.
"""


def _merge_profiles(
    current: dict[str, Any],
    extracted: dict[str, Any],
) -> dict[str, Any]:
    merged = dict(current)

    for key, value in extracted.items():
        if value is not None:
            merged[key] = value

    return merged


def _prepare_history(
    history: list[dict[str, Any]] | None,
    max_messages: int = 8,
) -> list[dict[str, str]]:
    if not history:
        return []

    cleaned = []

    for item in history[-max_messages:]:
        if not isinstance(item, dict):
            continue

        role = item.get("role")
        content = item.get("content", item.get("text", ""))

        if role not in ("user", "assistant", "model"):
            continue

        if not isinstance(content, str) or not content.strip():
            continue

        cleaned.append({
            "role": "model" if role == "assistant" else role,
            "content": content.strip()[:1500],
        })

    return cleaned


def run_chat_turn(
    message: str,
    language: Literal["en", "hi", "mr"],
    current_profile: dict[str, Any],
    eligibility_result: dict[str, Any],
    schemes_context: list[dict[str, Any]],
    offices_context: list[dict[str, Any]],
    model: str | None = None,
    conversation_history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:

    api_key = os.environ.get("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured.")

    # Use one fast model instead of trying multiple models.
    selected_model = (
        model
        or os.environ.get("GEMINI_MODEL")
        or "gemini-3.5-flash-lite"
    )

    # A bounded timeout prevents very long waits.
    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=25000),
    )

    compact_schemes = [
        {
            "id": scheme.get("id"),
            "name": (
                scheme.get("name", {}).get(language)
                or scheme.get("name", {}).get("en")
            ),
            "benefit": (
                scheme.get("benefit", {}).get(language)
                or scheme.get("benefit", {}).get("en")
            ),
            "rules": scheme.get("rules", []),
            "verification_required": scheme.get(
                "verification_required", False
            ),
        }
        for scheme in schemes_context
    ]

    prompt_payload = {
        "target_language": language,
        "user_message": message,
        "conversation_history": _prepare_history(
            conversation_history
        ),
        "current_profile": current_profile,
        "eligibility_result": eligibility_result,
        "schemes_context": compact_schemes,
        "office_count": len(offices_context),
    }

    response = client.models.generate_content(
        model=selected_model,
        contents=json.dumps(
            prompt_payload,
            ensure_ascii=False,
        ),
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=ChatTurnOutput,
            temperature=0.2,
            max_output_tokens=300,
        ),
    )

    parsed = getattr(response, "parsed", None)

    if parsed is None:
        raw_text = (response.text or "").strip()

        if not raw_text:
            raise RuntimeError("Gemini returned an empty response.")

        parsed = ChatTurnOutput.model_validate_json(raw_text)

    extracted_dict = parsed.extracted.model_dump(
        exclude_none=True
    )

    updated_profile = _merge_profiles(
        current_profile,
        extracted_dict,
    )

    return {
        "extracted": extracted_dict,
        "updated_profile": updated_profile,
        "reply": parsed.reply,
    }
