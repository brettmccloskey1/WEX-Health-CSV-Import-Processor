import json
import logging
from pathlib import Path
from typing import Dict, Any, Optional


class ConfigManager:
    """
    Central handler for loading and validating JSON configurations.
    Removes this logic from the GUI and CLI.
    """

    def __init__(self, config_dir: str = "config"):
        self.logger = logging.getLogger(__name__)
        # Determine the base path relative to this script file
        # This ensures it works even if you run the script from a different folder
        self.base_dir = Path(__file__).resolve().parent.parent
        self.config_dir = self.base_dir / config_dir

    def load_config_by_name(self, group: str, file_type: str) -> Optional[Dict[str, Any]]:
        """
        Loads a config based on the standard naming convention:
        {group}_{file_type}.json
        """
        filename = f"{group}_{file_type}.json"
        config_path = self.config_dir / filename
        return self._load_from_path(config_path)

    def load_config_by_path(self, filepath: str) -> Optional[Dict[str, Any]]:
        """
        Loads a config from a specific file path (used in Manual/Browse mode).
        """
        return self._load_from_path(Path(filepath))

    def _load_from_path(self, path: Path) -> Optional[Dict[str, Any]]:
        """Internal helper to actually read and parse the JSON."""
        self.logger.info(f"Attempting to load config: {path}")

        if not path.exists():
            self.logger.error(f"Configuration file not found: {path}")
            raise FileNotFoundError(f"Config file not found: {path.name}")

        try:
            with open(path, 'r') as f:
                config_data = json.load(f)

            # Run validation immediately upon loading
            self.validate_config(config_data)

            self.logger.info(
                f"Successfully loaded config: {config_data.get('name', 'Unnamed')}")
            return config_data

        except json.JSONDecodeError as e:
            self.logger.error(f"Invalid JSON format in {path.name}: {e}")
            raise ValueError(
                f"The configuration file {path.name} is not valid JSON. \nError: {e}")
        except Exception as e:
            self.logger.error(f"Unexpected error loading config: {e}")
            raise

    def validate_config(self, config: Dict[str, Any]):
        """
        Ensures the config dictionary has the bare minimum required keys.
        """
        # 1. Check strictly required keys
        required_keys = ["input_columns", "mappings"]
        missing = [key for key in required_keys if key not in config]

        if missing:
            # We allow input columns to be missing if use only specified columns is false?
            # For now, le's enforce structure
            raise ValueError(f"Config is missing required keys: {missing}")

        # 2. Check for QB specific requirements if it looks like a QB Config
        if "qb_identification_column" in config or "grouping_key_column" in config:
            qb_reqs = ["grouping_key_column"]
            missing_qb = [key for key in qb_reqs if key not in config]
            if missing_qb:
                raise ValueError(
                    f"QB Config is missing required keys: {missing_qb}")

        return True
