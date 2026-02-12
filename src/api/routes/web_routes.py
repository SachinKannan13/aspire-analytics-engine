"""
Web UI Routes - Browser-based interface

Provides HTML interface for:
- CSV file upload
- Query interface
"""
from fastapi import APIRouter, UploadFile, File
from fastapi.responses import HTMLResponse
from pathlib import Path

from src.datasets.upload_handler import upload_handler
from src.datasets.multi_dataset_manager import dataset_manager
from src.datasets.schemas import DatasetType
from src.agent.agent import agent
from src.test_mode.session_manager import session_manager
from src.utils.logger import get_logger

logger = get_logger(__name__)
router = APIRouter(tags=["Web UI"])

# HTML template inline (no need for external files)
UPLOAD_PAGE_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>House Agent V2 - CSV Upload</title>
    <style>
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            max-width: 800px;
            margin: 50px auto;
            padding: 20px;
            background: #f5f5f5;
        }
        .container {
            background: white;
            padding: 40px;
            border-radius: 10px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        }
        h1 {
            color: #333;
            margin-bottom: 10px;
        }
        .subtitle {
            color: #666;
            margin-bottom: 30px;
        }
        .upload-area {
            border: 2px dashed #4CAF50;
            border-radius: 8px;
            padding: 40px;
            text-align: center;
            background: #f9f9f9;
            margin: 20px 0;
        }
        input[type="file"] {
            margin: 20px 0;
        }
        button {
            background: #4CAF50;
            color: white;
            padding: 12px 30px;
            border: none;
            border-radius: 5px;
            font-size: 16px;
            cursor: pointer;
            transition: background 0.3s;
        }
        button:hover {
            background: #45a049;
        }
        .info {
            background: #e3f2fd;
            padding: 15px;
            border-radius: 5px;
            margin: 20px 0;
            border-left: 4px solid #2196F3;
        }
        .success {
            background: #e8f5e9;
            padding: 15px;
            border-radius: 5px;
            margin: 20px 0;
            border-left: 4px solid #4CAF50;
        }
        .current-file {
            background: #fff3e0;
            padding: 15px;
            border-radius: 5px;
            margin: 20px 0;
            border-left: 4px solid #FF9800;
        }
        .btn-query {
            background: #2196F3;
            margin-left: 10px;
        }
        .btn-query:hover {
            background: #1976D2;
        }
    </style>
</head>
<body>
    <div class="container">
        <h1>🏠 House Agent V2</h1>
        <p class="subtitle">Employee Survey Analysis System</p>

        {% if current_file %}
        <div class="current-file">
            <strong>📁 Current CSV:</strong> {{ current_file }}<br>
            <small>Uploading a new file will replace this one</small>
        </div>
        {% endif %}

        {% if message %}
        <div class="success">
            ✅ {{ message }}
        </div>
        {% endif %}

        <div class="upload-area">
            <h2>📤 Upload CSV File</h2>
            <form action="/upload" method="post" enctype="multipart/form-data">
                <input type="file" name="file" accept=".csv" required>
                <br><br>
                <button type="submit">Upload & Analyze</button>
            </form>
        </div>

        <div class="info">
            <strong>ℹ️ How it works:</strong><br>
            1. Upload your employee survey CSV file<br>
            2. Old file will be automatically deleted<br>
            3. New file will be analyzed and ready for queries<br>
            4. Use the API to ask questions about your data
        </div>

        {% if current_file %}
        <div style="text-align: center; margin-top: 30px;">
            <a href="/query"><button class="btn-query">Go to Query Interface →</button></a>
        </div>
        {% endif %}
    </div>
</body>
</html>
"""

QUERY_PAGE_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>House Agent V2 - Query</title>
    <style>
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            max-width: 1000px;
            margin: 30px auto;
            padding: 20px;
            background: #f5f5f5;
        }
        .container {
            background: white;
            padding: 40px;
            border-radius: 10px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        }
        h1 {
            color: #333;
            margin-bottom: 10px;
        }
        .query-box {
            margin: 30px 0;
        }
        textarea {
            width: 100%;
            padding: 15px;
            border: 2px solid #ddd;
            border-radius: 5px;
            font-size: 16px;
            font-family: inherit;
            resize: vertical;
        }
        button {
            background: #4CAF50;
            color: white;
            padding: 12px 30px;
            border: none;
            border-radius: 5px;
            font-size: 16px;
            cursor: pointer;
            margin-top: 10px;
        }
        button:hover {
            background: #45a049;
        }
        .result {
            background: #f9f9f9;
            padding: 20px;
            border-radius: 5px;
            margin-top: 20px;
            border-left: 4px solid #4CAF50;
            white-space: pre-wrap;
        }
        .back-link {
            display: inline-block;
            margin-bottom: 20px;
            color: #2196F3;
            text-decoration: none;
        }
        .back-link:hover {
            text-decoration: underline;
        }
    </style>
</head>
<body>
    <div class="container">
        <a href="/" class="back-link">← Back to Upload</a>
        <h1>💬 Query Your Data</h1>
        <p>Ask questions about your employee survey data in natural language</p>

        <div class="query-box">
            <form id="queryForm">
                <textarea
                    name="question"
                    rows="4"
                    placeholder="Example: What insights can you derive for Career lever?"
                    required
                ></textarea>
                <br>
                <button type="submit">Ask Question</button>
            </form>
        </div>

        <div id="result" style="display: none;">
            <h3>Answer:</h3>
            <div class="result" id="resultContent"></div>
        </div>
    </div>

    <script>
        document.getElementById('queryForm').addEventListener('submit', async (e) => {
            e.preventDefault();
            const question = e.target.question.value;

            // Show loading
            const resultDiv = document.getElementById('result');
            const resultContent = document.getElementById('resultContent');
            resultDiv.style.display = 'block';
            resultContent.textContent = 'Thinking...';

            try {
                const response = await fetch('/api/query', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-API-Key': 'web_ui_internal'
                    },
                    body: JSON.stringify({
                        session_id: 'web_session',
                        question: question,
                        response_format: 'text'
                    })
                });

                const data = await response.json();
                resultContent.textContent = data.answer || 'No response';
            } catch (error) {
                resultContent.textContent = 'Error: ' + error.message;
            }
        });
    </script>
</body>
</html>
"""


