import pandas as pd
import logging
from abc import ABC, abstractmethod
from pathlib import Path
from typing import List, Dict, Any
from datetime import datetime

# --- NEW IMPORTS ---
import transformers
import validators


class BaseProcessor(ABC):
    """
    Abstract Base Class for all file processors.
    Orchestrates the flow: Load -> Validate -> Transform -> Save.
    """

    def __init__(self, config_data: Dict):
        """Initializes the processor with config data."""
        self.config = config_data
        self.logger = logging.getLogger(self.__class__.__name__)

        # Initializes all the empty buckets
        self.input_df = pd.DataFrame()
        self.output_rows: List[Dict] = []
        self.errors: List[Dict] = []
        self.stats = {
            "total_rows": 0,
            "processed": 0,
            "failed": 0,
            "skipped_dependents": 0
        }
        self.logger.info(
            f"Processor initialized with config: {self.config.get('name', 'Unnamed')}")

    def validate_config(self):
        """ 
        Validates that config has all required keys.
        (Note: We will move this to ConfigManager in Phase 2, keeping it here for now)
        """
        self.logger.info("Validating configuration...")

        # We can't strictly type check 'self' against child classes comfortably here
        # without circular imports, so we look at the config 'type' or specific keys.
        # For now, we'll rely on the config having a 'type' field or infer it.

        # Simplification: Just check generally or rely on child classes to crash early?
        # Let's keep the basic check but make it safer.
        required_keys = ["input_columns"]
        missing = [key for key in required_keys if key not in self.config]

        if missing:
            self.logger.error(f"Config is missing required keys: {missing}")
            raise ValueError(f"Config is missing required keys: {missing}")

        self.logger.info("Configuration validated successfully")

    def load_input_file(self, filepath: Path) -> pd.DataFrame:
        """Reads CSV, validates structure, and stores it."""
        self.logger.info(f"Attempting to load input file: {filepath}")

        try:
            suffix = filepath.suffix.lower()
            if suffix in ('.xlsx', '.xls'):
                df = pd.read_excel(filepath)
            else:
                df = pd.read_csv(filepath)
        except FileNotFoundError:
            self.logger.error(f"File not found: {filepath}")
            raise FileNotFoundError(f"File not found at {filepath}")
        except Exception as e:
            self.logger.error(f"Error reading file: {e}")
            raise

        # Optional: Filter columns
        if self.config.get("use_only_specified_columns", False):
            required_cols = self.config.get("input_columns", [])
            keep_cols = [col for col in required_cols if col in df.columns]
            df = df[keep_cols]
            self.logger.info(f"Filtered to {len(keep_cols)} columns.")

        # Hook for QB Processor (Multi-row conversion)
        # Note: In a perfect world, this is a separate "Pre-Processor" step.
        # For now, we check a capability flag or let the child class handle it via override.
        # However, to keep 'Base' generic, we'll leave the hook for the child class to implement
        # 'preprocess_input(df)' if needed, OR we check the instance type.
        # Checking instance type (isinstance) requires importing the child class -> Circular Import!
        # FIX: We define a method 'preprocess_raw_input(df)' that does nothing by default.
        df = self.preprocess_raw_input(df)

        # --- NEW: Use External Validator ---
        required_cols = self.config.get("input_columns", [])
        missing_cols = validators.validate_required_columns(df, required_cols)

        if missing_cols:
            self.logger.error(f"Input file is missing columns: {missing_cols}")
            raise ValueError(
                f"Input file is missing required columns: {missing_cols}")

        self.input_df = df
        self.stats["total_rows"] = len(df)
        self.logger.info(f"Loaded {len(df)} rows.")
        return self.input_df

    def preprocess_raw_input(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Hook for child classes to modify data immediately after loading 
        (e.g., QB multi-row conversion). Default does nothing.
        """
        return df

    def get_input_column_name(self, output_field_name: str) -> str:
        """Converts an output field name to its corresponding input column name."""
        return self.config.get("mappings", {}).get(output_field_name, output_field_name)

    def run_data_quality_checks(self, df: pd.DataFrame):
        """Statistical analysis utilizing the new validators module."""
        self.logger.info("Running data quality checks...")

        # Check 1: Age Outliers
        if "DOB" in df.columns:
            # Iterate rows where DOB is invalid
            for idx, val in df['DOB'].items():
                if not validators.is_valid_age(val):
                    # We can flag it. Note: Using -1 for row because we aren't in the main loop
                    # Or we can be precise:
                    self.add_error(
                        idx + 2, "DOB", f"Impossible age derived from {val}", "WARNING")

        # Check 2: Future Dates
        date_cols = ['HireDate', 'EventDate', 'TerminationDate']
        for col in date_cols:
            if col in df.columns:
                for idx, val in df[col].items():
                    if validators.is_future_date(val):
                        self.add_error(
                            idx + 2, col, f"Future date found: {val}", "WARNING")

        # Check 3: Encoding Issues
        text_cols = ['FirstName', 'LastName', 'Address1']
        for col in text_cols:
            if col in df.columns:
                for idx, val in df[col].items():
                    if validators.has_special_characters(val):
                        self.add_error(
                            idx + 2, col, f"Non-ASCII characters found", "WARNING")

        self.logger.info("Data quality checks complete")

    def add_error(self, row_num: int, field: str, message: str, severity: str = "ERROR", row_data: pd.Series = None):
        """Adds a standardized error dictionary to the self.errors list"""
        name = ""
        if row_data is not None:
            # Try to find a name for the error report
            first_col = self.config.get("mappings", {}).get(
                "FirstName", "FirstName")
            last_col = self.config.get(
                "mappings", {}).get("LastName", "LastName")

            if first_col in row_data or last_col in row_data:
                name = f"{row_data.get(last_col, '')}, {row_data.get(first_col, '')}"

        self.errors.append({
            "row": row_num,
            "name": name,
            "field": field,
            "message": message,
            "severity": severity
        })

        if severity == "ERROR":
            self.logger.error(f"Row {row_num} ({field}): {message}")
        else:
            self.logger.warning(f"Row {row_num} ({field}): {message}")

    # --- Abstract & Conductor Methods ---

    @abstractmethod
    def validate_all_rows(self, df: pd.DataFrame) -> bool:
        """Must be implemented by child classes."""
        pass

    def generate_error_report(self, output_path: Path = None) -> str:
        """Formats self.errors into a readable report string."""
        if not self.errors:
            return "No errors or warnings reported."

        errors = [e for e in self.errors if e['severity'] == 'ERROR']
        warnings = [e for e in self.errors if e['severity'] == 'WARNING']

        report = f"\n\n{'='*60}\nPROCESSING REPORT\n{'='*60}\n\n"

        if errors:
            report += f"BLOCKING ERRORS ({len(errors)}):\n" + "-" * 60 + "\n"
            for e in errors:
                row_str = str(e['row']) if e['row'] != -1 else "File"
                report += f"Row {row_str} [{e['field']}]: {e['message']}\n"
            report += "\n"

        if warnings:
            report += f"WARNINGS ({len(warnings)}):\n" + "-" * 60 + "\n"
            for w in warnings:
                row_str = str(w['row']) if w['row'] != -1 else "File"
                report += f"Row {row_str} [{w['field']}]: {w['message']}\n"

        if output_path:
            self._save_error_csv(output_path)

        return report

    def _save_error_csv(self, output_path: Path):
        """Helper to save errors to CSV"""
        try:
            df = pd.DataFrame(self.errors)
            if not df.empty:
                csv_path = output_path.parent / \
                    f"{output_path.stem}_ERRORS.csv"
                df.to_csv(csv_path, index=False)
                self.logger.info(f"Error report saved to {csv_path}")
        except Exception as e:
            self.logger.error(f"Could not save error report: {e}")

    def generate_reconciliation_report(self) -> str:
        """Creates a summary comparing input vs output."""
        # (Logic mostly identical to original, just cleaner)
        report = f"\n{'='*60}\nRECONCILIATION REPORT\n{'='*60}\n\n"
        report += f"Total Rows Read: {self.stats['total_rows']}\n"
        report += f"Total Rows Written: {len(self.output_rows)}\n"
        report += f"Successfully Processed: {self.stats['processed']}\n"
        report += f"Errors: {len([e for e in self.errors if e['severity'] == 'ERROR'])}\n"

        # Add QB specifics if they exist in stats
        if "qb_count" in self.stats:
            report += f"QBs Found: {self.stats['qb_count']}\n"

        return report

    def save_output_file(self, output_path: Path):
        """Converts self.output_rows to CSV."""
        if not self.output_rows:
            self.logger.warning("No output rows to save.")
            return

        try:
            df = pd.DataFrame(self.output_rows)
            df.to_csv(output_path, index=False, header=False)
            self.logger.info(f"Saved {len(df)} rows to {output_path}")
        except Exception as e:
            self.logger.error(f"Failed to save output file: {e}")
            raise

    def run(self, input_path: Path, output_path: Path) -> str:
        """Main conductor method."""
        self.logger.info(f"--- Processing started for {input_path.name} ---")
        try:
            self.validate_config()
            df = self.load_input_file(input_path)

            self.run_data_quality_checks(df)
            self.validate_all_rows(df)  # Child class logic

            self.stats['processed'] = len(self.output_rows)

            blocking = [e for e in self.errors if e['severity'] == 'ERROR']
            if blocking:
                self.stats['failed'] = len(blocking)
                self.logger.error(f"Stopped. {len(blocking)} blocking errors.")
                return self.generate_error_report(output_path)

            if not self.output_rows:
                return "Processing complete, but no output rows generated."

            self.save_output_file(output_path)

            success_msg = f"Processing complete!\n{self.generate_reconciliation_report()}"
            if self.errors:
                success_msg += self.generate_error_report(output_path)

            return success_msg

        except Exception as e:
            self.logger.error(f"Critical error: {e}", exc_info=True)
            raise
