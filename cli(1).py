import argparse
import sys
import json
import logging
from pathlib import Path
from npm_processor import NPMProcessor
from qb_processor import QBProcessor

# Configure logging for CLI output
logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
logger = logging.getLogger("CLI")


def load_config(group: str, file_type: str) -> dict:
    """
    Constructs the config path based on Group and Type, then loads it.
    Pattern: config/{group}_{file_type}.json
    """
    config_dir = Path("config")
    config_filename = f"{group}_{file_type}.json"
    config_path = config_dir / config_filename

    logger.info(f"Looking for config at: {config_path}")

    if not config_path.exists():
        raise FileNotFoundError(
            f"Configuration file not found: {config_path}. "
            f"Make sure a config file exists for Group '{group}' and Type '{file_type}'."
        )

    with open(config_path, 'r') as f:
        return json.load(f)


def find_newest_input_file(group: str, file_type: str) -> Path:
    """
    Scans Input_files/{group}/{file_type} for the newest CSV.
    """
    base_input_dir = Path("Input_files")
    target_dir = base_input_dir / group / file_type

    if not target_dir.exists():
        raise FileNotFoundError(
            f"Input directory does not exist: {target_dir}")

    input_files = (list(target_dir.glob("*.csv")) +
                   list(target_dir.glob("*.xlsx")) +
                   list(target_dir.glob("*.xls")))
    if not input_files:
        raise FileNotFoundError(f"No input files found in {target_dir}")

    # Find newest file by modification time
    newest_file = max(input_files, key=lambda f: f.stat().st_mtime)
    logger.info(f"Auto-detected newest file: {newest_file.name}")
    return newest_file


def run_cli_mode():
    """
    Main execution function for CLI arguments.
    """
    parser = argparse.ArgumentParser(description="COBRA Processor CLI Mode")

    # Required arguments
    parser.add_argument("--type", required=True, choices=["NPM", "QB"],
                        help="The type of processor to use (NPM or QB)")
    parser.add_argument("--group", required=True,
                        help="The group name (must match config filename prefix)")

    # Mutually exclusive group for Input: either specific path OR auto flag
    input_group = parser.add_mutually_exclusive_group(required=True)
    input_group.add_argument("--input", type=str,
                             help="Path to the input CSV file")
    input_group.add_argument("--auto", action="store_true",
                             help="Automatically find the newest file in standard input folder")

    # Optional Output
    parser.add_argument("--output", type=str,
                        help="Path to save the output file. If omitted, auto-generates in standard output folder.")

    args = parser.parse_args()

    try:
        # 1. Load Configuration
        config = load_config(args.group, args.type)
        logger.info(f"Loaded configuration for {args.group} ({args.type})")

        # 2. Determine Input Path
        if args.auto:
            input_path = find_newest_input_file(args.group, args.type)
        else:
            input_path = Path(args.input)
            if not input_path.exists():
                raise FileNotFoundError(f"Input file not found: {input_path}")

        # 3. Determine Output Path
        if args.output:
            output_path = Path(args.output)
        else:
            # Auto-generate output path: Output_files/{group}/{type}/{filename}_processed.csv
            output_dir = Path("Output_files") / args.group / args.type
            output_dir.mkdir(parents=True, exist_ok=True)
            output_filename = f"{input_path.stem}_processed.csv"
            output_path = output_dir / output_filename

        logger.info(f"Input: {input_path}")
        logger.info(f"Output: {output_path}")

        # 4. Initialize Processor
        processor = None
        if args.type == "NPM":
            processor = NPMProcessor(config)
        elif args.type == "QB":
            processor = QBProcessor(config)

        # 5. Run Processing
        result_message = processor.run(input_path, output_path)

        # 6. Final Output
        print("\n" + "="*40)
        print("PROCESSING SUCCESSFUL")
        print("="*40)
        print(result_message)

    except Exception as e:
        logger.error(f"Critical Error: {e}")
        sys.exit(1)
