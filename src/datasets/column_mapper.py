"""
Smart column name mapper - understands synonyms and variations
"""
from typing import List, Dict
import re

class ColumnMapper:
    """Maps user terms to actual column names"""

    # Common synonyms
    SYNONYMS = {
        'user': ['employee', 'person', 'people', 'staff', 'worker', 'member'],
        'email': ['mail', 'email address', 'e-mail'],
        'name': ['full name', 'username', 'person name'],
        'dept': ['department', 'team', 'division'],
        'job': ['role', 'position', 'designation', 'title'],
        'boss': ['manager', 'supervisor', 'reporting manager'],
        'office': ['branch', 'location', 'site'],
        'health': ['wellness', 'wellbeing', 'score'],
    }

    def __init__(self, columns: List[str]):
        self.columns = [col.lower() for col in columns]
        self.original_columns = columns
        self.column_map = {col.lower(): col for col in columns}

    def map_question(self, question: str) -> str:
        """Replace user terms with actual column names"""

        mapped = question

        # Find columns mentioned in question
        for synonym_key, synonym_list in self.SYNONYMS.items():
            for synonym in synonym_list:
                # Check if synonym appears in question
                pattern = r'\b' + re.escape(synonym) + r's?\b'
                if re.search(pattern, mapped, re.IGNORECASE):
                    # Find matching column
                    for col_lower, col_original in self.column_map.items():
                        if synonym_key in col_lower or synonym in col_lower:
                            # Replace in question
                            mapped = re.sub(
                                pattern,
                                f'"{col_original}"',
                                mapped,
                                flags=re.IGNORECASE
                            )
                            break

        return mapped

    def suggest_columns(self, term: str) -> List[str]:
        """Suggest columns that might match a term"""
        term_lower = term.lower()
        suggestions = []

        for col in self.original_columns:
            if term_lower in col.lower():
                suggestions.append(col)

        return suggestions

    def resolve_column(self, column_name: str, available_columns: List[str]) -> str:
        """
        Resolve a column name to actual dataframe column using fuzzy matching.

        Examples:
        - "lever" → "Health Lever"
        - "Lever" → "Health Lever"
        - "score" → "Score"
        """
        # Exact match (case-insensitive)
        for col in available_columns:
            if col.lower() == column_name.lower():
                return col

        # Partial match - check if query term is in column name
        column_name_lower = column_name.lower()
        for col in available_columns:
            if column_name_lower in col.lower():
                return col

        # Reverse - check if column name words are in query term
        for col in available_columns:
            col_words = col.lower().split()
            if any(word in column_name_lower for word in col_words if len(word) > 2):
                return col

        # No match found - return original
        return column_name
