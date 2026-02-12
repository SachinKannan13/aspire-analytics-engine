"""
Simple startup script for the agent
"""
import uvicorn
import sys

# Add src to path
sys.path.insert(0, ".")

if __name__ == "__main__":
    uvicorn.run(
        "src.api.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )
