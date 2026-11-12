"""Write (or check) the published JSON Schema of the result: docs/result.schema.json.

    python scripts/export_schema.py          # regenerate the file
    python scripts/export_schema.py --check  # exit 1 if the committed file is stale (used by the tests)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from yoraito_model_diff.schema import SCHEMA_VERSION, DiffReport  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "docs" / "result.schema.json"


def render() -> str:
    schema = DiffReport.model_json_schema()
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["title"] = f"yoraito-model-diff result (schema_version {SCHEMA_VERSION})"
    return json.dumps(schema, indent=2) + "\n"


def main(argv: list[str]) -> int:
    text = render()
    if "--check" in argv:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
            print(f"{OUT} is out of date. Run: python scripts/export_schema.py")
            return 1
        print("docs/result.schema.json is up to date.")
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(f"Wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
