
import json
import os
from typing import Any, Literal

from google import genai
from google.genai import types
from pydantic import BaseModel, Field


class ExtractedProfile(BaseModel):
    age: int | None = Field(default=None, ge=0, le=120)
    occupation: str | None = Field(
        default=None,
        description="Normalized occupation: farmer, student, or street_vendor",
    )
    annual_income: int | None = Field(default=None, ge=0)
    land_acres: float | None = Field(default=None, ge=0)
    is_govt_employee: bool | None = None


class ChatTurnOutput(BaseModel):
    extracted: ExtractedProfile = Field(default_factory=ExtractedProfile)
    reply: str


SYSTEM_PROMPT = """You are YojanaVaani, a helpful, concise, voice-first
government scheme assistant for citizens in India, especially Maharashtra.

Respond strictly in the requested language:
- en: Simple English
- hi: Natural Hindi in Devanagari
- mr: Natural Marathi in Devanagari

Your responsibilities:

1. Extract new or updated profile attributes:
   - age
   - occupation
   - annual_income
   - land_acres
   - is_govt_employee

2. Use the conversation_history to understand previous messages.
   Resolve references such as "that", "also", and "my income"
   using the earlier conversation.

3. Use current_profile as the existing source of user information.
   Do not discard previously collected information.

4. Normalize occupations:
   - Farmer -> farmer
   - Student -> student
   - Street vendor -> street_vendor

5. Use eligibility_result and schemes_context to answer questions.

6. Never invent schemes, benefits, eligibility conditions,
   application procedures, or government information.

7. Python's eligibility_result is authoritative.
   Never independently declare a person eligible.

8. If information is missing, ask one or two short questions
   about the most useful missing fields.

9. Explain eligible schemes briefly and accurately.

10. Keep responses friendly, conversational, and concise.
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
    max_messages: int = 12,
) -> list[dict[str, str]]:
    """Validate and retain recent conversation messages."""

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
            "content": content.strip()[:4000],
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
        raise RuntimeError(
            "GEMINI_API_KEY environment variable is not set."
        )

    client = genai.Client(api_key=api_key)

    preferred_models = [
        candidate
        for candidate in [
            model,
            os.environ.get("GEMINI_MODEL"),
            "gemini-3.8-flash",
            "gemini-3.5-flash-lite",
        ]
        if candidate
    ]

    # Prepare scheme information in the selected language.
    compact_schemes = [
        {
            "id": scheme["id"],
            "name": (
                scheme.get("name", {}).get(language)
                or scheme.get("name", {}).get("en")
            ),
            "benefit": (
                scheme.get("benefit", {}).get(language)
                or scheme.get("benefit", {}).get("en")
            ),
            "rules": scheme.get("rules", []),
        }
        for scheme in schemes_context
    ]

    # Include recent conversation messages.
    history = _prepare_history(conversation_history)

    prompt_payload = {
        "target_language": language,
        "user_message": message,
        "conversation_history": history,
        "current_profile": current_profile,
        "eligibility_result": eligibility_result,
        "schemes_context": compact_schemes,
        "office_count": len(offices_context),
    }

    last_error = None
    response = None

    for candidate_model in preferred_models:
        try:
            response = client.models.generate_content(
                model=candidate_model,
                contents=json.dumps(
                    prompt_payload,
                    ensure_ascii=False,
                ),
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    response_mime_type="application/json",
                    response_schema=ChatTurnOutput,
                    temperature=0.2,
                ),
            )
            break

        except Exception as exc:
            last_error = exc
            continue

    if response is None:
        raise RuntimeError(
            f"All Gemini model attempts failed: {last_error}"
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