@router.get("/", response_class=HTMLResponse)
async def home():
    """Home page with CSV upload interface"""
    # Check if there's a current file
    production_path = Path("uploads/production/input.csv")
    current_file = production_path.name if production_path.exists() else None

    # Render template
    from jinja2 import Template
    template = Template(UPLOAD_PAGE_HTML)
    html = template.render(current_file=current_file, message=None)

    return HTMLResponse(content=html)


@router.post("/upload", response_class=HTMLResponse)
async def upload_csv(file: UploadFile = File(...)):
    """
    Upload CSV file via web interface.
    Automatically deletes old CSV before uploading new one.
    """
    logger.info("web_upload_started", filename=file.filename)

    try:
        # Create production folder
        production_folder = Path("uploads/production")
        production_folder.mkdir(parents=True, exist_ok=True)

        # Save new file (will overwrite if exists)
        file_path = production_folder / "input.csv"

        # Read file content into memory first
        content = await file.read()

        # Write to disk (overwrites if exists)
        with open(file_path, "wb") as f:
            f.write(content)

        logger.info("csv_uploaded", filename=file.filename, path=str(file_path))

        # Load and validate CSV with proper analysis
        import pandas as pd
        import hashlib
        import uuid
        from src.datasets.schemas import DatasetMetadata, ColumnMetadata, DatasetType

        df = pd.read_csv(file_path)

        # Generate fingerprint for the CSV
        fingerprint = hashlib.md5(content).hexdigest()

        # Analyze each column
        columns_metadata = []
        for col in df.columns:
            col_data = df[col]

            # Determine if column is an identifier (high uniqueness)
            unique_ratio = col_data.nunique() / len(df) if len(df) > 0 else 0
            is_identifier = unique_ratio > 0.95

            # Get sample values (handle different data types)
            sample_vals = col_data.head(5).tolist()

            columns_metadata.append(ColumnMetadata(
                name=str(col).strip(),
                dtype=str(col_data.dtype),
                is_identifier=is_identifier,
                unique_count=int(col_data.nunique()),
                sample_values=sample_vals
            ))

        # Create or get production session
        sessions = [s for s in session_manager.sessions.values() if s.session_id == "web_session"]
        if not sessions:
            session = session_manager.create_session()
            session.session_id = "web_session"  # Fixed session ID for web uploads
            session.storage_path = str(production_folder)
        else:
            session = sessions[0]

        # Create metadata with proper structure
        metadata = DatasetMetadata(
            dataset_id=str(uuid.uuid4()),
            name=file.filename,  # Use original filename
            type=DatasetType.INPUT,
            file_path=str(file_path),
            fingerprint=fingerprint,
            row_count=len(df),
            column_count=len(df.columns),
            columns=columns_metadata
        )

        # Clear old datasets and add new one
        session.uploaded_datasets.clear()
        session.uploaded_datasets[metadata.dataset_id] = metadata
        session.dataset_count = 1

        # Process datasets (this analyzes and stores the data)
        context = await dataset_manager.process_datasets(
            session.uploaded_datasets,
            "web_session"
        )
        session.context = context
        session_manager.update_session(session)

        # Log what was stored
        logger.info("csv_processed",
                   filename=metadata.name,
                   rows=metadata.row_count,
                   columns=metadata.column_count,
                   identifier_columns=[c.name for c in columns_metadata if c.is_identifier])

        # Render success page
        from jinja2 import Template
        template = Template(UPLOAD_PAGE_HTML)

        # Create detailed success message
        identifier_cols = [c.name for c in columns_metadata if c.is_identifier]
        success_msg = f"Successfully uploaded {metadata.name}<br>"
        success_msg += f"📊 {metadata.row_count:,} rows, {metadata.column_count} columns<br>"
        if identifier_cols:
            success_msg += f"🔑 Identifiers: {', '.join(identifier_cols)}"

        html = template.render(
            current_file=metadata.name,
            message=success_msg
        )

        return HTMLResponse(content=html)

    except Exception as e:
        logger.error("web_upload_failed", error=str(e))
        from jinja2 import Template
        template = Template(UPLOAD_PAGE_HTML)
        html = template.render(
            current_file=None,
            message=f"Upload failed: {str(e)}"
        )
        return HTMLResponse(content=html)


@router.get("/query", response_class=HTMLResponse)
async def query_page():
    """Query interface page"""
    return HTMLResponse(content=QUERY_PAGE_HTML)
