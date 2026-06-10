import logging
from pathlib import Path
from typing import Dict, Generator
from npm_processor import NPMProcessor
from qb_processor import QBProcessor


class BatchProcessor:
    """
    Handles batch processing of multiple files in a directory.
    Decouples the iteration logic from the GUI.
    """

    def __init__(self, config: Dict, processor_type: str):
        self.config = config
        self.processor_type = processor_type
        self.stats = {"success": 0, "failed": 0, "total": 0}
        self.logger = logging.getLogger(__name__)

    def process_folder(self, src_dir: Path, dest_dir: Path) -> Generator[str, None, None]:
        """
        Generator that yields status messages while processing files.
        Using yield allows the GUI to update in real-time (streaming logs).
        """
        # Check if directory exists
        if not src_dir.exists():
            yield f"Error: Source directory not found: {src_dir}"
            return

        input_files = (list(src_dir.glob("*.csv")) +
                       list(src_dir.glob("*.xlsx")) +
                       list(src_dir.glob("*.xls")))
        self.stats["total"] = len(input_files)

        if not input_files:
            yield f"No input files found in {src_dir}"
            return

        yield f"Found {len(input_files)} files to process..."
        yield "-" * 40

        for i, file_path in enumerate(input_files, 1):
            try:
                yield f"[{i}/{len(csv_files)}] Processing {file_path.name}..."

                # Set Output Path
                output_filename = f"{file_path.stem}_processed.csv"
                output_path = dest_dir / output_filename

                # Instantiate the correct processor
                # We instantiate here to ensure a clean state for each file
                if self.processor_type == "NPM":
                    processor = NPMProcessor(self.config)
                elif self.processor_type == "QB":
                    processor = QBProcessor(self.config)
                else:
                    raise ValueError(
                        f"Unknown processor type: {self.processor_type}")

                # Run it
                # Note: processor.run returns a string report, but we might not want
                # to dump the whole thing into the batch log unless it's an error.
                result_msg = processor.run(file_path, output_path)

                # Simple success check (if run() didn't raise an exception)
                yield "   -> Success!"
                self.stats["success"] += 1

            except Exception as e:
                yield f"   -> FAILED: {str(e)}"
                self.stats["failed"] += 1

        yield "-" * 40
        yield f"Batch Complete. Success: {self.stats['success']}, Failed: {self.stats['failed']}"
