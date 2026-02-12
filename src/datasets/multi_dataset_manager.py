import pandas as pd
from typing import Dict, Optional
import warnings
from src.datasets.schemas import DatasetMetadata, MultiDatasetContext
from src.datasets.schema_extractor import SchemaExtractor
from src.datasets.relationship_mapper import RelationshipMapper
from src.datasets.fingerprinting import generate_combined_fingerprint
from src.utils.csv_cleaner import csv_cleaner
from src.utils.logger import get_logger

logger = get_logger(__name__)

class MultiDatasetManager:
    """Manages multiple datasets and their relationships"""

    def __init__(self):
        self.schema_extractor = SchemaExtractor()
        self.relationship_mapper = RelationshipMapper()
        self.contexts: Dict[str, MultiDatasetContext] = {}  # session_id -> context

    def _auto_convert_numeric_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """Automatically convert object columns that contain numeric data"""
        df_copy = df.copy()

        for col in df_copy.columns:
            if df_copy[col].dtype == 'object':
                # Check if this is a percentage column (e.g., "0%", "100%")
                sample_values = df_copy[col].dropna().astype(str).head(20)
                is_percentage = sample_values.str.contains('%').sum() > len(sample_values) * 0.5

                if is_percentage:
                    # Convert percentage strings to numeric (0% → 0.0, 100% → 100.0)
                    df_copy[col] = df_copy[col].astype(str).str.rstrip('%').apply(
                        lambda x: pd.to_numeric(x, errors='coerce') if x != 'nan' else None
                    )
                    logger.info(f"auto_converted_percentage_column", column=col)
                else:
                    # Try to convert to numeric
                    converted = pd.to_numeric(df_copy[col], errors='coerce')

                    # If more than 80% of non-null values were successfully converted, use it
                    non_null_original = df_copy[col].notna().sum()
                    non_null_converted = converted.notna().sum()

                    if non_null_original > 0:
                        conversion_rate = non_null_converted / non_null_original
                        if conversion_rate >= 0.8:
                            df_copy[col] = converted
                            logger.info(f"auto_converted_column", column=col, rate=conversion_rate)

        return df_copy

    async def process_datasets(
        self,
        datasets: Dict[str, DatasetMetadata],
        session_id: str
    ) -> MultiDatasetContext:
        """Process and understand all datasets"""

        logger.info("processing_datasets", count=len(datasets), session=session_id)

        # Load DataFrames with intelligent cleaning
        dataframes = {}
        for dataset_id, metadata in datasets.items():
            # Avoid noisy mixed-dtype warnings; behavior is unchanged.
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", category=pd.errors.DtypeWarning)
                df = pd.read_csv(metadata.file_path, low_memory=False)

            # Apply intelligent CSV cleaning (fixes ALL issues automatically)
            df, fixes = csv_cleaner.clean_csv(df)

            if fixes:
                logger.info("csv_auto_fixed", dataset=dataset_id, fixes_count=len(fixes))
                for fix in fixes[:5]:  # Log first 5 fixes
                    logger.info("fix_applied", fix=fix)

            # Apply additional numeric conversions
            df = self._auto_convert_numeric_columns(df)
            dataframes[dataset_id] = df

        # Extract schemas
        for dataset_id, metadata in datasets.items():
            datasets[dataset_id] = self.schema_extractor.extract(
                dataframes[dataset_id],
                metadata
            )

        # Infer relationships
        relationships = self.relationship_mapper.infer_relationships(datasets, dataframes)

        # Create context
        combined_fp = generate_combined_fingerprint({
            did: meta.fingerprint for did, meta in datasets.items()
        })

        context = MultiDatasetContext(
            datasets=datasets,
            relationships=relationships,
            combined_fingerprint=combined_fp,
            session_id=session_id
        )

        # Store context
        self.contexts[session_id] = context

        # Store DataFrames for querying
        self._store_dataframes(session_id, dataframes)

        logger.info(
            "processing_complete",
            datasets=len(datasets),
            relationships=len(relationships)
        )

        return context

    def get_context(self, session_id: str) -> Optional[MultiDatasetContext]:
        """Get context for session"""
        return self.contexts.get(session_id)

    def _store_dataframes(self, session_id: str, dataframes: Dict[str, pd.DataFrame]):
        """Store dataframes for querying (in-memory for now)"""
        if not hasattr(self, '_dataframes'):
            self._dataframes = {}
        self._dataframes[session_id] = dataframes

    def get_dataframes(self, session_id: str) -> Dict[str, pd.DataFrame]:
        """Get stored dataframes"""
        return getattr(self, '_dataframes', {}).get(session_id, {})

# Global instance
dataset_manager = MultiDatasetManager()
