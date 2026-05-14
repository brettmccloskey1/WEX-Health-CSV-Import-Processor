import pandas as pd
import logging
from typing import List, Dict, Any
from base_processor import BaseProcessor
import transformers
import validators


class NPMProcessor(BaseProcessor):
    """
    Handles NPM File processing.
    Follows a flat, line-by-line structure.
    """

    def validate_all_rows(self, df: pd.DataFrame) -> bool:
        """
        Core NPM Processing logic. 
        Loops through each row, validates it, and builds output rows.
        """
        self.logger.info(
            "Starting NPM row-by-row validation and processing...")

        # 1. Add the [VERSION] row first
        self.output_rows.append(["[VERSION]", "1"])

        # 2. PRE-LOOP SETUP (Dependent filter)
        dep_col = self.config.get("dependent_column")
        dep_vals = set(str(v).upper()
                       for v in self.config.get("dependent_values", []))

        if dep_col:
            self.logger.info(
                f"Dependent filter active on column '{dep_col}' for values: {dep_vals}")

        # 3. Pre-Loop setup (Duplicate SSN Check)
        # Get counts of every SSN to find duplicates fast
        if 'SSN' in df.columns:
            ssn_counts = df['SSN'].value_counts()
            duplicate_ssns = set(ssn_counts[ssn_counts > 1].index)
            self.stats["duplicates_found"] = len(duplicate_ssns)

            if duplicate_ssns:
                self.logger.error(
                    f"Found {len(duplicate_ssns)} SSNs with duplicates")
                dup_rows = df[df['SSN'].isin(duplicate_ssns)]
                for index, row in dup_rows.iterrows():
                    self.add_error(
                        index + 2, "SSN", f"Duplicate SSN: {row['SSN']}", "ERROR", row_data=row)
        else:
            duplicate_ssns = set()

        # 4. Loop through every row
        for index, row in df.iterrows():

            # --- Filter: Skip Dependents ---
            if dep_col and pd.notna(row.get(dep_col)):
                row_value = str(row.get(dep_col)).upper()
                if row_value in dep_vals:
                    self.logger.info(
                        f"Skipping row {index}: Is a dependent ('{row.get(dep_col)}').")
                    self.stats["skipped_dependents"] += 1
                    continue

            has_error = False

            # --- 5. Pre-Mapping Validation ---
            # Determine required fields based on whether we are splitting names or not
            mappings = self.config.get("mappings", {})
            split_rule = self.config.get("name_split_rule")

            if split_rule:
                # Find which input column maps to "FullName"
                full_name_input_col = None
                for out_key, in_key in mappings.items():
                    if out_key == "FullName":
                        full_name_input_col = in_key
                        break

                if full_name_input_col:
                    required_fields = ["SSN", full_name_input_col, "HireDate"]
                else:
                    required_fields = ["SSN", "HireDate"]
            else:
                # Normal Mode: Check for separate first/last
                required_internal_keys = [
                    "SSN", "FirstName", "LastName", "HireDate"]
                # Map internal keys to actual CSV column names
                required_fields = [mappings.get(key, key)
                                   for key in required_internal_keys]

            # Check REQUIRED fields
            for field in required_fields:
                if pd.isna(row.get(field)):
                    self.add_error(
                        index + 2, field, "Missing required field", "ERROR", row_data=row)
                    has_error = True

            # Check OPTIONAL fields (Example: Sex)
            sex = row.get("Sex")
            if pd.notna(sex):
                valid_sexes = self.config.get(
                    "valid_values", {}).get("Sex", ["M", "F", "U"])
                # --- NEW: Use external validator ---
                if not validators.validate_field_values(sex, valid_sexes):
                    self.add_error(
                        index + 2, "Sex", f"Invalid value: {sex}. Must be {valid_sexes}", "WARNING", row_data=row)

            # Check if SSN is a known duplicate
            if row.get('SSN') in duplicate_ssns:
                has_error = True

            # --- 6. Mapping and Processing ---
            if not has_error:
                try:
                    # Map data
                    mapped_data = self.map_input_to_output(row, index)

                    # Post Mapping Validation
                    if not mapped_data.get("FirstName") or not mapped_data.get("LastName"):
                        self.add_error(
                            index + 2, "Name", "Name is missing after processing.", "ERROR", row_data=row)
                        has_error = True

                    if not mapped_data.get("SSN") or "INVALID" in str(mapped_data.get("SSN")):
                        self.add_error(
                            index + 2, "SSN", "SSN is invalid after processing.", "ERROR", row_data=row)
                        has_error = True

                    if "INVALID_DATE" in str(mapped_data.get("HireDate")):
                        self.add_error(
                            index + 2, "HireDate", "HireDate is invalid.", "ERROR", row_data=row)
                        has_error = True

                    if not has_error:
                        final_row_list = self.build_npm_row(mapped_data)
                        self.output_rows.append(final_row_list)

                except Exception as e:
                    self.add_error(
                        index + 2, "Processing", f"Failed to map row: {e}", "ERROR", row_data=row)
                    has_error = True

            if has_error:
                self.stats["failed"] += 1

        return all(e["severity"] != "ERROR" for e in self.errors)

    def map_input_to_output(self, input_row: pd.Series, row_index: int) -> Dict:
        """Converts row to dictionary based on rules."""
        output_dict = {}

        # 1. Fixed values
        for key, value in self.config.get("fixed_values", {}).items():
            output_dict[key] = value

        # 2. Direct mappings
        for out_key, in_key in self.config.get("mappings", {}).items():
            output_dict[out_key] = input_row.get(in_key)

        # 3. Name Split Rule
        split_rule = self.config.get("name_split_rule")
        if split_rule:
            full_name_str = str(output_dict.get("FullName", "")).strip()
            first, last = "", ""

            if full_name_str:
                if split_rule == "L, F":
                    parts = full_name_str.split(',', 1)
                    if len(parts) == 2:
                        last, first = parts[0].strip(), parts[1].strip()
                elif split_rule == "F L":
                    parts = full_name_str.split()
                    if len(parts) >= 2:
                        first, last = parts[0], parts[-1]
                elif split_rule == "L F":
                    parts = full_name_str.split()
                    if len(parts) >= 2:
                        last, first = parts[0], parts[-1]

            # --- NEW: Use External Transformer ---
            output_dict["FirstName"] = transformers.capitalize_properly(first)
            output_dict["LastName"] = transformers.capitalize_properly(last)
        else:
            # Just clean existing fields
            output_dict["FirstName"] = transformers.capitalize_properly(
                output_dict.get("FirstName"))
            output_dict["LastName"] = transformers.capitalize_properly(
                output_dict.get("LastName"))

        # 4. Dynamic Transformations (Config driven)
        for output_key, rules in self.config.get("transformations", {}).items():
            source_column = rules.get("source_column")
            function_name = rules.get("function")
            input_value = input_row.get(source_column)

            # --- NEW: Route to External Transformers ---
            if function_name == "get_first_character":
                output_dict[output_key] = transformers.get_first_character(
                    input_value)

            elif function_name == "format_ssn":
                output_dict[output_key] = transformers.format_ssn(input_value)

            elif function_name == "standardize_dates":
                output_dict[output_key] = transformers.standardize_dates(
                    input_value)

            elif function_name == "capitalize_properly":
                field_type = rules.get("field_type", "name")
                output_dict[output_key] = transformers.capitalize_properly(
                    input_value, field_type)

        return output_dict

    def build_npm_row(self, mapped_data: Dict) -> List:
        """Builds the final list for the CSV row."""
        return [
            "[NPM]",
            mapped_data.get("SSN", ""),
            "",
            mapped_data.get("ClientName", ""),
            mapped_data.get("ClientDivisionName", ""),
            mapped_data.get("FirstName", ""),
            mapped_data.get("MiddleInitial", ""),
            mapped_data.get("LastName", ""),
            "",
            mapped_data.get("Email", ""),
            mapped_data.get("Phone", ""),
            "",
            mapped_data.get("Address1", ""),
            mapped_data.get("Address2", ""),
            mapped_data.get("City", ""),
            mapped_data.get("StateOrProvince", ""),
            mapped_data.get("PostalCode", ""),
            "",
            mapped_data.get("Sex", ""),
            "FALSE",
            "FALSE",
            "TRUE",
            mapped_data.get("HireDate", ""),
            mapped_data.get("DefaultLetterLanguage", "")
        ]
