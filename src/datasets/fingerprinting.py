import hashlib
import pandas as pd
from typing import Dict

def generate_fingerprint(df: pd.DataFrame, filename: str) -> str:
    """Generate unique fingerprint for dataset"""
    components = [
        filename,
        f"shape:{df.shape[0]}x{df.shape[1]}",
        f"columns:{','.join(df.columns)}",
    ]

    # Add sample data hash
    if len(df) > 0:
        sample = df.head(min(100, len(df))).to_csv(index=False)
        sample_hash = hashlib.md5(sample.encode()).hexdigest()[:16]
        components.append(f"sample:{sample_hash}")

    fingerprint_str = "|".join(components)
    return hashlib.sha256(fingerprint_str.encode()).hexdigest()

def generate_combined_fingerprint(fingerprints: Dict[str, str]) -> str:
    """Combine multiple dataset fingerprints"""
    combined = "|".join(f"{k}:{v}" for k, v in sorted(fingerprints.items()))
    return hashlib.sha256(combined.encode()).hexdigest()
