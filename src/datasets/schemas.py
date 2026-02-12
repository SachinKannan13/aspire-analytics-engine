from pydantic import BaseModel, Field
from typing import List, Dict, Optional, Any
from datetime import datetime
from enum import Enum

class DatasetType(str, Enum):
    INPUT = "input"
    SCORE = "score"
    REFERENCE = "reference"

class ColumnMetadata(BaseModel):
    name: str
    dtype: str
    is_identifier: bool = False
    unique_count: int = 0
    sample_values: List[Any] = []

class DatasetMetadata(BaseModel):
    dataset_id: str
    name: str
    type: DatasetType
    file_path: str
    fingerprint: str
    row_count: int
    column_count: int
    columns: List[ColumnMetadata] = []
    uploaded_at: datetime = Field(default_factory=datetime.now)

class DatasetRelationship(BaseModel):
    primary_dataset_id: str
    related_dataset_id: str
    join_column: Dict[str, str]  # {"primary": "user_id", "related": "user_id"}
    description: str
    confidence: float

class MultiDatasetContext(BaseModel):
    datasets: Dict[str, DatasetMetadata]
    relationships: List[DatasetRelationship] = []
    combined_fingerprint: str
    understood_at: datetime = Field(default_factory=datetime.now)
    session_id: Optional[str] = None

class TestSession(BaseModel):
    session_id: str
    created_at: datetime = Field(default_factory=datetime.now)
    expires_at: datetime
    status: str = "active"
    dataset_count: int = 0
    question_count: int = 0
    storage_path: str
    uploaded_datasets: Dict[str, DatasetMetadata] = Field(default_factory=dict)
    context: Optional[MultiDatasetContext] = None
