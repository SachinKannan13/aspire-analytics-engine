from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from src.api.routes import test_routes, api_routes, web_routes_enhanced
from src.utils.logger import setup_logging
from src.config.settings import settings

# Setup logging
setup_logging()

# Create app
app = FastAPI(
    title="Data-Grounded Agent API",
    description="Multi-dataset employee survey analysis with autonomous error recovery",
    version="2.0.0"
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include enhanced web UI routes (browser interface with Supabase support)
app.include_router(web_routes_enhanced.router)

# Include routes
if settings.ENABLE_TEST_MODE:
    app.include_router(test_routes.router)

# Include enhanced API routes (always enabled)
app.include_router(api_routes.router)

@app.get("/")
async def root():
    return {
        "name": "Data-Grounded Agent API",
        "version": "2.0.0",
        "test_mode_enabled": settings.ENABLE_TEST_MODE,
        "features": [
            "Web UI for CSV upload",
            "Supabase database integration",
            "Browser-based query interface",
            "Multi-dataset analysis",
            "Autonomous error recovery",
            "Semantic caching",
            "Web research integration",
            "Batch upload API",
            "Structured API responses",
            "Webhook callbacks",
            "Smart company-based data caching"
        ],
        "supabase_enabled": settings.ENABLE_SUPABASE,
        "web_interface": "Open http://localhost:8000 in your browser"
    }

@app.get("/health")
async def health():
    return {"status": "healthy"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
