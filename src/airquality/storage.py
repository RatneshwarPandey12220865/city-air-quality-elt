"""Raw JSON storage: a local folder or a GCS bucket, chosen by RAW_URI."""

import json
import os
from datetime import date
from pathlib import Path


class RawStore:
    def __init__(self, uri: str | None = None):
        self.uri = (uri or os.environ.get("RAW_URI", "./data/raw")).rstrip("/")
        self._bucket = None
        if self.uri.startswith("gs://"):
            from google.cloud import storage

            bucket, _, self._prefix = self.uri.removeprefix("gs://").partition("/")
            self._bucket = storage.Client().bucket(bucket)

    @staticmethod
    def key(source: str, day: date) -> str:
        return f"{source}/dt={day.isoformat()}/data.json"

    def write(self, source: str, day: date, document: dict) -> str:
        """Overwrite the file for this day, so a refetch leaves one copy."""
        body = json.dumps(document, separators=(",", ":"))
        key = self.key(source, day)
        if self._bucket:
            self._blob(key).upload_from_string(body, content_type="application/json")
        else:
            path = Path(self.uri) / key
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(body, encoding="utf-8")
            tmp.replace(path)  # a crash never leaves a half-written file behind
        return f"{self.uri}/{key}"

    def read(self, source: str, day: date) -> dict:
        key = self.key(source, day)
        if self._bucket:
            return json.loads(self._blob(key).download_as_text())
        return json.loads((Path(self.uri) / key).read_text(encoding="utf-8"))

    def _blob(self, key: str):
        return self._bucket.blob(f"{self._prefix}/{key}" if self._prefix else key)
