import pandas as pd
from src.datasets.schemas import ColumnMetadata, DatasetMetadata
from src.utils.logger import get_logger

logger = get_logger(__name__)

class SchemaExtractor:
    """Extract schema information from datasets"""

    def extract(self, df: pd.DataFrame, metadata: DatasetMetadata) -> DatasetMetadata:
        """Extract comprehensive schema"""
        logger.info("extracting_schema", dataset=metadata.name)

        columns = []
        for col_name in df.columns:
            col_data = df[col_name]
            columns.append(self._analyze_column(col_name, col_data))

        metadata.columns = columns
        return metadata

    def _analyze_column(self, name: str, data: pd.Series) -> ColumnMetadata:
        """Analyze single column"""
        unique_count = data.nunique()
        unique_ratio = unique_count / len(data) if len(data) > 0 else 0

        # Detect if identifier (high uniqueness)
        is_identifier = unique_ratio > 0.95 or 'id' in name.lower()

        # Get sample values
        samples = data.dropna().head(5).tolist()

        return ColumnMetadata(
            name=name,
            dtype=str(data.dtype),
            is_identifier=is_identifier,
            unique_count=unique_count,
            sample_values=samples
        )
