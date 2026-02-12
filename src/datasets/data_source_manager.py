"""
Unified Data Source Manager

Handles loading data from multiple sources (CSV uploads, Supabase)
and converts them to the unified DatasetMetadata format.
"""
import pandas as pd
import hashlib
import uuid
from pathlib import Path
from typing import Dict, Optional

from src.datasets.schemas import DatasetMetadata, ColumnMetadata, DatasetType
from src.datasets.data_source import DataSourceFactory
from src.datasets.multi_dataset_manager import dataset_manager
from src.config.settings import settings
from src.utils.logger import get_logger

logger = get_logger(__name__)


class UnifiedDataSourceManager:
    """
    Manages loading data from various sources and converting to unified format.

    Supports:
    - CSV file uploads
    - Supabase database tables
    - Future: Google Sheets, BigQuery, etc.
    """

    def __init__(self):
        self._current_sources: Dict[str, str] = {}  # session_id -> source_type

    async def load_from_supabase(
        self,
        company_name: str,
        session_id: str
    ) -> Dict[str, DatasetMetadata]:
        """
        Load data from Supabase for a company.

        Args:
            company_name: Name of the company (used as Supabase table name)
            session_id: Session ID for tracking

        Returns:
            Dictionary mapping dataset_id to DatasetMetadata
        """
        logger.info("loading_from_supabase", company=company_name, session=session_id)

        try:
            # Get Supabase data source
            data_source = DataSourceFactory.create("supabase")

            # Fetch data (uses smart caching - only fetches if company changed)
            df = await data_source.fetch_data(company_name)

            # Persist to a real CSV path so downstream processors can reload it.
            # MultiDatasetManager expects metadata.file_path to be readable by pd.read_csv.
            persisted_path = self._persist_supabase_dataframe(company_name, df)

            # Create metadata from DataFrame
            metadata = self._create_metadata_from_dataframe(
                df=df,
                name=f"{company_name}_survey_data",
                dataset_type=DatasetType.INPUT,
                source_type="supabase",
                file_path=persisted_path
            )

            # Track source type for this session
            self._current_sources[session_id] = "supabase"

            logger.info(
                "supabase_load_success",
                company=company_name,
                rows=metadata.row_count,
                columns=metadata.column_count
            )

            return {metadata.dataset_id: metadata}

        except Exception as e:
            logger.error("supabase_load_failed", company=company_name, error=str(e))
            raise ValueError(f"Failed to load data from Supabase: {str(e)}")

    async def load_from_csv(
        self,
        file_path: str,
        file_name: str,
        session_id: str,
        dataset_type: DatasetType = DatasetType.INPUT
    ) -> Dict[str, DatasetMetadata]:
        """
        Load data from CSV file.

        Args:
            file_path: Path to CSV file
            file_name: Original filename
            session_id: Session ID for tracking
            dataset_type: Type of dataset

        Returns:
            Dictionary mapping dataset_id to DatasetMetadata
        """
        logger.info("loading_from_csv", file=file_name, session=session_id)

        try:
            # Use CSV data source
            data_source = DataSourceFactory.create("csv")

            # Load DataFrame
            df = await data_source.fetch_data(file_path)

            # Create metadata
            metadata = self._create_metadata_from_dataframe(
                df=df,
                name=file_name,
                dataset_type=dataset_type,
                source_type="csv",
                file_path=file_path
            )

            # Track source type for this session
            self._current_sources[session_id] = "csv"

            logger.info(
                "csv_load_success",
                file=file_name,
                rows=metadata.row_count,
                columns=metadata.column_count
            )

            return {metadata.dataset_id: metadata}

        except Exception as e:
            logger.error("csv_load_failed", file=file_name, error=str(e))
            raise ValueError(f"Failed to load CSV file: {str(e)}")

    def _persist_supabase_dataframe(self, company_name: str, df: pd.DataFrame) -> str:
        """
        Persist Supabase DataFrame to CSV and return a filesystem path.
        """
        safe_company = company_name.strip().replace(" ", "_").replace("-", "_")
        export_dir = Path(settings.SUPABASE_EXPORT_DIR) / safe_company
        export_dir.mkdir(parents=True, exist_ok=True)

        latest_path = export_dir / "latest.csv"
        df.to_csv(latest_path, index=False)
        return str(latest_path)

    def _create_metadata_from_dataframe(
        self,
        df: pd.DataFrame,
        name: str,
        dataset_type: DatasetType,
        source_type: str,
        file_path: Optional[str] = None
    ) -> DatasetMetadata:
        """
        Create DatasetMetadata from a pandas DataFrame.

        Args:
            df: The DataFrame
            name: Name for the dataset
            dataset_type: Type of dataset
            source_type: Source type (csv, supabase)
            file_path: Optional file path (for CSV sources)

        Returns:
            DatasetMetadata object
        """
        # Generate fingerprint
        fingerprint = self._generate_fingerprint(df)

        # Analyze columns
        columns_metadata = []
        for col in df.columns:
            col_data = df[col]

            # Determine if column is an identifier (high uniqueness)
            unique_ratio = col_data.nunique() / len(df) if len(df) > 0 else 0
            is_identifier = unique_ratio > 0.95

            # Get sample values (first 5 non-null values)
            sample_vals = col_data.dropna().head(5).tolist()

            columns_metadata.append(ColumnMetadata(
                name=str(col).strip(),
                dtype=str(col_data.dtype),
                is_identifier=is_identifier,
                unique_count=int(col_data.nunique()),
                sample_values=sample_vals
            ))

        # Create metadata
        dataset_id = str(uuid.uuid4())

        # Use a temporary path for Supabase data (will be stored in memory)
        if not file_path:
            file_path = f"memory://{source_type}/{name}"

        metadata = DatasetMetadata(
            dataset_id=dataset_id,
            name=name,
            type=dataset_type,
            file_path=file_path,
            fingerprint=fingerprint,
            row_count=len(df),
            column_count=len(df.columns),
            columns=columns_metadata
        )

        return metadata

    def _generate_fingerprint(self, df: pd.DataFrame) -> str:
        """Generate MD5 fingerprint for DataFrame"""
        # Use shape and column names for fingerprint
        content = f"{df.shape}_{list(df.columns)}"
        return hashlib.md5(content.encode()).hexdigest()

    def get_source_type(self, session_id: str) -> Optional[str]:
        """Get the data source type for a session"""
        return self._current_sources.get(session_id)

    def clear_supabase_cache(self, company_name: Optional[str] = None):
        """
        Clear Supabase cache.

        Args:
            company_name: If provided, clears cache for specific company.
                         If None, clears all cached data.
        """
        try:
            from src.datasets.supabase_loader import get_supabase_loader
            loader = get_supabase_loader()
            loader.clear_cache(company_name)
            logger.info("supabase_cache_cleared", company=company_name or "all")
        except Exception as e:
            logger.warning("cache_clear_failed", error=str(e))


# Global instance
unified_data_source_manager = UnifiedDataSourceManager()
