import pandas as pd
from typing import Dict, List, Optional
from src.datasets.schemas import MultiDatasetContext
from src.utils.llm_client import llm_client
from src.utils.error_recovery_agent import error_recovery_agent
from src.utils.logger import get_logger

logger = get_logger(__name__)

class QueryPlanner:
    """Plans and executes queries across datasets"""

    async def execute_query(
        self,
        question: str,
        context: MultiDatasetContext,
        dataframes: Dict[str, pd.DataFrame],
        conversation_context: Optional[str] = None
    ) -> pd.DataFrame:
        """Plan and execute query to answer question"""

        # Determine which datasets are needed
        datasets_needed = await self._select_datasets(question, context)

        # Generate pandas/SQL operation
        query_plan = await self._generate_query(
            question,
            datasets_needed,
            context,
            conversation_context
        )

        # Execute with intelligent error recovery (up to 3 attempts)
        max_attempts = 3
        last_error = None

        for attempt in range(max_attempts):
            try:
                result = self._execute_plan(query_plan, dataframes)
                if attempt > 0:
                    logger.info("query_recovered", attempts=attempt + 1)
                return result

            except Exception as e:
                last_error = e
                error_msg = str(e)
                logger.warning("query_failed", attempt=attempt + 1, error=error_msg[:200])

                # Don't retry on last attempt
                if attempt >= max_attempts - 1:
                    break

                # Get dataframe context
                first_df = list(dataframes.values())[0] if dataframes else None
                if first_df is None:
                    break

                available_cols = list(first_df.columns)
                df_sample = first_df.head(5)

                # Use intelligent error recovery agent
                fixed_code, explanation = await error_recovery_agent.recover_from_query_error(
                    error=e,
                    original_code=query_plan.get('operation', ''),
                    question=question,
                    available_columns=available_cols,
                    dataframe_sample=df_sample
                )

                if fixed_code:
                    logger.info("error_recovery_attempted", explanation=explanation)
                    # Update query plan with fixed code
                    query_plan['operation'] = fixed_code
                else:
                    # Fall back to original retry method
                    query_plan = await self._generate_query_with_fix(
                        question,
                        datasets_needed,
                        context,
                        error_msg,
                        available_cols
                    )

        # If all attempts failed, raise the last error
        raise last_error

    async def _select_datasets(
        self,
        question: str,
        context: MultiDatasetContext
    ) -> List[str]:
        """Determine which datasets are needed"""

        dataset_info = "\n".join([
            f"- {meta.name} ({meta.type}): {', '.join([c.name for c in meta.columns[:10]])}"
            for meta in context.datasets.values()
        ])

        prompt = f"""Given this question and available datasets, which datasets are needed?

Question: {question}

Available datasets:
{dataset_info}

Respond with JSON: {{"datasets": ["dataset_name1", "dataset_name2"]}}
"""

        response = await llm_client.generate_json(prompt, max_tokens=200)
        dataset_names = response.get('datasets', [])

        # Map names to IDs
        name_to_id = {meta.name: did for did, meta in context.datasets.items()}
        return [name_to_id.get(name) for name in dataset_names if name in name_to_id]

    async def _generate_query(
        self,
        question: str,
        dataset_ids: List[str],
        context: MultiDatasetContext,
        conversation_context: Optional[str] = None
    ) -> dict:
        """Generate query plan with context awareness"""

        datasets_info = "\n".join([
            f"Dataset: {context.datasets[did].name}\n"
            f"Columns: {', '.join([c.name for c in context.datasets[did].columns])}"
            for did in dataset_ids
        ])

        context_section = ""
        if conversation_context:
            context_section = f"\nPrevious conversation:\n{conversation_context}\n"

        prompt = f"""Generate a pandas operation to answer this question.

{context_section}
Current Question: {question}

Available datasets:
{datasets_info}

IMPORTANT RULES:
1. Use df1 for the first dataset (or just 'df' works too)
2. Use exact column names in quotes
3. Numeric columns are already converted - you can use aggregations directly
4. Handle follow-up questions using previous context
5. Be proactive - if data exists, use it. Don't say "need more data" if you have it.

CRITICAL - EXACT HEALTH_LEVER VALUES:
The Health_Lever column contains these EXACT values (case-sensitive, with "Health" suffix):
- "Career Health" (when user mentions: career, career lever, career health)
- "Cultural Health" (when user mentions: culture, cultural, cultural health)
- "Digital & Tech Health" (when user mentions: digital, tech, technology, digital health)
- "Financial Health" (when user mentions: financial, money, financial health)
- "Intellectual Health" (when user mentions: intellectual, learning, intellectual health)
- "Mental Health" (when user mentions: mental, psychological, mental health)
- "Organization Health" (when user mentions: organization, organizational, org health)
- "Physiological Health" (when user mentions: physical, physiological, physical health)
- "Social Health" (when user mentions: social, social health)
- "Spiritual Health" (when user mentions: spiritual, spiritual health)

ALWAYS use the EXACT value from above when filtering by Health_Lever!

AVAILABLE HELPER FUNCTIONS:
- compute_lever_stats(df, 'Health_Lever', 'Score') → DataFrame with count_0, count_100, avg_score
- safe_groupby_agg(df, 'group_col', 'agg_col', 'mean') → Safe aggregation
- count_zeros(series) → Count 0% or 0 values
- count_hundreds(series) → Count 100% or 100 values

Respond with JSON: {{"operation": "pandas code here", "description": "brief description"}}

EXAMPLES:
Question: "insights for Career lever"
{{"operation": "compute_lever_stats(df1[df1['Health_Lever'] == 'Career Health'], 'Health_Lever', 'Score')", "description": "Career Health statistics"}}

Question: "analyze Culture health"
{{"operation": "compute_lever_stats(df1[df1['Health_Lever'] == 'Cultural Health'], 'Health_Lever', 'Score')", "description": "Cultural Health statistics"}}

Question: "average score for tech"
{{"operation": "df1[df1['Health_Lever'] == 'Digital & Tech Health']['Score'].mean()", "description": "Average Digital & Tech Health score"}}

Question: "compare all health levers"
{{"operation": "compute_lever_stats(df1, 'Health_Lever', 'Score')", "description": "Statistics for all health levers"}}

Question: "which health lever is lowest"
{{"operation": "df1.groupby('Health_Lever')['Score'].mean().sort_values().head(1).to_frame('avg_score')", "description": "Lowest scoring health lever"}}

CRITICAL: For "insight", "derive", or "analysis" questions, ALWAYS use compute_lever_stats() helper!
"""

        return await llm_client.generate_json(prompt, max_tokens=600)

    async def _generate_query_with_fix(
        self,
        question: str,
        dataset_ids: List[str],
        context: MultiDatasetContext,
        error: str,
        available_columns: List[str] = None
    ) -> dict:
        """Regenerate query after error with fix instructions"""

        datasets_info = "\n".join([
            f"Dataset: {context.datasets[did].name}\n"
            f"Columns: {', '.join([c.name for c in context.datasets[did].columns])}"
            for did in dataset_ids
        ])

        columns_hint = ""
        if available_columns:
            columns_hint = f"\n\nACTUAL COLUMNS IN DATAFRAME:\n{', '.join(available_columns)}"

        prompt = f"""The previous query failed with error: {error}

Fix this by generating a new pandas operation.

Question: {question}

Available datasets:
{datasets_info}{columns_hint}

NOTE: Numeric columns are pre-converted. If you get dtype errors, the column might not exist or has a different name.
Common fixes:
- Check column names match EXACTLY (case-sensitive)
- If KeyError for 'Lever', use 'Health Lever' instead
- Use .fillna() if there are missing values causing issues
- For string operations, ensure you're working with the right column type
- Use compute_lever_stats() helper for lever analysis questions

Generate FIXED pandas code:
{{"operation": "FIXED pandas code", "description": "what it does"}}
"""

        return await llm_client.generate_json(prompt, max_tokens=600)

    def _execute_plan(
        self,
        plan: dict,
        dataframes: Dict[str, pd.DataFrame]
    ) -> pd.DataFrame:
        """Execute pandas operation"""
        from src.utils.query_helpers import (
            safe_mean, safe_count, count_zeros, count_hundreds,
            safe_groupby_agg, compute_lever_stats, resolve_column_reference
        )

        # Create local namespace with dataframes
        namespace = {}
        # Keep track of first_df for error reporting
        first_df = None
        for i, (did, df_item) in enumerate(dataframes.items(), 1):
            namespace[f'df{i}'] = df_item
            if first_df is None:
                first_df = df_item

        # CRITICAL: Also add 'df' as alias to first dataframe
        if dataframes:
            namespace['df'] = first_df

        # Add pandas and numpy
        namespace['pd'] = pd
        import numpy as np
        namespace['np'] = np

        # Add helper functions to namespace
        namespace['safe_mean'] = safe_mean
        namespace['safe_count'] = safe_count
        namespace['count_zeros'] = count_zeros
        namespace['count_hundreds'] = count_hundreds
        namespace['safe_groupby_agg'] = safe_groupby_agg
        namespace['compute_lever_stats'] = compute_lever_stats
        namespace['resolve_column_reference'] = resolve_column_reference

        # Execute operation with security checks
        try:
            operation = plan['operation']

            # #region agent log
            import json as _json, time as _time
            try:
                with open(r"c:\Users\O M E N\Desktop\House Agent V2\.cursor\debug.log", "a", encoding="utf-8") as _f:
                    _f.write(_json.dumps({
                        "id": f"log_{int(_time.time()*1000)}_qp_pre",
                        "timestamp": int(_time.time()*1000),
                        "location": "src/datasets/query_planner.py:_execute_plan",
                        "message": "about_to_execute_plan",
                        "data": {
                            "operation": operation,
                            "dataframe_count": len(dataframes),
                            "columns_first_df": list(first_df.columns) if first_df is not None else None
                        },
                        "runId": "pre-fix",
                        "hypothesisId": "A"
                    }) + "\n")
            except Exception:
                pass
            # #endregion agent log

            # Security: Block dangerous operations
            dangerous_keywords = ['import', 'exec', 'eval', '__', 'open', 'file', 'compile', 'globals', 'locals']
            operation_lower = operation.lower()
            for keyword in dangerous_keywords:
                if keyword in operation_lower:
                    raise ValueError(f"Security: Operation contains blocked keyword '{keyword}'")

            # Execute with restricted namespace (no builtins except safe ones)
            safe_builtins = {
                'len': len,
                'str': str,
                'int': int,
                'float': float,
                'bool': bool,
                'list': list,
                'dict': dict,
                'tuple': tuple,
                'set': set,
                'range': range,
                'abs': abs,
                'min': min,
                'max': max,
                'sum': sum,
                'round': round,
            }
            namespace['__builtins__'] = safe_builtins

            result = eval(operation, namespace)
            if not isinstance(result, pd.DataFrame):
                if isinstance(result, pd.Series):
                    result = result.to_frame()
                else:
                    result = pd.DataFrame({'result': [result]})

            # #region agent log
            try:
                with open(r"c:\Users\O M E N\Desktop\House Agent V2\.cursor\debug.log", "a", encoding="utf-8") as _f:
                    _f.write(_json.dumps({
                        "id": f"log_{int(_time.time()*1000)}_qp_success",
                        "timestamp": int(_time.time()*1000),
                        "location": "src/datasets/query_planner.py:_execute_plan",
                        "message": "plan_executed_successfully",
                        "data": {
                            "rows": int(result.shape[0]),
                            "cols": int(result.shape[1])
                        },
                        "runId": "pre-fix",
                        "hypothesisId": "B"
                    }) + "\n")
            except Exception:
                pass
            # #endregion agent log

            return result
        except KeyError as e:
            # Try to resolve column name and retry
            logger.warning("column_key_error", error=str(e))
            # #region agent log
            try:
                with open(r"c:\Users\O M E N\Desktop\House Agent V2\.cursor\debug.log", "a", encoding="utf-8") as _f:
                    _f.write(_json.dumps({
                        "id": f"log_{int(_time.time()*1000)}_qp_keyerror",
                        "timestamp": int(_time.time()*1000),
                        "location": "src/datasets/query_planner.py:_execute_plan",
                        "message": "column_key_error",
                        "data": {
                            "error": str(e),
                            "available_columns": list(first_df.columns) if first_df is not None else None
                        },
                        "runId": "pre-fix",
                        "hypothesisId": "C"
                    }) + "\n")
            except Exception:
                pass
            # #endregion agent log
            available_cols = list(first_df.columns) if first_df is not None else []
            raise ValueError(f"Column not found: {str(e)}. Available columns: {available_cols or 'none'}")
        except Exception as e:
            logger.error("query_execution_failed", error=str(e))
            # #region agent log
            try:
                with open(r"c:\Users\O M E N\Desktop\House Agent V2\.cursor\debug.log", "a", encoding="utf-8") as _f:
                    _f.write(_json.dumps({
                        "id": f"log_{int(_time.time()*1000)}_qp_exception",
                        "timestamp": int(_time.time()*1000),
                        "location": "src/datasets/query_planner.py:_execute_plan",
                        "message": "query_execution_failed",
                        "data": {
                            "error": str(e),
                            "operation": plan.get("operation", "")
                        },
                        "runId": "pre-fix",
                        "hypothesisId": "D"
                    }) + "\n")
            except Exception:
                pass
            # #endregion agent log
            raise ValueError(f"Query execution failed: {str(e)}")

# Global instance
query_planner = QueryPlanner()
