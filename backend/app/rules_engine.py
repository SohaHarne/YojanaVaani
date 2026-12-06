
import math
from typing import Any


def _compare(actual: Any, op: str, expected: Any) -> bool:
    if op == "eq":
        return actual == expected
    if op == "neq":
        return actual != expected
    if op == "gte":
        return actual is not None and actual >= expected
    if op == "lte":
        return actual is not None and actual <= expected
    if op == "gt":
        return actual is not None and actual > expected
    if op == "lt":
        return actual is not None and actual < expected
    if op == "in":
        return (
            actual in expected
            if isinstance(expected, (list, set, tuple))
            else False
        )
    raise ValueError(f"Unsupported operator: {op}")


def evaluate_schemes(
    profile: dict[str, Any],
    schemes: list[dict[str, Any]],
) -> dict[str, Any]:
    eligible = []
    not_eligible = []
    need_more_info = []
    needs_official_verification = []

    for scheme in schemes:
        rules = scheme.get("rules") or []
        matched_reasons = []
        missing_fields = []
        failed_hard_rule = False

        for rule in rules:
            field = rule["field"]
            op = rule["op"]
            target = rule["value"]

            if field not in profile or profile[field] is None:
                if field not in missing_fields:
                    missing_fields.append(field)
                continue

            actual = profile[field]

            if _compare(actual, op, target):
                matched_reasons.append(
                    f"{field} ({actual}) matches {op} {target}"
                )
            else:
                failed_hard_rule = True
                break

        item = {
            "id": scheme["id"],
            "name": scheme["name"],
            "category": scheme.get("category"),
            "benefit": scheme.get("benefit"),
            "documents": scheme.get("documents", []),
            "apply_at": scheme.get("apply_at", []),
            "official_url": scheme.get("official_url"),
            "last_verified": scheme.get("last_verified"),
        }

        if failed_hard_rule:
            item["status"] = "not_eligible"
            not_eligible.append(item)

        elif missing_fields:
            item["status"] = "need_more_info"
            item["missing_fields"] = missing_fields
            need_more_info.append(item)

        elif scheme.get("verification_required", False) or not rules:
            item["status"] = "needs_official_verification"
            item["matched_reasons"] = matched_reasons
            item["verification_note"] = scheme.get(
                "verification_note",
                "Your details match the available checks, but final eligibility must be confirmed by the official department.",
            )
            needs_official_verification.append(item)

        else:
            item["status"] = "eligible"
            item["matched_reasons"] = matched_reasons
            eligible.append(item)

    return {
        "eligible": eligible,
        "need_more_info": need_more_info,
        "needs_official_verification": needs_official_verification,
        "not_eligible": not_eligible,
    }


def build_checklist(eligible_schemes: list[dict[str, Any]]) -> dict[str, Any]:
    if not eligible_schemes:
        return {"for_all_schemes": [], "scheme_specific": {}}

    doc_to_schemes: dict[str, list[str]] = {}

    for scheme in eligible_schemes:
        sid = scheme["id"]

        for doc in scheme.get("documents", []):
            doc_to_schemes.setdefault(doc, [])

            if sid not in doc_to_schemes[doc]:
                doc_to_schemes[doc].append(sid)

    total_schemes = len(eligible_schemes)

    for_all = sorted(
        [
            doc
            for doc, sids in doc_to_schemes.items()
            if len(sids) == total_schemes
        ]
    )

    scheme_specific: dict[str, list[str]] = {
        scheme["id"]: [] for scheme in eligible_schemes
    }

    for doc, sids in doc_to_schemes.items():
        if len(sids) < total_schemes:
            for sid in sids:
                scheme_specific[sid].append(doc)

    return {
        "for_all_schemes": for_all,
        "scheme_specific": scheme_specific,
    }


def haversine_km(
    lat1: float,
    lng1: float,
    lat2: float,
    lng2: float,
) -> float:
    radius_km = 6371.0

    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)

    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1)
        * math.cos(phi2)
        * math.sin(d_lambda / 2) ** 2
    )

    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return round(radius_km * c, 2)


def find_nearest_offices(
    lat: float,
    lng: float,
    offices: list[dict[str, Any]],
    service: str | None = None,
    limit: int = 3,
) -> list[dict[str, Any]]:
    ranked = []

    for office in offices:
        services = office.get("services", [])

        if service and service not in services:
            continue

        distance = haversine_km(
            lat,
            lng,
            office["lat"],
            office["lng"],
        )

        ranked.append({
            **office,
            "distance_km": distance,
        })

    ranked.sort(key=lambda item: item["distance_km"])

    return ranked[:limit]
