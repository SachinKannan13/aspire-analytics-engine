"""
Query execution helper functions for safe aggregations and common operations
"""
import pandas as pd
import numpy as np
from typing import Union, List, Dict, Any


def safe_mean(series: pd.Series) -> float:
    """Safely compute mean, handling non-numeric values"""
    numeric_series = pd.to_numeric(series, errors='coerce')
    return numeric_series.mean()


def safe_count(series: pd.Series, value: Any = None) -> int:
    """Safely count occurrences of a value"""
    if value is None:
        return series.notna().sum()
    return (series == value).sum()


def count_zeros(series: pd.Series) -> int:
    """Count zero values (0, 0.0, '0', '0%')"""
    # Handle numeric zeros
    numeric_series = pd.to_numeric(series, errors='coerce')
    return (numeric_series == 0).sum()


def count_hundreds(series: pd.Series) -> int:
    """Count hundred values (100, 100.0, '100', '100%')"""
    # Handle numeric hundreds
    numeric_series = pd.to_numeric(series, errors='coerce')
    return (numeric_series == 100).sum()


def safe_groupby_agg(
    df: pd.DataFrame,
    groupby_col: str,
    agg_col: str,
    agg_func: str = 'mean'
) -> pd.DataFrame:
    """
    Safely perform groupby aggregation without dtype errors.

    Args:
        df: DataFrame
        groupby_col: Column to group by
        agg_col: Column to aggregate
        agg_func: Aggregation function ('mean', 'sum', 'count', etc.)

    Returns:
        DataFrame with aggregation results
    """
    # Ensure aggregation column is numeric
    df_copy = df.copy()
    df_copy[agg_col] = pd.to_numeric(df_copy[agg_col], errors='coerce')

    # Perform aggregation
    if agg_func == 'mean':
        result = df_copy.groupby(groupby_col)[agg_col].mean()
    elif agg_func == 'sum':
        result = df_copy.groupby(groupby_col)[agg_col].sum()
    elif agg_func == 'count':
        result = df_copy.groupby(groupby_col)[agg_col].count()
    elif agg_func == 'min':
        result = df_copy.groupby(groupby_col)[agg_col].min()
    elif agg_func == 'max':
        result = df_copy.groupby(groupby_col)[agg_col].max()
    else:
        result = df_copy.groupby(groupby_col)[agg_col].agg(agg_func)

    return result.to_frame()


def compute_lever_stats(df: pd.DataFrame, lever_col: str, score_col: str) -> pd.DataFrame:
    """
    Compute comprehensive statistics for levers.

    Returns DataFrame with:
    - Count of 0% scores
    - Count of 100% scores
    - Average score
    - Total responses
    """
    df_copy = df.copy()

    # Ensure score is numeric
    df_copy[score_col] = pd.to_numeric(df_copy[score_col], errors='coerce')

    # Group and compute stats without DataFrameGroupBy.apply deprecation warnings.
    stats = df_copy.groupby(lever_col)[score_col].agg(
        count_0=lambda s: int((s == 0).sum()),
        count_100=lambda s: int((s == 100).sum()),
        avg_score='mean',
        total_responses='count'
    )

    return stats


def resolve_column_reference(df: pd.DataFrame, column_ref: str) -> str:
    """
    Resolve a column reference to actual column name.

    Examples:
    - "lever" → "Health Lever"
    - "Lever" → "Health Lever"
    - "score" → "Score"
    """
    columns = df.columns.tolist()

    # Exact match (case-insensitive)
    for col in columns:
        if col.lower() == column_ref.lower():
            return col

    # Partial match
    column_ref_lower = column_ref.lower()
    for col in columns:
        if column_ref_lower in col.lower():
            return col

    # Reverse match
    for col in columns:
        if any(word in column_ref_lower for word in col.lower().split() if len(word) > 2):
            return col

    # No match - return original
    return column_ref
