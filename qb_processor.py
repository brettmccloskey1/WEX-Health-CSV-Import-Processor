import pandas as pd
import logging
from typing import List, Dict, Any, Set
from datetime import datetime
from dateutil.relativedelta import relativedelta
from base_processor import BaseProcessor
import transformers
import validators


class QBProcessor(BaseProcessor):
    """
    Handles QB file processing.
    Hierarchical: Groups QBs with their dependents.
    """

    def __init__(self, config_data: Dict):
        """Initializes the QB Processor."""
        super().__init__(config_data)

        # QB Specific Attributes
        self.qb_groups: Dict[str, Dict] = {}

        # Get dependent events from config
        self.dependent_events = set(
            self.config.get("logic_rules", {}).get("dependent_events", [])
        )

    def preprocess_raw_input(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Override BaseProcessor hook.
        Handles single-row-to-multi-row conversion and forward filling
        BEFORE validation and processing happens.
        """
        # 1. Convert single row format if needed
        df = self.convert_single_row_to_multi_row(df)

        # 2. Forward fill blanks (common in QB files)
        df = self.forward_fill_blanks(df)

        return df

    def convert_single_row_to_multi_row(self, df: pd.DataFrame) -> pd.DataFrame:
        """Converts single-row family format to multi-row format."""
        if self.config.get("input_format") != "single_row":
            return df

        self.logger.info("Converting single-row format to multi-row format...")
        new_rows = []
        dep_cols_config = self.config.get("single_row_dependent_columns", {})

        for _, row in df.iterrows():
            # Create QB Row
            qb_row = {
                "SSN": row.get("EmpSSN"),
                "FirstName": row.get("EmpFirstName"),
                "LastName": row.get("EmpLastName"),
                "Relationship": "Employee",
                "PlanName": row.get("Plan"),
                "CoverageLevel": row.get("Coverage"),
                "EventType": row.get("EventType"),
                "EventDate": row.get("EventDate"),
                "Address1": row.get("Address1"),
                "City": row.get("City"),
                "State": row.get("State"),
                "Zip": row.get("Zip")
            }
            new_rows.append(qb_row)

            # Create dependent rows
            for dep_num, dep_field_map in dep_cols_config.items():
                # Logic to extract dependent SSN based on config type
                if isinstance(dep_field_map, dict):
                    dep_ssn = row.get(dep_field_map.get("ssn"))
                else:
                    dep_ssn = row.get(dep_field_map[0])

                if pd.notna(dep_ssn):
                    if isinstance(dep_field_map, dict):
                        dep_row = {
                            "SSN": dep_ssn,
                            "FirstName": row.get(dep_field_map.get("first_name")),
                            "LastName": row.get(dep_field_map.get("last_name")),
                            "Relationship": row.get(dep_field_map.get("relationship"), "Dependent"),
                            "PlanName": row.get(dep_field_map.get("plan"), row.get("Plan")),
                            "CoverageLevel": row.get(dep_field_map.get("coverage"), row.get("Coverage")),
                            "EventType": row.get("EventType"),
                            "EventDate": row.get("EventDate"),
                            "Address1": row.get("Address1"),
                            "City": row.get("City"),
                            "State": row.get("State"),
                            "Zip": row.get("Zip")
                        }
                    else:
                        # Simple list config
                        dep_row = {
                            "SSN": dep_ssn,
                            "FirstName": row.get(dep_field_map[1]) if len(dep_field_map) > 1 else "",
                            "LastName": row.get(dep_field_map[2]) if len(dep_field_map) > 2 else "",
                            "Relationship": row.get(dep_field_map[3], "Dependent") if len(dep_field_map) > 3 else "Dependent",
                            "PlanName": row.get("Plan"),
                            "CoverageLevel": row.get("Coverage"),
                            "EventType": row.get("EventType"),
                            "EventDate": row.get("EventDate")
                        }
                    new_rows.append(dep_row)

        converted_df = pd.DataFrame(new_rows)
        self.logger.info(
            f"Converted {len(df)} single-row records to {len(converted_df)} multi-row records")
        return converted_df

    def forward_fill_blanks(self, df: pd.DataFrame) -> pd.DataFrame:
        """Forward fills SSN, Name, and other QB identifiers within groups."""
        self.logger.info("Forward-filling blank cells...")
        fill_columns = self.config.get("forward_fill_columns", [])
        fill_columns = [col for col in fill_columns if col in df.columns]

        grouping_key_col = self.config.get("grouping_key_column")

        if not grouping_key_col or grouping_key_col not in df.columns:
            self.logger.warning(
                "No 'grouping_key_column' in config for forward-fill.")
            return df

        # Apply ffill and bfill within each group
        df[fill_columns] = df.groupby(grouping_key_col)[fill_columns].transform(
            lambda x: x.ffill().bfill()
        )
        return df

    def standardize_row_keys(self, row_dict: Dict) -> Dict:
        """Converts INPUT column names to OUTPUT field names."""
        standardized = {}
        column_mappings = self.config.get("column_mappings", {})

        # Reverse mapping: {input_col: [output_field1, ...]}
        reverse_mapping = {}
        for output_field, input_col in column_mappings.items():
            if input_col not in reverse_mapping:
                reverse_mapping[input_col] = []
            reverse_mapping[input_col].append(output_field)

        for input_col, value in row_dict.items():
            if input_col in reverse_mapping:
                for output_field in reverse_mapping[input_col]:
                    standardized[output_field] = value
            else:
                standardized[input_col] = value
        return standardized

    def validate_all_rows(self, df: pd.DataFrame) -> bool:
        """Main conductor for QB process."""
        self.logger.info("Starting QB Validation and Processing...")

        # 1. Preliminary validation
        valid_rows_mask = pd.Series(True, index=self.input_df.index)

        required_output_fields = ["SSN", "Relationship"]
        grouping_key_col = self.config.get("grouping_key_column")

        if not grouping_key_col:
            raise ValueError("Config is missing 'grouping_key_column'")

        # Validate Grouping Key presence
        for index, row in self.input_df.iterrows():
            if pd.isna(row.get(grouping_key_col)):
                self.add_error(index + 2, grouping_key_col,
                               "Missing grouping key", "ERROR", row_data=row)
                valid_rows_mask[index] = False

        # Validate Required Fields
        required_input_fields = [self.get_input_column_name(
            f) for f in required_output_fields]

        for index, row in self.input_df.iterrows():
            for i, input_field in enumerate(required_input_fields):
                if pd.isna(row.get(input_field)):
                    output_field = required_output_fields[i]
                    self.add_error(
                        index + 2, output_field, f"Missing required field", "ERROR", row_data=row)
                    valid_rows_mask[index] = False

            # Date Format Check using Transformer
            event_date_col = self.get_input_column_name("EventDate")
            date_val = transformers.standardize_dates(row.get(event_date_col))
            if "INVALID_DATE" in date_val:
                self.add_error(
                    index + 2, "EventDate", f"Invalid date: {row.get(event_date_col)}", "ERROR", row_data=row)
                valid_rows_mask[index] = False

        valid_df = self.input_df[valid_rows_mask].copy()
        if valid_df.empty:
            self.logger.error("No valid rows found.")
            return False

        # 2. Sort into File Cabinet
        self.identify_qbs_and_dependents(valid_df)

        # 3. Add Version
        self.output_rows.append(["[VERSION]", "1.2"])

        # 4. Loop through groups
        self.logger.info(f"Processing {len(self.qb_groups)} QB groups...")
        for ssn, group in self.qb_groups.items():
            if not group["qb_data"]:
                continue

            # Build rows
            self.output_rows.append(self.build_qb_row(group["qb_data"]))
            self.output_rows.append(self.build_qbevent_row(
                group["event_data"], group["qb_data"]))

            for plan_data in group["plans"]:
                if self.is_fsa_plan(plan_data.get("PlanName")):
                    fsa_rows = self.build_qbplan_fsa_rows(
                        plan_data, group["qb_data"])
                    self.output_rows.extend(fsa_rows)
                else:
                    self.output_rows.append(
                        self.build_qbplan_row(plan_data, group["qb_data"]))

            # Calculate QB Plan Start Date for dependents
            qb_data = group["qb_data"]
            qb_plan_start_date = self.calculate_date("plan_start_date", {
                "term_date": qb_data.get("TerminationDate"),
                "event_date": qb_data.get("EventDate"),
                "hire_date": qb_data.get("HireDate")
            })

            for dep_data in group["dependents"]:
                self.validate_dependent_has_qb_plan(dep_data, group["plans"])
                self.output_rows.append(self.build_qb_dependent_row(dep_data))

                for plan_data in dep_data["plans"]:
                    self.output_rows.append(
                        self.build_qbdependentplan_row(
                            plan_data, qb_plan_start_date)
                    )

        # Update Stats
        self.stats["qb_count"] = len(self.qb_groups)
        self.stats["dependent_count"] = sum(
            len(g["dependents"]) for g in self.qb_groups.values())
        self.stats["plan_count"] = sum(len(g["plans"])
                                       for g in self.qb_groups.values())
        self.stats["fsa_count"] = sum(1 for g in self.qb_groups.values(
        ) for p in g["plans"] if self.is_fsa_plan(p.get("PlanName")))

        return all(e["severity"] != "ERROR" for e in self.errors)

    def identify_qbs_and_dependents(self, valid_df: pd.DataFrame):
        """Reads validated DataFrame and populates self.qb_groups."""
        self.logger.info("Sorting validated rows into QB groups...")

        qb_id_col = self.config.get("qb_identification_column")
        qb_id_val = self.config.get("qb_identification_value")
        grouping_key_col = self.config.get("grouping_key_column")
        dep_ssn_col = self.config.get("dependent_ssn_column")
        dep_id_col = self.config.get("dependent_id_column")

        first_name_col = self.get_input_column_name("FirstName")
        last_name_col = self.get_input_column_name("LastName")
        hire_date_col = self.get_input_column_name("HireDate")
        event_type_col = self.get_input_column_name("EventType")
        plan_name_col = self.get_input_column_name("PlanName")
        ssn_col = self.get_input_column_name("SSN")

        # Group by Employee SSN
        grouped_by_employee = valid_df.groupby(grouping_key_col)

        for emp_ssn, group_df in grouped_by_employee:
            # Identify QB vs Dependent rows
            if qb_id_val is None:
                qb_rows = group_df[group_df[ssn_col] == emp_ssn].copy()
                dep_rows = group_df[group_df[ssn_col] != emp_ssn].copy()
            else:
                qb_rows = group_df[group_df[qb_id_col] == qb_id_val].copy()
                dep_rows = group_df[group_df[qb_id_col] != qb_id_val].copy()

            # Store original QB info
            original_qb_name = ""
            original_qb_hire_date = ""
            if not qb_rows.empty:
                first_name = qb_rows.iloc[0].get(first_name_col, "")
                last_name = qb_rows.iloc[0].get(last_name_col, "")
                original_qb_name = f"{first_name} {last_name}".strip()
                original_qb_hire_date = qb_rows.iloc[0].get(hire_date_col, "")

            # Promotion Logic
            promoted_rows_df = pd.DataFrame()
            actual_dep_rows_df = pd.DataFrame()

            if not dep_rows.empty:
                translated_events = dep_rows[event_type_col].apply(
                    lambda x: self.translate_value(x, "event_translations")
                )
                promotable_mask = translated_events.isin(self.dependent_events)
                promoted_rows_df = dep_rows[promotable_mask].copy()
                actual_dep_rows_df = dep_rows[~promotable_mask].copy()

            # Process Standard QB
            if not qb_rows.empty:
                qb_main_row = self.standardize_row_keys(
                    qb_rows.iloc[0].to_dict())

                group_data = {
                    "qb_data": qb_main_row,
                    "event_data": qb_main_row,
                    "plans": [],
                    "dependents": [],
                    "rows": group_df
                }

                unique_qb_plans = qb_rows.drop_duplicates(
                    subset=[plan_name_col])
                for _, plan_row in unique_qb_plans.iterrows():
                    group_data["plans"].append(
                        self.standardize_row_keys(plan_row.to_dict()))

                # Process non-promoted dependents
                if not actual_dep_rows_df.empty:
                    grouped_deps = actual_dep_rows_df.groupby(dep_id_col)
                    for dep_id, dep_group_df in grouped_deps:
                        dep_main_row = self.standardize_row_keys(
                            dep_group_df.iloc[0].to_dict())
                        dep_plans = []
                        for _, dep_plan_row in dep_group_df.iterrows():
                            dep_plans.append(self.standardize_row_keys(
                                dep_plan_row.to_dict()))

                        group_data["dependents"].append({
                            "dependent_data": dep_main_row,
                            "plans": dep_plans
                        })

                self.qb_groups[emp_ssn] = group_data

            # Process Promoted Dependents
            if not promoted_rows_df.empty:
                promoted_groups = promoted_rows_df.groupby(dep_ssn_col)
                for promoted_ssn, promoted_group_df in promoted_groups:
                    promoted_qb_row = self.standardize_row_keys(
                        promoted_group_df.iloc[0].to_dict())
                    promoted_qb_row["EmployeeSSN"] = emp_ssn

                    if original_qb_name:
                        promoted_qb_row["EmployeeName"] = original_qb_name
                    else:
                        promoted_qb_row["EmployeeName"] = promoted_qb_row.get(
                            'LastName', 'Unknown')

                    if not promoted_qb_row.get("HireDate") and original_qb_hire_date:
                        promoted_qb_row["HireDate"] = original_qb_hire_date

                    promoted_group_data = {
                        "qb_data": promoted_qb_row,
                        "event_data": promoted_qb_row,
                        "plans": [],
                        "dependents": [],
                        "rows": promoted_group_df
                    }

                    unique_promoted_plans = promoted_group_df.drop_duplicates(subset=[
                                                                              plan_name_col])
                    for _, plan_row in unique_promoted_plans.iterrows():
                        promoted_group_data["plans"].append(
                            self.standardize_row_keys(plan_row.to_dict()))

                    self.qb_groups[promoted_ssn] = promoted_group_data

            # Orphan Detection
            if qb_rows.empty and promoted_rows_df.empty and not actual_dep_rows_df.empty:
                self.logger.warning(f"Orphaned dependents found for {emp_ssn}")
                for index, orphan_row in actual_dep_rows_df.iterrows():
                    dep_name = f"{orphan_row.get(first_name_col, '')} {orphan_row.get(last_name_col, '')}"
                    self.add_error(
                        index+2, "Relationship", f"Orphaned dependent '{dep_name}'", "ERROR", row_data=orphan_row)

    def build_qb_row(self, qb_data: Dict) -> List:
        """Builds [QB] row."""
        return [
            "[QB]",
            self.config.get("fixed_values", {}).get("ClientName", ""),
            self.config.get("fixed_values", {}).get("ClientDivisionName", ""),
            "",
            transformers.capitalize_properly(qb_data.get("FirstName", "")),
            transformers.get_first_character(qb_data.get("MiddleName", "")),
            transformers.capitalize_properly(qb_data.get("LastName", "")),
            transformers.format_ssn(qb_data.get("SSN", "")),
            qb_data.get("IndividualID", ""),
            qb_data.get("Email", ""),
            qb_data.get("Phone", ""),
            qb_data.get("Phone2", ""),
            qb_data.get("Address1", ""),
            qb_data.get("Address2", ""),
            qb_data.get("City", ""),
            transformers.capitalize_properly(
                qb_data.get("State", ""), "state"),
            qb_data.get("Zip", ""),
            "",
            "TRUE",
            qb_data.get("SecondaryAddress1", ""),
            qb_data.get("SecondaryAddress2", ""),
            qb_data.get("SecondaryCity", ""),
            transformers.capitalize_properly(
                qb_data.get("SecondaryState", ""), "state"),
            qb_data.get("SecondaryZip", ""),
            "",
            qb_data.get("Sex", ""),
            transformers.standardize_dates(qb_data.get("DOB", "")),
            "UNKNOWN", "UNKNOWN", "UNKNOWN", "",
            "COUPONBOOK", "", "TRUE"
        ]

    def build_qbevent_row(self, event_data: Dict, qb_data: Dict) -> List:
        """Builds [QBEVENT] row."""
        event_type_raw = event_data.get("EventType", "")
        event_type = self.translate_value(event_type_raw, "event_translations")
        event_date = transformers.standardize_dates(
            event_data.get("EventDate", ""))

        is_dependent_event = event_type in self.dependent_events

        if is_dependent_event:
            if "INELIGIBLE" in event_type.upper():
                enroll_date = self.calculate_date("ineligible_dependent_enrollment_date", {
                    "hire_date": qb_data.get("HireDate"),
                    "dob": event_data.get("DOB")
                })
            else:
                enroll_date = self.calculate_date("other_dependent_enrollment_date", {
                    "hire_date": qb_data.get("HireDate"),
                    "termination_date": event_data.get("TerminationDate")
                })
        else:
            enroll_date = self.calculate_date("hire_date_or_jan_first_previous_year", {
                "hire_date": qb_data.get("HireDate")
            })

        return [
            "[QBEVENT]", event_type, event_date, enroll_date,
            event_data.get("EmployeeSSN", ""),
            event_data.get("EmployeeName", "")
        ]

    def build_qbplan_row(self, plan_data: Dict, qb_data: Dict) -> List:
        """Builds [QBPLAN] row."""
        plan_name = self.translate_value(
            plan_data.get("PlanName", ""), "plan_translations")
        qb_event_type = self.translate_value(
            qb_data.get("EventType"), "event_translations")

        if qb_event_type == "INELIGIBLEDEPENDENT":
            coverage = "EE"
        else:
            coverage = self.translate_value(plan_data.get(
                "CoverageLevel", ""), "coverage_translations")

        start_date = self.calculate_date("plan_start_date", {
            "term_date": qb_data.get("TerminationDate"),
            "event_date": qb_data.get("EventDate"),
            "hire_date": qb_data.get("HireDate")
        })

        return ["[QBPLAN]", plan_name, start_date, "", coverage] + [""] * 9 + ["FALSE"]

    def build_qbplan_fsa_rows(self, plan_data: Dict, qb_data: Dict) -> List[List]:
        """Builds FSA specific rows."""
        plan_name = self.translate_value(
            plan_data.get("PlanName", ""), "plan_translations")
        coverage = "EE"
        rate_col = self.config.get("fsa_rate_column", "MonthlyPremium")
        monthly_rate = plan_data.get(rate_col, "0.00")

        return [
            ["[QBPLANINITIAL]", plan_name, coverage],
            ["[QBPLANMEMBERSPECIFICRATEINITIAL]", plan_name, monthly_rate]
        ]

    def build_qb_dependent_row(self, dep_data: Dict) -> List:
        """Builds [QBDEPENDENT] row."""
        dep_info = dep_data["dependent_data"]
        relationship = self.translate_value(dep_info.get(
            "Relationship", ""), "pqb_relationship_mapping")

        has_alt_address = any(pd.notna(dep_info.get(col))
                              for col in self.config.get("dependent_address_columns", []))

        row = [
            "[QBDEPENDENT]",
            transformers.format_ssn(dep_info.get("SSN", "")),
            relationship, "",
            transformers.capitalize_properly(dep_info.get("FirstName", "")),
            transformers.get_first_character(dep_info.get("MiddleName", "")),
            transformers.capitalize_properly(dep_info.get("LastName", "")),
            dep_info.get("Email", ""),
            dep_info.get("Phone", ""),
            dep_info.get("Phone2", ""),
            "FALSE" if has_alt_address else "TRUE",
        ]

        if has_alt_address:
            row.extend([
                dep_info.get("Dependent Alternate Address 1", ""),
                dep_info.get("Dependent Alternate Address 2", ""),
                dep_info.get("Dependent Alternate City", ""),
                transformers.capitalize_properly(dep_info.get(
                    "Dependent Alternate State", ""), "state"),
                dep_info.get("Dependent Alternate Zip", ""),
                ""
            ])
        else:
            row.extend([""] * 6)

        row.extend([
            transformers.standardize_dates(dep_info.get("EnrollmentDate", "")),
            dep_info.get("Sex", ""),
            transformers.standardize_dates(dep_info.get("DOB", "")),
            "FALSE",
            dep_info.get("IsDisabledDependent", "FALSE")
        ])
        return row

    def build_qbdependentplan_row(self, plan_data: Dict, qb_plan_start_date: str) -> List[str]:
        """Builds [QBDEPENDENTPLAN] row."""
        plan_name = self.translate_value(
            plan_data.get("PlanName", ""), "plan_translations")
        return ["[QBDEPENDENTPLAN]", plan_name, qb_plan_start_date]

    def calculate_date(self, rule_name: str, reference_dates: Dict) -> str:
        """Applies date calculation rules using transformers."""
        try:
            # Standardize inputs using transformer
            term_date_str = transformers.standardize_dates(
                reference_dates.get("term_date"))
            dob_str = transformers.standardize_dates(
                reference_dates.get("dob"))
            hire_date_str = transformers.standardize_dates(
                reference_dates.get("hire_date"))

            if rule_name == "first_day_following_month":
                if not term_date_str:
                    raise ValueError("term_date missing")
                term_date = pd.to_datetime(term_date_str)
                new_date = term_date + relativedelta(months=1)
                return new_date.strftime('%m/01/%Y')

            elif rule_name == "first_day_month_after_dob_current_year":
                if not dob_str:
                    raise ValueError("dob missing")
                dob = pd.to_datetime(dob_str)
                current_year = datetime.now().year
                dob_this_year = dob.replace(year=current_year)
                next_month = dob_this_year + relativedelta(months=1)
                return f"{next_month.month:02d}/01/{next_month.year}"

            elif rule_name == "dob_current_year":
                if not dob_str:
                    raise ValueError("dob missing")
                dob = pd.to_datetime(dob_str)
                return f"{dob.month:02d}/{dob.day:02d}/{datetime.now().year}"

            elif rule_name == "jan_first_previous_year":
                return f"01/01/{datetime.now().year - 1}"

            elif rule_name == "hire_date_or_jan_first_previous_year":
                return hire_date_str if hire_date_str else f"01/01/{datetime.now().year - 1}"

            elif rule_name == "termination_date":
                return term_date_str

            # Recursive check for standard/mapped rules
            elif rule_name == "standard_start_date" or rule_name == "plan_start_date":
                date_rules = self.config.get(
                    "logic_rules", {}).get("date_calculations", {})
                actual_rule = date_rules.get(
                    "standard_start_date", "first_day_following_month")
                return self.calculate_date(actual_rule, reference_dates)

            elif rule_name in self.config.get("logic_rules", {}).get("date_calculations", {}):
                actual_rule = self.config.get("logic_rules", {}).get(
                    "date_calculations", {})[rule_name]
                return self.calculate_date(actual_rule, reference_dates)

            else:
                # Fallback
                event_date_str = transformers.standardize_dates(
                    reference_dates.get("event") or reference_dates.get("event_date"))
                return event_date_str if event_date_str else "INVALID_DATE"

        except Exception as e:
            self.logger.warning(
                f"Date calculation failed for {rule_name}: {e}")
            return "INVALID_DATE"

    def translate_value(self, value: str, translation_type: str) -> str:
        """Config-based translation."""
        if pd.isna(value):
            return ""
        translation_map = self.config.get(
            "translations", {}).get(translation_type, {})
        cleaned_value = str(value).strip()

        for key, translated_val in translation_map.items():
            if str(key).strip().upper() == cleaned_value.upper():
                return translated_val

        if cleaned_value:
            self.logger.warning(
                f"No translation for '{cleaned_value}' in {translation_type}")
        return value

    def is_fsa_plan(self, plan_name: str) -> bool:
        """Checks if plan is FSA."""
        if not plan_name:
            return False
        fsa_keywords = [str(k).upper()
                        for k in self.config.get("fsa_plan_keywords", [])]
        return any(keyword in plan_name.upper() for keyword in fsa_keywords)

    def validate_dependent_has_qb_plan(self, dependent: Dict, qb_plans: List) -> bool:
        """Ensures dependent plans match QB plans."""
        qb_plan_names = {
            self.translate_value(plan.get("PlanName"), "plan_translations")
            for plan in qb_plans
        }
        is_valid = True
        for dep_plan in dependent.get("plans", []):
            dep_plan_name = self.translate_value(
                dep_plan.get("PlanName"), "plan_translations")
            if dep_plan_name not in qb_plan_names:
                self.add_error(
                    -1, "PlanName",
                    f"Dependent {dependent['dependent_data'].get('SSN')} has plan '{dep_plan_name}' which QB does not have.",
                    "ERROR", row_data=dependent["dependent_data"]
                )
                is_valid = False
        return is_valid
