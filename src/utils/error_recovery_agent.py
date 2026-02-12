"""
Intelligent Error Recovery Agent - Automatically detects and fixes code/query errors
"""
import pandas as pd
from typing import Dict, Any, Optional, Tuple
from src.utils.llm_client import llm_client
from src.utils.logger import get_logger

logger = get_logger(__name__)


class ErrorRecoveryAgent:
    """
    Intelligent agent that analyzes errors and automatically generates fixes.

    Capabilities:
    - Analyzes error messages and stack traces
    - Understands code context
    - Generates corrected code
    - Learns from error patterns
    - Provides human-readable explanations
    """

    def __init__(self):
        self.error_history = []
        self.max_retries = 3

    async def recover_from_query_error(
        self,
        error: Exception,
        original_code: str,
        question: str,
        available_columns: list,
        dataframe_sample: pd.DataFrame
    ) -> Tuple[Optional[str], str]:
        """
        Analyze error and generate fixed code.

        Args:
            error: The exception that occurred
            original_code: The code that failed
            question: User's original question
            available_columns: List of column names
            dataframe_sample: Sample of the dataframe (first 5 rows)

        Returns:
            (fixed_code, explanation) or (None, error_explanation)
        """
        error_type = type(error).__name__
        error_msg = str(error)

        logger.info("error_recovery_started", error_type=error_type, code=original_code[:100])

        # Record error
        self.error_history.append({
            'error_type': error_type,
            'error_msg': error_msg,
            'code': original_code
        })

        # Build context for LLM
        df_info = self._get_dataframe_info(dataframe_sample, available_columns)

        # Generate fix using LLM
        fix_prompt = f"""You are an expert data analyst debugging code errors.

**USER QUESTION**: {question}

**FAILED CODE**:
```python
{original_code}
```

**ERROR**:
Type: {error_type}
Message: {error_msg}

**DATAFRAME CONTEXT**:
{df_info}

**TASK**:
1. Analyze why the code failed
2. Generate CORRECTED code that will work
3. Ensure the code:
   - Uses exact column names from the list above
   - Handles data types correctly
   - Avoids the error that occurred
   - Answers the user's question

**RESPONSE FORMAT**:
```json
{{
  "analysis": "Brief explanation of what went wrong",
  "fixed_code": "corrected pandas code here",
  "explanation": "What was changed and why"
}}
```

IMPORTANT: Return ONLY valid JSON, no other text."""

        try:
            response = await llm_client.generate_json(fix_prompt, max_tokens=800)

            if response and 'fixed_code' in response:
                fixed_code = response['fixed_code']
                explanation = response.get('explanation', 'Code automatically corrected')

                logger.info("error_recovery_success",
                           original_lines=len(original_code.split('\n')),
                           fixed_lines=len(fixed_code.split('\n')))

                return fixed_code, explanation

        except Exception as e:
            logger.error("error_recovery_failed", error=str(e))

        # If LLM fix failed, try pattern-based fixes
        pattern_fix = self._try_pattern_fix(error_type, error_msg, original_code, available_columns)
        if pattern_fix:
            return pattern_fix, "Applied pattern-based fix"

        return None, f"Could not automatically fix error: {error_msg}"

    def _get_dataframe_info(self, df_sample: pd.DataFrame, available_columns: list) -> str:
        """Generate DataFrame context string for LLM"""
        info_lines = []

        info_lines.append("**Available Columns**:")
        for col in available_columns:
            dtype = df_sample[col].dtype if col in df_sample.columns else 'unknown'
            sample_val = df_sample[col].iloc[0] if col in df_sample.columns and len(df_sample) > 0 else 'N/A'
            info_lines.append(f"  - '{col}' ({dtype}) - Example: {sample_val}")

        info_lines.append("\n**Sample Data (first 2 rows)**:")
        info_lines.append(df_sample.head(2).to_string())

        return "\n".join(info_lines)

    def _try_pattern_fix(
        self,
        error_type: str,
        error_msg: str,
        code: str,
        available_columns: list
    ) -> Optional[str]:
        """Apply pattern-based fixes for common errors"""

        # Pattern 1: KeyError - column not found
        if error_type == 'KeyError' or 'Column' in error_msg:
            # Extract the problematic column name from error
            import re
            match = re.search(r"'([^']+)'", error_msg)
            if match:
                bad_col = match.group(1)
                # Find closest match in available columns
                close_match = self._find_closest_column(bad_col, available_columns)
                if close_match:
                    fixed_code = code.replace(f"'{bad_col}'", f"'{close_match}'")
                    fixed_code = fixed_code.replace(f'"{bad_col}"', f'"{close_match}"')
                    logger.info("pattern_fix_applied", type="column_name",
                               from_col=bad_col, to_col=close_match)
                    return fixed_code

        # Pattern 2: DataFrame aggregation errors
        if 'agg' in code and ('transform' in error_msg or 'aggregate' in error_msg):
            # Replace complex agg with simple aggregation
            fixed_code = re.sub(
                r'\.agg\([^)]+\)',
                ".mean()",
                code
            )
            logger.info("pattern_fix_applied", type="aggregation_simplification")
            return fixed_code

        # Pattern 3: Lambda errors
        if 'lambda' in code and 'cannot combine' in error_msg:
            # Use helper function instead
            if 'Health Lever' in code and 'Score' in code:
                fixed_code = "compute_lever_stats(df1, 'Health Lever', 'Score')"
                logger.info("pattern_fix_applied", type="use_helper_function")
                return fixed_code

        return None

    def _find_closest_column(self, target: str, available: list) -> Optional[str]:
        """Find the closest matching column name"""
        target_lower = target.lower().strip()

        # Exact match (case-insensitive)
        for col in available:
            if col.lower() == target_lower:
                return col

        # Contains match
        for col in available:
            if target_lower in col.lower() or col.lower() in target_lower:
                return col

        # Fuzzy match (Levenshtein distance)
        try:
            from difflib import get_close_matches
            matches = get_close_matches(target, available, n=1, cutoff=0.6)
            if matches:
                return matches[0]
        except:
            pass

        return None

    def get_error_summary(self) -> Dict[str, Any]:
        """Get summary of errors encountered"""
        if not self.error_history:
            return {'total_errors': 0}

        error_types = {}
        for error in self.error_history:
            error_type = error['error_type']
            error_types[error_type] = error_types.get(error_type, 0) + 1

        return {
            'total_errors': len(self.error_history),
            'error_types': error_types,
            'most_common': max(error_types.items(), key=lambda x: x[1])[0] if error_types else None
        }


# Global instance
error_recovery_agent = ErrorRecoveryAgent()
