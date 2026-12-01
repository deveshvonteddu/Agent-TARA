"""Load and publish complete TARA model runs through one versioned manifest."""
import datetime
import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from typing import Optional
from uuid import uuid4

import joblib


class ModelRegistry:
    def __init__(self, models_dir: Optional[str] = None):
        self.models_dir = Path(models_dir) if models_dir else Path(__file__).resolve().parents[3] / "models"
        self.models_dir.mkdir(parents=True, exist_ok=True)
        self.metadata_path = self.models_dir / "model_registry_metadata.json"
        self._cache = {}
        self._lock = Lock()

    def publish_run(self, artifacts, run_id):
        """Serialize and verify all artifacts before replacing the active manifest."""
        saved_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
        manifest = {}
        for name, (model, metadata) in artifacts.items():
            path = self.models_dir / f"{name}-{run_id}.joblib"
            if path.exists():
                raise FileExistsError(path)
            joblib.dump(model, path, compress=3)
            joblib.load(path)
            manifest[name] = {
                **metadata,
                "artifact_file": path.name,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "run_id": run_id,
                "saved_at": saved_at,
            }
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.models_dir, delete=False) as tmp:
            json.dump(manifest, tmp, indent=2, allow_nan=False)
        Path(tmp.name).replace(self.metadata_path)

    def save_artifact(self, artifact_name, obj, metadata):
        """Preserve the single-artifact save API for local callers."""
        name = f"{artifact_name}-{uuid4().hex}.joblib"
        path = self.models_dir / name
        joblib.dump(obj, path, compress=3)
        manifest = self.load_all_metadata()
        manifest[artifact_name] = {
            **metadata, "artifact_file": name,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "saved_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.models_dir, delete=False) as tmp:
            json.dump(manifest, tmp, indent=2, allow_nan=False)
        Path(tmp.name).replace(self.metadata_path)

    def load_artifact(self, artifact_name, manifest=None):
        manifest = self.load_all_metadata() if manifest is None else manifest
        meta = manifest.get(artifact_name)
        if meta is None:
            return None
        filename = meta["artifact_file"]
        if Path(filename).name != filename:
            raise ValueError("Invalid registry artifact filename")
        path = self.models_dir / filename
        checksum = meta.get("sha256")
        with self._lock:
            cache_key = (filename, checksum, path.stat().st_mtime_ns, path.stat().st_size)
            if cache_key not in self._cache:
                if checksum and hashlib.sha256(path.read_bytes()).hexdigest() != checksum:
                    raise ValueError(f"Artifact checksum mismatch: {artifact_name}")
                self._cache[cache_key] = joblib.load(path)
            return self._cache[cache_key]

    def load_all_metadata(self):
        if not self.metadata_path.exists():
            return {}
        return json.loads(self.metadata_path.read_text(encoding="utf-8"))

    def get_metadata(self, artifact_name):
        return self.load_all_metadata().get(artifact_name)
