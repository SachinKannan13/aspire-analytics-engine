"""
Insight derivation helpers for analytical questions
"""
import pandas as pd
from typing import List, Dict, Any


def derive_lever_insights(stats_df: pd.DataFrame, lever_name: str = None) -> str:
    """
    Derive insights from lever statistics DataFrame.

    Args:
        stats_df: DataFrame with columns like count_0, count_100, avg_score, etc.
        lever_name: Optional specific lever to focus on

    Returns:
        Human-readable insights string
    """
    insights = []

    # If focusing on specific lever
    if lever_name and lever_name in stats_df.index:
        row = stats_df.loc[lever_name]
        insights.append(f"**{lever_name}**:")

        if 'avg_score' in row:
            insights.append(f"- Average score: {row['avg_score']:.1f}%")

        if 'count_0' in row and 'count_100' in row:
            insights.append(f"- Low scores (0%): {int(row['count_0'])}")
            insights.append(f"- High scores (100%): {int(row['count_100'])}")

            # Pattern detection
            if row['count_0'] > row['count_100']:
                insights.append("- ⚠️ More low scores than high scores - potential concern area")
            elif row['count_100'] > row['count_0']:
                insights.append("- ✓ More high scores than low scores - positive indicator")

        if 'total_responses' in row:
            insights.append(f"- Total responses: {int(row['total_responses'])}")

    else:
        # Overall insights across all levers
        if 'avg_score' in stats_df.columns:
            lowest_lever = stats_df['avg_score'].idxmin()
            highest_lever = stats_df['avg_score'].idxmax()

            insights.append(f"**Lowest scoring lever**: {lowest_lever} ({stats_df.loc[lowest_lever, 'avg_score']:.1f}%)")
            insights.append(f"**Highest scoring lever**: {highest_lever} ({stats_df.loc[highest_lever, 'avg_score']:.1f}%)")

        if 'count_0' in stats_df.columns:
            most_zeros_lever = stats_df['count_0'].idxmax()
            insights.append(f"**Most 0% scores**: {most_zeros_lever} ({int(stats_df.loc[most_zeros_lever, 'count_0'])} responses)")

        if 'count_100' in stats_df.columns:
            most_hundreds_lever = stats_df['count_100'].idxmax()
            insights.append(f"**Most 100% scores**: {most_hundreds_lever} ({int(stats_df.loc[most_hundreds_lever, 'count_100'])} responses)")

    return "\n".join(insights)


def identify_problem_areas(df: pd.DataFrame, threshold: float = 30.0) -> List[str]:
    """
    Identify levers/areas with scores below threshold.

    Args:
        df: DataFrame with lever names as index and avg_score column
        threshold: Score threshold (default 30%)

    Returns:
        List of lever names below threshold
    """
    if 'avg_score' not in df.columns and df.columns[0] != 'avg_score':
        # Try to find score column
        score_col = None
        for col in df.columns:
            if 'score' in col.lower() or 'avg' in col.lower():
                score_col = col
                break
        if not score_col:
            return []
    else:
        score_col = 'avg_score' if 'avg_score' in df.columns else df.columns[0]

    problem_areas = df[df[score_col] < threshold].index.tolist()
    return problem_areas


def compare_levers(df: pd.DataFrame, lever1: str, lever2: str) -> str:
    """
    Compare two levers and generate insights.

    Args:
        df: DataFrame with lever stats
        lever1: First lever name
        lever2: Second lever name

    Returns:
        Comparison insights
    """
    if lever1 not in df.index or lever2 not in df.index:
        return "One or both levers not found in data."

    insights = []
    row1 = df.loc[lever1]
    row2 = df.loc[lever2]

    insights.append(f"**Comparing {lever1} vs {lever2}**:")

    # Compare average scores
    if 'avg_score' in df.columns:
        diff = row1['avg_score'] - row2['avg_score']
        if diff > 0:
            insights.append(f"- {lever1} scores {abs(diff):.1f}% higher on average")
        else:
            insights.append(f"- {lever2} scores {abs(diff):.1f}% higher on average")

    # Compare distributions
    if 'count_0' in df.columns and 'count_100' in df.columns:
        insights.append(f"- {lever1}: {int(row1['count_0'])} low / {int(row1['count_100'])} high scores")
        insights.append(f"- {lever2}: {int(row2['count_0'])} low / {int(row2['count_100'])} high scores")

    return "\n".join(insights)


def summarize_dataframe(df: pd.DataFrame, max_rows: int = 10) -> str:
    """
    Create a human-readable summary of a DataFrame.

    Args:
        df: DataFrame to summarize
        max_rows: Maximum rows to include

    Returns:
        Formatted summary string
    """
    if df.empty:
        return "No data available."

    summary = []

    # If it's a simple result
    if len(df) == 1 and len(df.columns) == 1:
        return f"{df.iloc[0, 0]}"

    # Format as table
    summary.append(df.head(max_rows).to_string())

    if len(df) > max_rows:
        summary.append(f"\n... ({len(df) - max_rows} more rows)")

    return "\n".join(summary)
