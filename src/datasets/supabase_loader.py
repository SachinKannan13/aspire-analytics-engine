"""
Supabase Data Loader

Fetches employee survey data from Supabase with intelligent company-based caching.
Only fetches data when company name changes.
"""
from typing import Dict, List, Any, Optional
import pandas as pd
from datetime import datetime

from supabase import Client, create_client

from src.config.settings import settings
from src.datasets.data_source import DataSource
from src.utils.logger import get_logger

logger = get_logger(__name__)


class SupabaseDataSource(DataSource):
    """
    Supabase data source with intelligent company-based caching.

    Features:
    - Fetches data only when company name changes
    - Caches data per company to avoid redundant fetches
    - Sanitizes company names for table lookup
    - Exports fetched data to CSV for backup
    """

    def __init__(self):
        if not settings.SUPABASE_URL or not settings.SUPABASE_SERVICE_KEY:
            raise ValueError("Supabase credentials not configured. Set SUPABASE_URL and SUPABASE_SERVICE_KEY.")

        self._client: Client = create_client(
            settings.SUPABASE_URL,
            settings.SUPABASE_SERVICE_KEY
        )

        # Company-based cache: {company_name: (dataframe, timestamp)}
        self._company_cache: Dict[str, tuple[pd.DataFrame, datetime]] = {}

        # Current active company (for session tracking)
        self._current_company: Optional[str] = None
        self._page_size: int = 1000

    async def fetch_data(self, company_name: str) -> pd.DataFrame:
        """
        Fetch data for a company from Supabase.

        Uses intelligent caching:
        - If company name is same as current, returns cached data
        - If company name changes, fetches fresh data from Supabase

        Args:
            company_name: Name of the company (used as table name)

        Returns:
            DataFrame with company survey data
        """
        sanitized_name = self._sanitize_company_name(company_name)

        # Check if we already have this company's data cached
        if sanitized_name in self._company_cache:
            logger.info("using_cached_supabase_data", company=company_name)
            df, cached_at = self._company_cache[sanitized_name]
            self._current_company = sanitized_name
            return df

        # New company - fetch from Supabase
        logger.info("fetching_from_supabase", company=company_name, table=sanitized_name)

        try:
            # Fetch full table using pagination (Supabase defaults to paged responses).
            all_rows: List[Dict[str, Any]] = []
            offset = 0
            while True:
                page = (
                    self._client
                    .table(sanitized_name)
                    .select("*")
                    .range(offset, offset + self._page_size - 1)
                    .execute()
                )
                page_rows = page.data or []
                if not page_rows:
                    break
                all_rows.extend(page_rows)
                if len(page_rows) < self._page_size:
                    break
                offset += self._page_size

            if not all_rows:
                raise ValueError(f"No data found for company '{company_name}' (table: {sanitized_name})")

            # Convert to DataFrame
            df = pd.DataFrame(all_rows)

            logger.info(
                "supabase_fetch_success",
                company=company_name,
                rows=len(df),
                columns=len(df.columns)
            )

            # Cache the data
            self._company_cache[sanitized_name] = (df, datetime.now())
            self._current_company = sanitized_name

            # Optional: Export to CSV for backup/debugging
            if settings.EXPORT_SUPABASE_DATA:
                self._export_to_csv(sanitized_name, df)

            return df

        except Exception as e:
            logger.error("supabase_fetch_failed", company=company_name, error=str(e))
            raise ValueError(f"Failed to fetch data for company '{company_name}': {str(e)}")

    def get_source_type(self) -> str:
        """Return the data source type"""
        return "supabase"

    def _sanitize_company_name(self, company_name: str) -> str:
        """
        Sanitize company name to match Supabase table naming convention.

        NOTE: Does NOT convert to lowercase - preserves original case from Supabase tables.

        Examples:
            "Aspire Corp" -> "Aspire_Corp"
            "Tech-Solutions" -> "Tech_Solutions"
        """
        # Replace spaces and hyphens with underscores (preserves case)
        sanitized = company_name.strip()
        sanitized = sanitized.replace(" ", "_").replace("-", "_")

        return sanitized

    def _export_to_csv(self, company_name: str, df: pd.DataFrame) -> None:
        """
        Export fetched data to CSV for backup/debugging.

        Saves to: data_exports/<company_name>/<timestamp>.csv
        and: data_exports/<company_name>/latest.csv
        """
        try:
            from pathlib import Path

            # Create export directory
            export_dir = Path(settings.SUPABASE_EXPORT_DIR) / company_name
            export_dir.mkdir(parents=True, exist_ok=True)

            # Save with timestamp
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            timestamped_path = export_dir / f"{timestamp}.csv"
            df.to_csv(timestamped_path, index=False)

            # Save as latest
            latest_path = export_dir / "latest.csv"
            df.to_csv(latest_path, index=False)

            logger.info("supabase_data_exported", path=str(latest_path))

        except Exception as e:
            logger.warning("export_failed", error=str(e))

    def clear_cache(self, company_name: Optional[str] = None) -> None:
        """
        Clear cached data.

        Args:
            company_name: If provided, clears cache for specific company.
                         If None, clears all cached data.
        """
        if company_name:
            sanitized = self._sanitize_company_name(company_name)
            if sanitized in self._company_cache:
                del self._company_cache[sanitized]
                logger.info("cache_cleared", company=company_name)
        else:
            self._company_cache.clear()
            self._current_company = None
            logger.info("all_cache_cleared")

    def get_current_company(self) -> Optional[str]:
        """Get the currently active company name"""
        return self._current_company

    def get_cached_companies(self) -> List[str]:
        """Get list of companies currently in cache"""
        return list(self._company_cache.keys())


# Global instance (lazy initialization)
_supabase_loader: Optional[SupabaseDataSource] = None


def get_supabase_loader() -> SupabaseDataSource:
    """Get or create Supabase loader instance"""
    global _supabase_loader
    if _supabase_loader is None:
        _supabase_loader = SupabaseDataSource()
    return _supabase_loader
