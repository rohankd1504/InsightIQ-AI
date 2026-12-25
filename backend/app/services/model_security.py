from pathlib import Path
from typing import Any
import joblib

from app.config import settings


def validate_model_path(model_path: str) -> Path:
    """Validate that model_path resolves strictly inside settings.storage_path / 'models' and is a .joblib file."""
    if not model_path or not isinstance(model_path, str):
        raise ValueError("Invalid model artifact path.")

    models_dir = (settings.storage_path / "models").resolve()
    raw_path = Path(model_path)
    resolved = raw_path.resolve()

    if raw_path.suffix.lower() != ".joblib" or resolved.suffix.lower() != ".joblib":
        raise ValueError("Invalid model artifact path.")

    try:
        resolved.relative_to(models_dir)
    except ValueError as exc:
        raise ValueError("Invalid model artifact path.") from exc

    if resolved == models_dir:
        raise ValueError("Invalid model artifact path.")

    return resolved


def safe_load_model(model_path: str) -> Any:
    """Validate model artifact path, ensure it exists, and load it via joblib."""
    path = validate_model_path(model_path)
    if not path.exists() or not path.is_file():
        raise FileNotFoundError("Trained model artifact not found.")
    return joblib.load(path)
