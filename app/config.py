"""Configuration management for IT Asset Manager."""

import json
from pathlib import Path

_PROJECT_ROOT = Path(r"C:\Users\ash21318\Documents\ITAssetManager")
_CONFIG_PATH = _PROJECT_ROOT / "config.json"

_DEFAULTS: dict = {
    "db_path": str(_PROJECT_ROOT / "data" / "asset_manager.db"),
    "export_base_path": r"C:\Users\ash21318\Aitken Spence PLC\IT Operations - AST - Documents\ITAssetManager",
    "export_paths": {
        "procurement_hardware": "Procurements/Hardware",
        "procurement_software": "Procurements/Software",
        "procurement_general": "Procurements/General",
        "rented_laptops": "Rented_Laptops",
        "rented_printers": "Rented_Printers",
        "repairs": "Repairs_Maintenance",
        "licenses": "Software_Licenses",
    },
    "theme": "dark",
    "date_format": "yyyy-MM-dd",
}


def load_config() -> dict:
    """Load configuration from config.json, falling back to defaults.

    Returns a merged dict of defaults overridden by any saved values.
    Also ensures the data directory exists.
    """
    config = dict(_DEFAULTS)
    config["export_paths"] = dict(_DEFAULTS["export_paths"])

    if _CONFIG_PATH.exists():
        try:
            with _CONFIG_PATH.open("r", encoding="utf-8") as f:
                saved = json.load(f)
            config.update(saved)
            if "export_paths" in saved:
                config["export_paths"] = {**_DEFAULTS["export_paths"], **saved["export_paths"]}
        except (json.JSONDecodeError, OSError):
            pass  # fall back to defaults silently

    # Ensure the data directory exists
    Path(config["db_path"]).parent.mkdir(parents=True, exist_ok=True)

    return config


def save_config(config: dict) -> None:
    """Persist the given configuration dict to config.json.

    Args:
        config: Full configuration dictionary to save.
    """
    with _CONFIG_PATH.open("w", encoding="utf-8") as f:
        json.dump(config, f, indent=4)


def get_export_path(config: dict, export_key: str) -> Path:
    """Resolve the full export directory path for a given export key.

    Args:
        config: Loaded configuration dictionary.
        export_key: One of the keys in config["export_paths"].

    Returns:
        Absolute Path to the export directory.

    Raises:
        KeyError: If export_key is not found in export_paths.
    """
    relative = config["export_paths"][export_key]
    return Path(config["export_base_path"]) / relative
