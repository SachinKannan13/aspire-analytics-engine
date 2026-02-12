"""
Enhanced Web UI Routes - Browser-based interface with dual data source support

Provides HTML interface for:
- CSV file upload
- Supabase connection
- Query interface
"""
from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from pathlib import Path
import pandas as pd
import hashlib
import uuid

from src.datasets.upload_handler import upload_handler
from src.datasets.multi_dataset_manager import dataset_manager
from src.datasets.schemas import DatasetMetadata, ColumnMetadata, DatasetType
from src.datasets.data_source_manager import unified_data_source_manager
from src.agent.agent import agent
from src.test_mode.session_manager import session_manager
from src.config.settings import settings
from src.utils.logger import get_logger

logger = get_logger(__name__)
router = APIRouter(tags=["Web UI Enhanced"])

# Enhanced HTML template with dual data source support
HOME_PAGE_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Data-Grounded Agent - Home</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }
        .container {
            max-width: 900px;
            margin: 0 auto;
            background: white;
            border-radius: 15px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.2);
            overflow: hidden;
        }
        .header {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 40px;
            text-align: center;
        }
        .header h1 {
            font-size: 2.5em;
            margin-bottom: 10px;
        }
        .header p {
            font-size: 1.2em;
            opacity: 0.9;
        }
        .content {
            padding: 40px;
        }
        .data-source-selector {
            display: flex;
            gap: 20px;
            margin-bottom: 30px;
        }
        .source-tab {
            flex: 1;
            padding: 15px;
            text-align: center;
            border: 2px solid #ddd;
            border-radius: 8px;
            cursor: pointer;
            transition: all 0.3s;
            background: #f9f9f9;
        }
        .source-tab:hover {
            border-color: #667eea;
            background: #f0f4ff;
        }
        .source-tab.active {
            border-color: #667eea;
            background: #667eea;
            color: white;
        }
        .source-tab .icon {
            font-size: 2em;
            margin-bottom: 10px;
        }
        .source-content {
            display: none;
            animation: fadeIn 0.3s;
        }
        .source-content.active {
            display: block;
        }
        @keyframes fadeIn {
            from { opacity: 0; transform: translateY(10px); }
            to { opacity: 1; transform: translateY(0); }
        }
        .upload-area {
            border: 2px dashed #667eea;
            border-radius: 8px;
            padding: 40px;
            text-align: center;
            background: #f9f9f9;
            margin: 20px 0;
        }
        .form-group {
            margin: 20px 0;
        }
        .form-group label {
            display: block;
            margin-bottom: 8px;
            font-weight: 600;
            color: #333;
        }
        .form-group input {
            width: 100%;
            padding: 12px;
            border: 2px solid #ddd;
            border-radius: 5px;
            font-size: 16px;
        }
        .form-group input:focus {
            border-color: #667eea;
            outline: none;
        }
        button {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 12px 30px;
            border: none;
            border-radius: 5px;
            font-size: 16px;
            cursor: pointer;
            transition: transform 0.2s;
            width: 100%;
        }
        button:hover {
            transform: translateY(-2px);
        }
        button:disabled {
            opacity: 0.6;
            cursor: not-allowed;
        }
        .status-message {
            padding: 15px;
            border-radius: 5px;
            margin: 20px 0;
            display: none;
        }
        .status-message.success {
            background: #e8f5e9;
            border-left: 4px solid #4CAF50;
            color: #2e7d32;
            display: block;
        }
        .status-message.error {
            background: #ffebee;
            border-left: 4px solid #f44336;
            color: #c62828;
            display: block;
        }
        .status-message.info {
            background: #e3f2fd;
            border-left: 4px solid #2196F3;
            color: #1565c0;
            display: block;
        }
        .info-box {
            background: #f0f4ff;
            padding: 20px;
            border-radius: 8px;
            margin: 20px 0;
        }
        .info-box h3 {
            color: #667eea;
            margin-bottom: 10px;
        }
        .info-box ul {
            list-style-position: inside;
            color: #666;
        }
        .query-button {
            background: linear-gradient(135deg, #4CAF50 0%, #45a049 100%);
            margin-top: 20px;
        }
        .hidden {
            display: none;
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🤖 Data-Grounded Agent</h1>
            <p>Employee Survey Analysis with AI</p>
        </div>

        <div class="content">
            <!-- Data Source Selector -->
            <div class="data-source-selector">
                <div class="source-tab active" onclick="switchSource('csv')">
                    <div class="icon">📁</div>
                    <div><strong>CSV Upload</strong></div>
                    <div><small>Local file</small></div>
                </div>
                <div class="source-tab" onclick="switchSource('supabase')">
                    <div class="icon">🗄️</div>
                    <div><strong>Supabase</strong></div>
                    <div><small>Database connection</small></div>
                </div>
            </div>

            <!-- Status Message -->
            <div id="statusMessage" class="status-message"></div>

            <!-- CSV Upload Source -->
            <div id="csv-source" class="source-content active">
                <div class="upload-area">
                    <h2>📤 Upload CSV File</h2>
                    <p style="color: #666; margin: 10px 0;">Upload your employee survey data</p>
                    <form id="csvForm" action="/upload" method="post" enctype="multipart/form-data">
                        <input type="file" name="file" accept=".csv" required style="margin: 20px 0;">
                        <br><br>
                        <button type="submit">Upload & Analyze</button>
                    </form>
                </div>

                <div class="info-box">
                    <h3>ℹ️ How CSV Upload Works</h3>
                    <ul>
                        <li>Upload your employee survey CSV file</li>
                        <li>Data is automatically cleaned and analyzed</li>
                        <li>Ready for natural language queries</li>
                        <li>Supports multi-dataset analysis</li>
                    </ul>
                </div>
            </div>

            <!-- Supabase Connection Source -->
            <div id="supabase-source" class="source-content">
                <div class="form-group">
                    <label for="companyName">Company Name</label>
                    <input
                        type="text"
                        id="companyName"
                        placeholder="e.g., Aspire, TechCorp"
                        required
                    >
                    <small style="color: #666;">This will be used as the Supabase table name</small>
                </div>

                <button onclick="connectSupabase()" id="connectBtn">
                    Connect to Supabase
                </button>

                <div class="info-box">
                    <h3>ℹ️ How Supabase Connection Works</h3>
                    <ul>
                        <li>Enter your company name (matches Supabase table)</li>
                        <li>Data is fetched automatically from database</li>
                        <li>Smart caching: only fetches when company changes</li>
                        <li>All APP 2 features work with Supabase data</li>
                    </ul>
                </div>
            </div>

            <!-- Query Button (shown after data is loaded) -->
            <div id="queryButton" class="hidden">
                <a href="/query">
                    <button class="query-button">
                        💬 Go to Query Interface →
                    </button>
                </a>
            </div>
        </div>
    </div>

    <script>
        function switchSource(source) {
            // Update tabs
            document.querySelectorAll('.source-tab').forEach(tab => {
                tab.classList.remove('active');
            });
            event.currentTarget.classList.add('active');

            // Update content
            document.querySelectorAll('.source-content').forEach(content => {
                content.classList.remove('active');
            });
            document.getElementById(source + '-source').classList.add('active');

            // Hide status message when switching
            document.getElementById('statusMessage').style.display = 'none';
        }

        async function connectSupabase() {
            const companyName = document.getElementById('companyName').value.trim();
            const connectBtn = document.getElementById('connectBtn');
            const statusMessage = document.getElementById('statusMessage');

            if (!companyName) {
                showStatus('Please enter a company name', 'error');
                return;
            }

            // Disable button
            connectBtn.disabled = true;
            connectBtn.textContent = 'Connecting...';

            try {
                const response = await fetch('/api/connect/supabase', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-API-Key': 'web_ui_internal'
                    },
                    body: JSON.stringify({
                        session_id: 'web_session',
                        company_name: companyName
                    })
                });

                const data = await response.json();

                if (response.ok) {
                    showStatus(
                        `✅ Connected! Loaded ${data.dataset.rows.toLocaleString()} rows, ${data.dataset.columns} columns`,
                        'success'
                    );
                    // Show query button
                    document.getElementById('queryButton').classList.remove('hidden');
                } else {
                    showStatus(`❌ Error: ${data.detail}`, 'error');
                }
            } catch (error) {
                showStatus(`❌ Connection failed: ${error.message}`, 'error');
            } finally {
                // Re-enable button
                connectBtn.disabled = false;
                connectBtn.textContent = 'Connect to Supabase';
            }
        }

        function showStatus(message, type) {
            const statusMessage = document.getElementById('statusMessage');
            statusMessage.textContent = message;
            statusMessage.className = 'status-message ' + type;
            statusMessage.style.display = 'block';
        }
    </script>
</body>
</html>
"""


@router.get("/", response_class=HTMLResponse)
async def home():
    """Enhanced home page with dual data source support"""
    return HTMLResponse(content=HOME_PAGE_HTML)


# Keep existing query interface
QUERY_PAGE_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Query Interface</title>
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
        <a href="/" class="back-link">← Back to Home</a>
        <h1>💬 Query Your Data</h1>
        <p>Ask questions about your data in natural language</p>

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


@router.get("/query", response_class=HTMLResponse)
async def query_page():
    """Query interface page"""
    return HTMLResponse(content=QUERY_PAGE_HTML)
