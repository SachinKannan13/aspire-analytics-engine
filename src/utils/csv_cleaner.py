"""
Intelligent CSV Cleaning Agent - Automatically fixes any CSV data issues
"""
import pandas as pd
import re
from typing import Dict, List, Tuple, Any
from src.utils.logger import get_logger

logger = get_logger(__name__)


class CSVCleaner:
    """
    Intelligent CSV cleaning agent that automatically detects and fixes:
    - Column name issues (spaces, special chars, duplicates)
    - Encoding problems
    - Data type inconsistencies
    - Missing values
    - Corrupted data
    - Formatting issues
    """

    def __init__(self):
        self.fixes_applied = []

    def clean_csv(self, df: pd.DataFrame) -> Tuple[pd.DataFrame, List[str]]:
        """
        Automatically clean and fix CSV data.

        Returns:
            (cleaned_df, list_of_fixes_applied)
        """
        self.fixes_applied = []
        df_clean = df.copy()

        # 1. Fix column names
        df_clean = self._fix_column_names(df_clean)

        # 2. Handle duplicates
        df_clean = self._handle_duplicate_rows(df_clean)

        # 3. Fix encoding issues
        df_clean = self._fix_encoding_issues(df_clean)

        # 4. Auto-detect and fix data types
        df_clean = self._auto_fix_data_types(df_clean)

        # 5. Handle missing values intelligently
        df_clean = self._handle_missing_values(df_clean)

        # 6. Remove corrupted rows
        df_clean = self._remove_corrupted_rows(df_clean)

        # 7. Normalize text data
        df_clean = self._normalize_text_columns(df_clean)

        logger.info("csv_cleaning_complete", fixes_count=len(self.fixes_applied))

        return df_clean, self.fixes_applied

    def _fix_column_names(self, df: pd.DataFrame) -> pd.DataFrame:
        """Fix all column name issues"""
        df_clean = df.copy()
        original_cols = df_clean.columns.tolist()

        # 1. Strip whitespace
        df_clean.columns = df_clean.columns.str.strip()

        # 2. Replace special characters with underscores
        df_clean.columns = df_clean.columns.str.replace(r'[^a-zA-Z0-9_\s]', '_', regex=True)

        # 3. Replace multiple spaces with single underscore
        df_clean.columns = df_clean.columns.str.replace(r'\s+', '_', regex=True)

        # 4. Remove leading/trailing underscores
        df_clean.columns = df_clean.columns.str.strip('_')

        # 5. Handle duplicate column names
        new_cols = []
        seen = {}
        for col in df_clean.columns:
            if col in seen:
                seen[col] += 1
                new_col = f"{col}_{seen[col]}"
                new_cols.append(new_col)
                self.fixes_applied.append(f"Renamed duplicate column '{col}' to '{new_col}'")
            else:
                seen[col] = 0
                new_cols.append(col)

        df_clean.columns = new_cols

        # Log changes
        if list(df_clean.columns) != original_cols:
            self.fixes_applied.append(f"Fixed {len(original_cols)} column names")
            logger.info("column_names_fixed", original=original_cols[:5], fixed=list(df_clean.columns)[:5])

        return df_clean

    def _handle_duplicate_rows(self, df: pd.DataFrame) -> pd.DataFrame:
        """Remove duplicate rows"""
        original_count = len(df)
        df_clean = df.drop_duplicates()
        removed = original_count - len(df_clean)

        if removed > 0:
            self.fixes_applied.append(f"Removed {removed} duplicate rows")
            logger.info("duplicates_removed", count=removed)

        return df_clean

    def _fix_encoding_issues(self, df: pd.DataFrame) -> pd.DataFrame:
        """Fix encoding issues in text columns"""
        df_clean = df.copy()

        for col in df_clean.select_dtypes(include=['object']).columns:
            try:
                # Fix common encoding issues
                df_clean[col] = df_clean[col].apply(
                    lambda x: x.encode('latin1').decode('utf-8') if isinstance(x, str) else x
                )
            except:
                # If encoding fix fails, just continue
                pass

        return df_clean

    def _auto_fix_data_types(self, df: pd.DataFrame) -> pd.DataFrame:
        """Automatically detect and fix data types"""
        df_clean = df.copy()

        def _looks_like_identifier_column(col_name: str) -> bool:
            name = str(col_name).lower()
            explicit = {
                "employee_code", "employee_id", "emp_code", "emp_id",
                "response_id", "email_id", "user_id", "person_id", "id"
            }
            if name in explicit:
                return True
            return name.endswith("_id") or name.endswith("_code")

        def _looks_like_date_column(col_name: str, series: pd.Series) -> bool:
            """Heuristic: only try datetime parsing on date-like columns/values to avoid noisy warnings."""
            name = str(col_name).lower()
            if any(k in name for k in ["date", "dob", "doj", "joined", "joining", "hire", "hired", "birth", "timestamp", "time"]):
                return True

            sample = series.dropna().astype(str).head(50)
            if len(sample) == 0:
                return False

            # Common date patterns like 2024-01-31, 31/01/2024, 01-31-2024
            patterns = [
                r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}$",
                r"^\d{1,2}[-/]\d{1,2}[-/]\d{2,4}$",
                r"^\d{1,2}\s+[A-Za-z]{3,9}\s+\d{2,4}$",
                r"^[A-Za-z]{3,9}\s+\d{1,2},\s*\d{4}$",
            ]
            match_count = 0
            for v in sample:
                v = v.strip()
                if not v:
                    continue
                if any(re.match(p, v) for p in patterns):
                    match_count += 1

            # If a meaningful chunk looks like dates, treat as date-like
            return match_count / max(len(sample), 1) >= 0.6

        for col in df_clean.columns:
            if df_clean[col].dtype == 'object':
                # Try to infer best data type

                # Check if it's a percentage
                sample = df_clean[col].dropna().astype(str).head(50)
                if len(sample) > 0:
                    if sample.str.contains('%').sum() > len(sample) * 0.5:
                        # Convert percentage to numeric
                        df_clean[col] = df_clean[col].astype(str).str.rstrip('%').apply(
                            lambda x: pd.to_numeric(x, errors='coerce') if x != 'nan' else None
                        )
                        self.fixes_applied.append(f"Converted '{col}' from percentage to numeric")
                        continue

                # Try numeric conversion
                if _looks_like_identifier_column(col):
                    continue

                converted = pd.to_numeric(df_clean[col], errors='coerce')
                non_null_original = df_clean[col].notna().sum()
                non_null_converted = converted.notna().sum()

                if non_null_original > 0:
                    conversion_rate = non_null_converted / non_null_original
                    if conversion_rate >= 0.8:  # 80% successfully converted
                        df_clean[col] = converted
                        self.fixes_applied.append(f"Converted '{col}' to numeric")
                        continue

                # Try datetime conversion
                try:
                    # Only attempt datetime parsing for date-like columns to avoid noisy warnings.
                    if not _looks_like_date_column(col, df_clean[col]):
                        continue

                    converted_dt = pd.to_datetime(df_clean[col], errors='coerce')
                    non_null_dt = converted_dt.notna().sum()
                    if non_null_dt / non_null_original >= 0.8:
                        df_clean[col] = converted_dt
                        self.fixes_applied.append(f"Converted '{col}' to datetime")
                        continue
                except:
                    pass

        return df_clean

    def _handle_missing_values(self, df: pd.DataFrame) -> pd.DataFrame:
        """Handle missing values intelligently"""
        df_clean = df.copy()

        # Remove columns that are >95% missing
        for col in df_clean.columns:
            missing_pct = df_clean[col].isna().sum() / len(df_clean)
            if missing_pct > 0.95:
                df_clean = df_clean.drop(columns=[col])
                self.fixes_applied.append(f"Removed column '{col}' ({missing_pct*100:.0f}% missing)")

        # Remove rows that are >80% missing
        row_missing_pct = df_clean.isna().sum(axis=1) / len(df_clean.columns)
        rows_to_drop = df_clean[row_missing_pct > 0.8].index
        if len(rows_to_drop) > 0:
            df_clean = df_clean.drop(rows_to_drop)
            self.fixes_applied.append(f"Removed {len(rows_to_drop)} rows with >80% missing data")

        return df_clean

    def _remove_corrupted_rows(self, df: pd.DataFrame) -> pd.DataFrame:
        """Remove rows with corrupted or invalid data"""
        df_clean = df.copy()
        original_count = len(df_clean)

        # Remove rows where all values are NaN
        df_clean = df_clean.dropna(how='all')

        removed = original_count - len(df_clean)
        if removed > 0:
            self.fixes_applied.append(f"Removed {removed} completely empty rows")

        return df_clean

    def _normalize_text_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """Normalize text data"""
        df_clean = df.copy()

        for col in df_clean.select_dtypes(include=['object']).columns:
            # Strip whitespace from text columns
            df_clean[col] = df_clean[col].apply(
                lambda x: x.strip() if isinstance(x, str) else x
            )

        return df_clean


# Global instance
csv_cleaner = CSVCleaner()
