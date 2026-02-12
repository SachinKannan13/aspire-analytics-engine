"""
Data Source Abstraction Layer

Provides a unified interface for different data sources (CSV, Supabase, etc.)
"""
from abc import ABC, abstractmethod
from typing import Dict, List, Any
import pandas as pd
from src.datasets.schemas import DatasetMetadata


class DataSource(ABC):
    """Abstract base class for data sources"""

    @abstractmethod
    async def fetch_data(self, identifier: str) -> pd.DataFrame:
        """
        Fetch data from the source.

        Args:
            identifier: Source-specific identifier (company name, file path, etc.)

        Returns:
            DataFrame with the fetched data
        """
        pass

    @abstractmethod
    def get_source_type(self) -> str:
        """Return the type of data source (csv, supabase, etc.)"""
        pass


class CSVDataSource(DataSource):
    """CSV file data source"""

    async def fetch_data(self, file_path: str) -> pd.DataFrame:
        """Load data from CSV file"""
        return pd.read_csv(file_path, low_memory=False)

    def get_source_type(self) -> str:
        return "csv"


class DataSourceFactory:
    """Factory for creating appropriate data source instances"""

    @staticmethod
    def create(source_type: str) -> DataSource:
        """
        Create a data source instance.

        Args:
            source_type: Type of data source ('csv', 'supabase')

        Returns:
            DataSource instance
        """
        if source_type == "csv":
            return CSVDataSource()
        elif source_type == "supabase":
            from src.datasets.supabase_loader import SupabaseDataSource
            return SupabaseDataSource()
        else:
            raise ValueError(f"Unknown data source type: {source_type}")
