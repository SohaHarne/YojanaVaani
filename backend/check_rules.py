import json
from pathlib import Path
from app.rules_engine import build_checklist, evaluate_schemes

schemes = json.loads(Path("app/data/schemes.json").read_text(encoding="utf-8"))
profile = {"occupation": "farmer", "land_acres": 2.0}

res = evaluate_schemes(profile, schemes)
print("EVAL:", json.dumps(res, ensure_ascii=False, indent=2))
print("CHECKLIST:", json.dumps(build_checklist(res["eligible"]), ensure_ascii=False, indent=2))