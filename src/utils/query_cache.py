"""
Query result caching to avoid recomputing identical questions
"""
import hashlib
import pickle
from typing import Optional, Tuple, Dict, Any
from datetime import datetime, timedelta
import pandas as pd
from src.utils.logger import get_logger

logger = get_logger(__name__)


def canonicalize_question(question: str) -> str:
    """
    Convert user questions into a canonical intent key so that
    semantically equivalent questions map to the same cache entry.
    This function must be deterministic and lightweight.

    Examples:
    - "average score by health lever" → "health_lever_average_scores"
    - "scores of all health levers" → "health_lever_average_scores"
    - "what's the avg score for each lever" → "health_lever_average_scores"
    """
    q = question.lower().strip()

    # Remove common punctuation
    for char in '?.!,':
        q = q.replace(char, '')

    # Normalize whitespace
    q = ' '.join(q.split())

    # Check more specific patterns first before generic ones

    # Pattern: Lever statistics (0%, 100%, etc.) - MUST CHECK FIRST
    if "lever" in q and (
        (("0" in q or "100") and "%" in q) or
        "statistics" in q or
        "stats" in q
    ):
        return "lever_statistics"

    # Pattern: Lowest scoring lever - CHECK BEFORE AVERAGE
    if "lever" in q and (
        "lowest" in q or "minimum" in q or "worst" in q
    ) and (
        "score" in q or "average" in q or "performing" in q or "avg" in q
    ):
        return "lever_lowest_score"

    # Pattern: Highest scoring lever - CHECK BEFORE AVERAGE
    if "lever" in q and (
        "highest" in q or "maximum" in q or "best" in q or "top" in q
    ) and (
        "score" in q or "average" in q or "performing" in q or "avg" in q
    ):
        return "lever_highest_score"

    # Pattern: Count questions by health lever
    if ("health lever" in q or "lever" in q) and (
        "count" in q
        or "how many" in q
        or "number" in q
    ) and not ("0" in q or "100" in q):  # Avoid matching stats queries
        return "health_lever_counts"

    # Pattern: Health Lever score / average score questions (LAST - most general)
    # Match "health lever" OR just "lever" with score/average context
    if ("health lever" in q or "lever" in q) and (
        "average" in q
        or "avg" in q
        or ("score" in q and ("each" in q or "all" in q or "by" in q or "for" in q))
        or "scores" in q
    ) and not ("lowest" in q or "highest" in q or "minimum" in q or "maximum" in q):
        return "health_lever_average_scores"

    # Pattern: Insights/analysis questions
    if ("insight" in q or "analysis" in q or "derive" in q) and "lever" in q:
        # Check if specific lever mentioned
        for lever in ["career", "benefits", "compensation", "wellbeing", "recognition"]:
            if lever in q:
                return f"insights_{lever}_lever"
        return "insights_all_levers"

    # Pattern: Total/count employees
    if ("employee" in q or "user" in q or "people" in q) and (
        "total" in q or
        "how many" in q or
        "count" in q or
        "number" in q
    ):
        return "total_employees"

    # Fallback: return normalized question
    return q


class QueryCache:
    """
    Cache for query results to avoid recomputation.

    Stores:
    - Normalized question → (DataFrame result, response text, timestamp)
    """

    def __init__(self, ttl_hours: int = 2):
        """
        Initialize cache.

        Args:
            ttl_hours: Time-to-live for cache entries in hours
        """
        self.cache: Dict[str, Dict[str, Any]] = {}
        self.ttl = timedelta(hours=ttl_hours)

    def _normalize_question(self, question: str) -> str:
        """
        Normalize question for cache key using semantic canonicalization.

        This converts semantically equivalent questions to the same key:
        - "average score by health lever" → "health_lever_average_scores"
        - "what's the avg score for each lever" → "health_lever_average_scores"
        """
        return canonicalize_question(question)

    def _generate_key(self, question: str, session_id: str) -> str:
        """
        Generate cache key from question and session.

        Uses hash to keep keys short and consistent.
        """
        normalized_q = self._normalize_question(question)
        key_string = f"{session_id}:{normalized_q}"
        return hashlib.md5(key_string.encode()).hexdigest()

    def get(
        self,
        question: str,
        session_id: str
    ) -> Optional[Tuple[pd.DataFrame, str]]:
        """
        Get cached result for question.

        Args:
            question: User question
            session_id: Session ID

        Returns:
            (DataFrame, response_text) if found and not expired, None otherwise
        """
        cache_key = self._generate_key(question, session_id)

        if cache_key not in self.cache:
            logger.debug("cache_miss", question=question[:50])
            return None

        entry = self.cache[cache_key]

        # Check if expired
        age = datetime.now() - entry['timestamp']
        if age > self.ttl:
            logger.debug("cache_expired", question=question[:50], age_hours=age.total_seconds() / 3600)
            del self.cache[cache_key]
            return None

        logger.info("cache_hit", question=question[:50], age_seconds=age.total_seconds())

        # Return cached data
        return (entry['dataframe'], entry['response'])

    def set(
        self,
        question: str,
        session_id: str,
        dataframe: pd.DataFrame,
        response: str
    ):
        """
        Store result in cache.

        Args:
            question: User question
            session_id: Session ID
            dataframe: Query result DataFrame
            response: Generated response text
        """
        cache_key = self._generate_key(question, session_id)

        self.cache[cache_key] = {
            'question': question,
            'dataframe': dataframe.copy(),  # Store a copy
            'response': response,
            'timestamp': datetime.now(),
            'session_id': session_id  # Store session_id for clearing
        }

        logger.info("cache_stored", question=question[:50], session=session_id, cache_size=len(self.cache))

    def clear_session(self, session_id: str):
        """Clear all cache entries for a session."""
        keys_to_delete = [
            k for k, v in self.cache.items()
            if v.get('session_id') == session_id
        ]
        for key in keys_to_delete:
            del self.cache[key]
        logger.info("cache_cleared_session", session_id=session_id, entries_cleared=len(keys_to_delete))

    def clear_all(self):
        """Clear entire cache."""
        count = len(self.cache)
        self.cache.clear()
        logger.info("cache_cleared_all", entries_cleared=count)

    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        total_entries = len(self.cache)

        # Calculate expired entries
        expired = 0
        for entry in self.cache.values():
            age = datetime.now() - entry['timestamp']
            if age > self.ttl:
                expired += 1

        return {
            'total_entries': total_entries,
            'active_entries': total_entries - expired,
            'expired_entries': expired,
            'ttl_hours': self.ttl.total_seconds() / 3600
        }


# Global cache instance
query_cache = QueryCache(ttl_hours=2)
