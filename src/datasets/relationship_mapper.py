import pandas as pd
from typing import Dict, List, Optional
from src.datasets.schemas import DatasetMetadata, DatasetRelationship
from src.utils.logger import get_logger

logger = get_logger(__name__)

class RelationshipMapper:
    """Infer relationships between datasets"""

    def infer_relationships(
        self,
        datasets: Dict[str, DatasetMetadata],
        dataframes: Dict[str, pd.DataFrame]
    ) -> List[DatasetRelationship]:
        """Find relationships between datasets"""
        relationships = []
        dataset_ids = list(datasets.keys())

        for i in range(len(dataset_ids)):
            for j in range(i + 1, len(dataset_ids)):
                rel = self._analyze_pair(
                    datasets[dataset_ids[i]],
                    datasets[dataset_ids[j]],
                    dataframes[dataset_ids[i]],
                    dataframes[dataset_ids[j]]
                )
                if rel:
                    relationships.append(rel)

        return relationships

    def _analyze_pair(
        self,
        ds1: DatasetMetadata,
        ds2: DatasetMetadata,
        df1: pd.DataFrame,
        df2: pd.DataFrame
    ) -> Optional[DatasetRelationship]:
        """Analyze pair for relationship"""

        # Find common columns
        common_cols = set(df1.columns) & set(df2.columns)

        # Find identifier columns
        id_cols1 = {c.name for c in ds1.columns if c.is_identifier}
        id_cols2 = {c.name for c in ds2.columns if c.is_identifier}

        # Check for matching identifiers
        join_candidates = (common_cols & id_cols1) | (common_cols & id_cols2)

        if not join_candidates:
            return None

        # Use first candidate
        join_col = list(join_candidates)[0]

        # Calculate overlap
        overlap = len(set(df1[join_col]) & set(df2[join_col]))
        confidence = overlap / max(len(df1), len(df2))

        if confidence < 0.1:
            return None

        description = f"{ds1.name} and {ds2.name} are linked by {join_col}"

        return DatasetRelationship(
            primary_dataset_id=ds1.dataset_id,
            related_dataset_id=ds2.dataset_id,
            join_column={"primary": join_col, "related": join_col},
            description=description,
            confidence=confidence
        )
