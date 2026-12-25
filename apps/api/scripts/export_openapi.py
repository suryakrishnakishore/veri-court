"""Export the OpenAPI spec deterministically.

Builds the app via ``create_app`` with explicit dummy dev settings so no env
vars or services are required, then writes ``apps/api/openapi.json`` with
sorted keys, 2-space indent, and a trailing newline.
"""

from __future__ import annotations

import json
from pathlib import Path

from vericourt.core.config import Settings
from vericourt.main import create_app


def main() -> None:
    """Build the app and write openapi.json."""
    settings = Settings(app_env="dev", _env_file=None)
    app = create_app(settings)
    spec = app.openapi()
    output_path = Path(__file__).resolve().parent.parent / "openapi.json"
    output_path.write_text(
        json.dumps(spec, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
