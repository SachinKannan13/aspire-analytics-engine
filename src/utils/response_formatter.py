"""
Response Formatter - Convert agent responses to structured formats

Formats agent responses for API consumption
"""
import pandas as pd
from typing import Dict, Any, List
from src.utils.logger import get_logger

logger = get_logger(__name__)


class ResponseFormatter:
    """Format agent responses for API consumption"""

    def format_for_api(
        self,
        answer: str,
        data: pd.DataFrame,
        metadata: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """
        Convert agent response to structured API format.

        Args:
            answer: Natural language response text
            data: Result DataFrame
            metadata: Additional context (query time, cache hit, etc.)

        Returns:
            Structured JSON-serializable dict
        """
        logger.info("formatting_api_response", data_rows=len(data))

        return {
            "answer": answer,
            "data": data.to_dict(orient='records') if not data.empty else [],
            "summary_stats": self._extract_summary_stats(data),
            "insights": self._extract_insights(answer),
            "metadata": metadata or {}
        }

    def _extract_summary_stats(self, data: pd.DataFrame) -> Dict[str, Any]:
        """Extract summary statistics from DataFrame"""
        if data.empty:
            return {}

        stats = {
            "row_count": len(data),
            "column_count": len(data.columns),
            "columns": list(data.columns)
        }

        # Add numeric column stats
        numeric_cols = data.select_dtypes(include=['number']).columns
        if len(numeric_cols) > 0:
            stats["numeric_columns"] = {}
            for col in numeric_cols:
                stats["numeric_columns"][col] = {
                    "min": float(data[col].min()) if not data[col].isna().all() else None,
                    "max": float(data[col].max()) if not data[col].isna().all() else None,
                    "mean": float(data[col].mean()) if not data[col].isna().all() else None,
                    "count": int(data[col].count())
                }

        return stats

    def _extract_insights(self, answer: str) -> List[str]:
        """Extract key insights from answer text"""
        insights = []

        # Look for bullet points or numbered lists
        lines = answer.split('\n')
        for line in lines:
            line = line.strip()
            # Detect bullet points
            if line.startswith(('- ', '• ', '* ', '→ ')):
                insights.append(line[2:].strip())
            # Detect numbered lists
            elif len(line) > 2 and line[0].isdigit() and line[1] in ('.', ')'):
                insights.append(line[2:].strip())

        # If no structured insights, extract sentences with key phrases
        if not insights:
            key_phrases = ['insight', 'concern', 'finding', 'notable', 'important', 'indicates']
            for line in lines:
                if any(phrase in line.lower() for phrase in key_phrases):
                    insights.append(line.strip())

        return insights[:10]  # Limit to top 10 insights


# Global instance
response_formatter = ResponseFormatter()
