import pandas as pd
import uuid
from pathlib import Path
from typing import BinaryIO, Tuple
import warnings
from src.datasets.schemas import DatasetType, DatasetMetadata
from src.datasets.fingerprinting import generate_fingerprint
from src.utils.logger import get_logger

logger = get_logger(__name__)

class UploadHandler:
    """Handles CSV file uploads"""

    def handle_upload(
        self,
        file: BinaryIO,
        filename: str,
        dataset_type: DatasetType,
        storage_path: str
    ) -> Tuple[Path, DatasetMetadata]:
        """Process uploaded file"""

        logger.info("upload_started", filename=filename, type=dataset_type)

        # Save file
        file_path = Path(storage_path) / filename
        with open(file_path, 'wb') as f:
            f.write(file.read())

        # Load and validate
        try:
            # Avoid noisy mixed-dtype warnings; behavior is unchanged.
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", category=pd.errors.DtypeWarning)
                df = pd.read_csv(file_path, low_memory=False)
        except Exception as e:
            file_path.unlink()
            raise ValueError(f"Invalid CSV: {str(e)}")

        if df.empty:
            file_path.unlink()
            raise ValueError("CSV is empty")

        # Generate fingerprint
        fingerprint = generate_fingerprint(df, filename)

        # Create metadata
        metadata = DatasetMetadata(
            dataset_id=str(uuid.uuid4()),
            name=filename,
            type=dataset_type,
            file_path=str(file_path),
            fingerprint=fingerprint,
            row_count=len(df),
            column_count=len(df.columns)
        )

        logger.info("upload_complete", rows=len(df), cols=len(df.columns))

        return file_path, metadata

# Global instance
upload_handler = UploadHandler()
