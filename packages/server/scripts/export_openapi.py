import json
from pathlib import Path

from app.main import app

CONTRACT = Path(__file__).resolve().parents[2] / "contracts" / "openapi.json"

if __name__ == "__main__":
    CONTRACT.parent.mkdir(exist_ok=True)
    CONTRACT.write_text(
        json.dumps(app.openapi(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
