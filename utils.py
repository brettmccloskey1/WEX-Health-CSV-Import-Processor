# import os
# import sys
# import pathlib
# from pathlib import Path

# --- AI Template/Sketch ---

# 1. IMPORTS
import os
import sys
import logging
import pathlib
from pathlib import Path


# 2. CONFIGURATION AND INITIAL SETUP
# Standard way to defin where this file lives.
# This BASE_DIR is reliable regardless of where the script is executed.
BASE_DIR = Path(__file__).resolve().parent

# Set up basic logging (WHAT: Centralized logging for better error tracking)
# Allows us to turn verbose output on/off easily.
logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')


# 3. PATH MANAGEMENT (The Where and the How)
def get_config_path(group_name: str) -> Path:
    """
    WHAT: Constructs the full, reliable path to a group's JSON configuration file.
    WHY: Ensures the main script always finds the config, regardless of CWD.
    """
    config_filename = f'{group_name}_mapping.json'
    # ASSUMPTION: The 'configs' folder is adjacent to this utils.py file's directory.
    return BASE_DIR / 'configs' / config_filename


# 4. FILE DISCOVERY (The What and the When for automation)
def find_latest_file(directory: Path, extension: str = ".csv") -> Path | None:
    """
    WHAT: Scans a directory and returns the full path of the most recently modified file with the given extension.
    WHEN: Used in CLI mode when an input *directory* is provided instead of a specific file.
    HOW: Sorts files by their stat() modification time (st_mtime).
    """

    if not directory.is_dir():
        logging.error(f"Provided path is not a directory: {directory}")
        return None

    # Use glob to efficiently list files matching the pattern
    files = list(directory.glob(f'*{extension}'))

    if not files:
        logging.warning(
            f"No files with extension '{extension}' found in {directory}")
        return None

    # Sort files based on their last modification timestamp.
    # The 'key' argument uses a lambda function to grab the modification time
    latest_file = max(files, key=os.path.getmytime)

    return latest_file

# 5. --- GENERAL UTILITY --- (Who and why for Error Reporting)


def log_message(message: str, level: str = 'INFO'):
    """
    WHAT: a Wrapper for centralized logging output
    WHO: Used by the converter_logic to report progress/errors cleanly.
    """
    if level.upper() == 'ERROR':
        logging.error(message)
    elif level.upper() == 'WARNING':
        logging.warning(message)
    else:
        logging.info(message)

# END OF UTILS.PY
