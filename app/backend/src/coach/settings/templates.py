"""Local rubric templates: named lists of criteria saved on this computer only.

Stored as ``rubric_templates.json`` in the per-user data folder (next to ``settings.json``).
Nothing here is uploaded, and a template is always edited and approved again before a run.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
import uuid
from pathlib import Path
from typing import Any

_LOCK = threading.RLock()
FILE_NAME = "rubric_templates.json"


class TemplateError(ValueError):
    """``code`` is a key of ``criteria.templates.copy`` in thresholds.yaml."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class TemplateStore:
    def __init__(self, data_dir: str | Path):
        self.dir = Path(data_dir)

    @property
    def path(self) -> Path:
        return self.dir / FILE_NAME

    def _read(self) -> list[dict[str, Any]]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        rows = data.get("templates") if isinstance(data, dict) else None
        out: list[dict[str, Any]] = []
        for row in rows or []:
            if (
                isinstance(row, dict)
                and isinstance(row.get("id"), str)
                and isinstance(row.get("name"), str)
                and isinstance(row.get("criteria"), list)
            ):
                out.append(
                    {
                        "id": row["id"],
                        "name": row["name"],
                        "criteria": [c for c in row["criteria"] if isinstance(c, str)],
                    }
                )
        return out

    def _write(self, rows: list[dict[str, Any]]) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(dir=self.dir, prefix=".rubric-", suffix=".tmp")
        tmp = Path(name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"templates": rows}, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
        finally:
            tmp.unlink(missing_ok=True)

    @staticmethod
    def _check_name(name: str, rows: list[dict[str, Any]], max_chars: int, skip: str = "") -> str:
        name = " ".join(name.split())
        if not name or len(name) > max_chars:
            raise TemplateError("need_name")
        if any(r["name"].casefold() == name.casefold() and r["id"] != skip for r in rows):
            raise TemplateError("name_taken")
        return name

    def list(self) -> list[dict[str, Any]]:
        with _LOCK:
            return self._read()

    def save(
        self, name: str, criteria: list[str], *, max_templates: int, max_name_chars: int
    ) -> dict[str, Any]:
        with _LOCK:
            rows = self._read()
            name = self._check_name(name, rows, max_name_chars)
            if not criteria:
                raise TemplateError("need_items")
            if len(rows) >= max_templates:
                raise TemplateError("too_many")
            row = {"id": uuid.uuid4().hex, "name": name, "criteria": list(criteria)}
            rows.append(row)
            self._write(rows)
            return row

    def rename(self, template_id: str, name: str, *, max_name_chars: int) -> dict[str, Any]:
        with _LOCK:
            rows = self._read()
            row = next((r for r in rows if r["id"] == template_id), None)
            if row is None:
                raise TemplateError("not_found")
            row["name"] = self._check_name(name, rows, max_name_chars, skip=template_id)
            self._write(rows)
            return row

    def delete(self, template_id: str) -> None:
        with _LOCK:
            rows = self._read()
            kept = [r for r in rows if r["id"] != template_id]
            if len(kept) == len(rows):
                raise TemplateError("not_found")
            self._write(kept)
