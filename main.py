"""
FastAPI application — serves the document digitization pipeline & Human Review UI.

Endpoints:
    POST /api/upload                       — Upload a document, run full pipeline
    GET  /api/documents                    — List all processed documents
    GET  /api/documents/{doc_id}            — Get results for a specific document
    GET  /api/documents/{doc_id}/image/{page_num} — Serve page scan image
    GET  /api/documents/{doc_id}/review    — Get review payload for document
    POST /api/documents/{doc_id}/review    — Submit human verification corrections & structured fields
    GET  /api/documents/{doc_id}/export/json  — Export document details as JSON
    GET  /api/documents/{doc_id}/export/csv   — Export word-by-word list as CSV (UTF-8 with BOM)
    GET  /api/documents/{doc_id}/export/excel — Export details as multi-sheet Excel
    GET  /api/documents/export/excel          — Export summary of all documents as Excel
    GET  /api/health                       — Health check
    GET  /                                 — Simple upload form with export buttons
    GET  /review/{doc_id}                  — Split-screen Human-in-the-Loop Review UI
"""

import json
import logging
from pathlib import Path

from fastapi import FastAPI, File, UploadFile, HTTPException, Response, Request
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from pydantic import BaseModel

import config
from pipeline import process_document
from exports.exporter import (
    export_document_json,
    export_document_csv,
    export_document_excel,
    export_batch_excel,
)
from review_ui.review import (
    get_review_payload,
    save_verified_document,
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)-25s | %(levelname)-5s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

# --- FastAPI App ---
app = FastAPI(
    title="Document Digitization System",
    description="Scan → Preprocess → OCR → Classify → Review → Export pipeline for Marathi/Devanagari documents",
    version="0.4.0 (Milestone 4)",
)


class ReviewSubmission(BaseModel):
    full_text: str
    structured_fields: dict = {}
    notes: str = ""
    page_num: int = 1


# --- Upload Form (GET /) ---
UPLOAD_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Document Digitization — Upload & Export</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }

        body {
            font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
            background: linear-gradient(135deg, #0f0c29, #302b63, #24243e);
            min-height: 100vh;
            display: flex;
            align-items: center;
            justify-content: center;
            color: #e0e0e0;
        }

        .container {
            background: rgba(255, 255, 255, 0.05);
            backdrop-filter: blur(20px);
            border: 1px solid rgba(255, 255, 255, 0.1);
            border-radius: 24px;
            padding: 48px;
            max-width: 640px;
            width: 90%;
            box-shadow: 0 25px 50px rgba(0, 0, 0, 0.4);
        }

        h1 {
            font-size: 1.8rem;
            font-weight: 700;
            margin-bottom: 8px;
            background: linear-gradient(135deg, #667eea, #764ba2);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }

        .subtitle {
            color: #9ca3af;
            margin-bottom: 32px;
            font-size: 0.95rem;
        }

        .upload-area {
            border: 2px dashed rgba(102, 126, 234, 0.4);
            border-radius: 16px;
            padding: 48px 24px;
            text-align: center;
            transition: all 0.3s ease;
            cursor: pointer;
            margin-bottom: 24px;
            position: relative;
        }

        .upload-area:hover, .upload-area.drag-over {
            border-color: #667eea;
            background: rgba(102, 126, 234, 0.08);
        }

        .upload-area svg {
            width: 48px;
            height: 48px;
            margin-bottom: 16px;
            color: #667eea;
        }

        .upload-area p {
            color: #9ca3af;
            font-size: 0.9rem;
        }

        .upload-area .formats {
            font-size: 0.8rem;
            color: #6b7280;
            margin-top: 8px;
        }

        input[type="file"] {
            position: absolute;
            top: 0; left: 0;
            width: 100%; height: 100%;
            opacity: 0;
            cursor: pointer;
        }

        .btn {
            width: 100%;
            padding: 14px 28px;
            background: linear-gradient(135deg, #667eea, #764ba2);
            color: white;
            border: none;
            border-radius: 12px;
            font-size: 1rem;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.3s ease;
            letter-spacing: 0.3px;
        }

        .btn:hover { transform: translateY(-2px); box-shadow: 0 8px 25px rgba(102, 126, 234, 0.4); }
        .btn:disabled { opacity: 0.5; cursor: not-allowed; transform: none; }

        .status {
            margin-top: 24px;
            padding: 16px;
            border-radius: 12px;
            display: none;
            font-size: 0.9rem;
            line-height: 1.6;
        }

        .status.loading {
            display: block;
            background: rgba(102, 126, 234, 0.1);
            border: 1px solid rgba(102, 126, 234, 0.3);
        }

        .status.success {
            display: block;
            background: rgba(52, 211, 153, 0.1);
            border: 1px solid rgba(52, 211, 153, 0.3);
        }

        .status.error {
            display: block;
            background: rgba(239, 68, 68, 0.1);
            border: 1px solid rgba(239, 68, 68, 0.3);
            color: #fca5a5;
        }

        .doc-meta {
            margin-top: 12px;
            padding: 12px;
            background: rgba(102, 126, 234, 0.1);
            border: 1px solid rgba(102, 126, 234, 0.3);
            border-radius: 10px;
            font-size: 0.9rem;
            color: #c7d2fe;
            display: none;
        }

        .result-text {
            margin-top: 16px;
            padding: 16px;
            background: rgba(0, 0, 0, 0.3);
            border-radius: 8px;
            max-height: 200px;
            overflow-y: auto;
            white-space: pre-wrap;
            font-family: 'Consolas', 'Courier New', monospace;
            font-size: 0.85rem;
            line-height: 1.5;
            display: none;
        }

        .stats {
            display: grid;
            grid-template-columns: repeat(2, 1fr);
            gap: 12px;
            margin-top: 16px;
        }

        .stat-card {
            background: rgba(255, 255, 255, 0.05);
            padding: 12px;
            border-radius: 8px;
            text-align: center;
        }

        .stat-card .value {
            font-size: 1.3rem;
            font-weight: 700;
            color: #667eea;
        }

        .stat-card .label {
            font-size: 0.75rem;
            color: #9ca3af;
            margin-top: 4px;
        }

        .filename-display {
            margin-bottom: 16px;
            padding: 8px 12px;
            background: rgba(102, 126, 234, 0.1);
            border-radius: 8px;
            font-size: 0.85rem;
            display: none;
            color: #a5b4fc;
        }

        .actions-panel {
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 8px;
            margin-top: 16px;
        }

        .action-btn {
            display: flex;
            align-items: center;
            justify-content: center;
            padding: 10px 4px;
            background: rgba(255, 255, 255, 0.08);
            border: 1px solid rgba(255, 255, 255, 0.15);
            border-radius: 10px;
            color: #a5b4fc;
            text-decoration: none;
            font-size: 0.8rem;
            font-weight: 600;
            transition: all 0.2s ease;
        }

        .action-btn:hover {
            background: rgba(102, 126, 234, 0.15);
            border-color: #667eea;
            color: white;
            transform: translateY(-1px);
        }

        .action-btn.review {
            background: linear-gradient(135deg, #10b981, #059669);
            color: white;
            border: none;
        }

        .action-btn.review:hover {
            box-shadow: 0 4px 15px rgba(16, 185, 129, 0.4);
        }

        .batch-container {
            margin-top: 32px;
            text-align: center;
            border-top: 1px solid rgba(255, 255, 255, 0.1);
            padding-top: 20px;
        }

        .batch-btn {
            display: inline-block;
            color: #9ca3af;
            text-decoration: none;
            font-size: 0.85rem;
            border-bottom: 1px dashed #6b7280;
            padding-bottom: 2px;
            transition: all 0.2s ease;
        }

        .batch-btn:hover {
            color: #667eea;
            border-color: #667eea;
        }

        @keyframes pulse {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.5; }
        }

        .loading-text { animation: pulse 1.5s ease-in-out infinite; }
    </style>
</head>
<body>
    <div class="container">
        <h1>📄 Document Digitization</h1>
        <p class="subtitle">Upload a scanned document to extract, review, and export text</p>

        <form id="uploadForm">
            <div class="upload-area" id="dropZone">
                <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.5">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5m-13.5-9L12 3m0 0l4.5 4.5M12 3v13.5" />
                </svg>
                <p>Drop your document here or click to browse</p>
                <p class="formats">Supports: JPG, PNG, PDF (multi-page)</p>
                <input type="file" id="fileInput" name="file" accept=".jpg,.jpeg,.png,.pdf,.bmp,.tiff,.tif" />
            </div>

            <div class="filename-display" id="filenameDisplay"></div>
            <button type="submit" class="btn" id="submitBtn" disabled>Upload & Process</button>
        </form>

        <div class="status" id="status"></div>

        <div class="doc-meta" id="docMeta"></div>

        <div class="stats" id="stats" style="display:none">
            <div class="stat-card"><div class="value" id="statWords">—</div><div class="label">Words</div></div>
            <div class="stat-card"><div class="value" id="statConfidence">—</div><div class="label">Avg Confidence</div></div>
            <div class="stat-card"><div class="value" id="statPages">—</div><div class="label">Pages</div></div>
            <div class="stat-card"><div class="value" id="statTime">—</div><div class="label">Processing Time</div></div>
        </div>

        <div class="actions-panel" id="actionsPanel" style="display:none">
            <a id="btnReview" href="#" class="action-btn review">🔍 Human Review</a>
            <a id="btnJson" href="#" class="action-btn" download>📥 JSON</a>
            <a id="btnCsv" href="#" class="action-btn" download>📥 CSV</a>
            <a id="btnExcel" href="#" class="action-btn" download>📥 Excel</a>
        </div>

        <div class="result-text" id="resultText"></div>

        <div class="batch-container">
            <a href="/api/documents/export/excel" class="batch-btn" download>📋 Download Repository Batch Summary (Excel)</a>
        </div>
    </div>

    <script>
        const form = document.getElementById('uploadForm');
        const fileInput = document.getElementById('fileInput');
        const submitBtn = document.getElementById('submitBtn');
        const status = document.getElementById('status');
        const docMeta = document.getElementById('docMeta');
        const resultText = document.getElementById('resultText');
        const stats = document.getElementById('stats');
        const actionsPanel = document.getElementById('actionsPanel');
        const filenameDisplay = document.getElementById('filenameDisplay');
        const dropZone = document.getElementById('dropZone');

        fileInput.addEventListener('change', () => {
            if (fileInput.files.length > 0) {
                submitBtn.disabled = false;
                filenameDisplay.textContent = '📎 ' + fileInput.files[0].name;
                filenameDisplay.style.display = 'block';
            }
        });

        dropZone.addEventListener('dragover', (e) => { e.preventDefault(); dropZone.classList.add('drag-over'); });
        dropZone.addEventListener('dragleave', () => dropZone.classList.remove('drag-over'));
        dropZone.addEventListener('drop', (e) => {
            e.preventDefault();
            dropZone.classList.remove('drag-over');
            fileInput.files = e.dataTransfer.files;
            fileInput.dispatchEvent(new Event('change'));
        });

        form.addEventListener('submit', async (e) => {
            e.preventDefault();
            if (!fileInput.files.length) return;

            submitBtn.disabled = true;
            status.className = 'status loading';
            status.innerHTML = '<span class="loading-text">⏳ Processing document... This may take 10-30 seconds.</span>';
            docMeta.style.display = 'none';
            resultText.style.display = 'none';
            stats.style.display = 'none';
            actionsPanel.style.display = 'none';

            const formData = new FormData();
            formData.append('file', fileInput.files[0]);

            try {
                const response = await fetch('/api/upload', { method: 'POST', body: formData });
                const data = await response.json();

                if (!response.ok) {
                    throw new Error(data.detail || 'Upload failed');
                }

                status.className = 'status success';
                status.innerHTML = `✅ <strong>${data.doc_id}</strong> processed successfully!`;

                // Show classification meta
                if (data.classification) {
                    docMeta.innerHTML = `🏷️ <strong>Document Type:</strong> ${data.classification.template_name} (${data.classification.template_name_mr}) — Confidence: ${(data.classification.confidence * 100).toFixed(0)}%`;
                    docMeta.style.display = 'block';
                }

                // Show stats
                const s = data.summary;
                document.getElementById('statWords').textContent = s.total_words;
                document.getElementById('statConfidence').textContent = (s.overall_avg_confidence * 100).toFixed(1) + '%';
                document.getElementById('statPages').textContent = data.page_count;
                document.getElementById('statTime').textContent = s.processing_time_seconds + 's';
                stats.style.display = 'grid';

                // Setup action links
                const docId = data.doc_id;
                document.getElementById('btnReview').href = `/review/${docId}`;
                document.getElementById('btnJson').href = `/api/documents/${docId}/export/json`;
                document.getElementById('btnCsv').href = `/api/documents/${docId}/export/csv`;
                document.getElementById('btnExcel').href = `/api/documents/${docId}/export/excel`;
                actionsPanel.style.display = 'grid';

                resultText.textContent = s.combined_text || '(No text extracted)';
                resultText.style.display = 'block';

            } catch (err) {
                status.className = 'status error';
                status.textContent = '❌ Error: ' + err.message;
            } finally {
                submitBtn.disabled = false;
            }
        });
    </script>
</body>
</html>
"""


# --- Review Interface HTML (GET /review/{doc_id}) ---
REVIEW_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Human-in-the-Loop Review — {{DOC_ID}}</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }

        body {
            font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
            background: #0f0c29;
            color: #e0e0e0;
            height: 100vh;
            display: flex;
            flex-direction: column;
            overflow: hidden;
        }

        header {
            height: 60px;
            background: rgba(255, 255, 255, 0.05);
            backdrop-filter: blur(15px);
            border-bottom: 1px solid rgba(255, 255, 255, 0.1);
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 0 24px;
        }

        .header-title {
            display: flex;
            align-items: center;
            gap: 12px;
            font-size: 1.05rem;
            font-weight: 600;
        }

        .badge {
            font-size: 0.75rem;
            padding: 4px 10px;
            border-radius: 20px;
            font-weight: 600;
        }

        .badge-verified { background: rgba(16, 185, 129, 0.2); color: #34d399; border: 1px solid rgba(16, 185, 129, 0.4); }
        .badge-pending { background: rgba(245, 158, 11, 0.2); color: #fbbf24; border: 1px solid rgba(245, 158, 11, 0.4); }

        .type-pill {
            background: rgba(102, 126, 234, 0.2);
            color: #a5b4fc;
            padding: 4px 12px;
            border-radius: 12px;
            font-size: 0.8rem;
            border: 1px solid rgba(102, 126, 234, 0.4);
        }

        .header-actions {
            display: flex;
            align-items: center;
            gap: 12px;
        }

        .btn-header {
            padding: 8px 16px;
            background: rgba(255, 255, 255, 0.1);
            border: 1px solid rgba(255, 255, 255, 0.2);
            color: white;
            border-radius: 8px;
            text-decoration: none;
            font-size: 0.85rem;
            transition: all 0.2s ease;
        }

        .btn-header:hover { background: rgba(255, 255, 255, 0.2); }

        .btn-save {
            background: linear-gradient(135deg, #10b981, #059669);
            border: none;
            font-weight: 600;
            cursor: pointer;
        }

        .btn-save:hover { box-shadow: 0 4px 15px rgba(16, 185, 129, 0.4); }

        .workspace {
            display: flex;
            flex: 1;
            height: calc(100vh - 60px);
        }

        .scan-container {
            flex: 1;
            background: #1a1636;
            border-right: 1px solid rgba(255, 255, 255, 0.1);
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            position: relative;
            overflow: auto;
            padding: 24px;
        }

        .scan-image {
            max-width: 100%;
            max-height: 100%;
            object-fit: contain;
            border-radius: 8px;
            box-shadow: 0 10px 30px rgba(0,0,0,0.5);
            transition: transform 0.2s ease;
        }

        .zoom-controls {
            position: absolute;
            bottom: 16px;
            left: 16px;
            background: rgba(0,0,0,0.6);
            backdrop-filter: blur(10px);
            border-radius: 8px;
            display: flex;
            gap: 4px;
            padding: 4px;
            border: 1px solid rgba(255,255,255,0.1);
        }

        .zoom-btn {
            background: none;
            border: none;
            color: white;
            width: 32px;
            height: 32px;
            border-radius: 4px;
            cursor: pointer;
            font-weight: bold;
        }

        .zoom-btn:hover { background: rgba(255,255,255,0.2); }

        .edit-container {
            flex: 1;
            display: flex;
            flex-direction: column;
            background: #15122e;
            overflow: hidden;
        }

        .section-tabs {
            display: flex;
            border-bottom: 1px solid rgba(255, 255, 255, 0.1);
            background: rgba(0,0,0,0.2);
        }

        .tab {
            padding: 14px 20px;
            cursor: pointer;
            font-size: 0.85rem;
            color: #9ca3af;
            border-bottom: 2px solid transparent;
            font-weight: 500;
        }

        .tab.active {
            color: #667eea;
            border-color: #667eea;
            background: rgba(102, 126, 234, 0.05);
        }

        .tab-content {
            flex: 1;
            padding: 24px;
            overflow-y: auto;
            display: none;
        }

        .tab-content.active { display: block; }

        /* Form Editor for Structured Fields */
        .form-grid {
            display: grid;
            grid-template-columns: 1fr;
            gap: 16px;
        }

        .form-group {
            display: flex;
            flex-direction: column;
            gap: 6px;
        }

        .form-label {
            font-size: 0.85rem;
            color: #a5b4fc;
            font-weight: 600;
        }

        .form-input {
            padding: 10px 14px;
            background: rgba(0, 0, 0, 0.4);
            border: 1px solid rgba(255, 255, 255, 0.15);
            border-radius: 8px;
            color: white;
            font-size: 0.95rem;
            outline: none;
        }

        .form-input:focus {
            border-color: #667eea;
            box-shadow: 0 0 10px rgba(102, 126, 234, 0.3);
        }

        textarea.editor {
            width: 100%;
            height: calc(100vh - 220px);
            background: rgba(0, 0, 0, 0.4);
            border: 1px solid rgba(255, 255, 255, 0.15);
            border-radius: 12px;
            padding: 16px;
            color: #f3f4f6;
            font-family: 'Consolas', 'Segoe UI', monospace;
            font-size: 0.95rem;
            line-height: 1.6;
            resize: none;
            outline: none;
        }

        textarea.editor:focus {
            border-color: #667eea;
        }

        .confidence-legend {
            display: flex;
            gap: 16px;
            margin-bottom: 16px;
            font-size: 0.8rem;
        }

        .legend-item { display: flex; align-items: center; gap: 6px; }
        .dot { width: 10px; height: 10px; border-radius: 50%; }
        .dot-green { background: #10b981; }
        .dot-yellow { background: #f59e0b; }
        .dot-red { background: #ef4444; }

        .words-grid {
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
            align-content: flex-start;
        }

        .word-pill {
            padding: 6px 12px;
            border-radius: 8px;
            font-size: 0.85rem;
            display: inline-flex;
            align-items: center;
            gap: 8px;
            background: rgba(255, 255, 255, 0.05);
            border: 1px solid transparent;
        }

        .word-pill.high { border-color: rgba(16, 185, 129, 0.3); background: rgba(16, 185, 129, 0.08); color: #e0e0e0; }
        .word-pill.medium { border-color: rgba(245, 158, 11, 0.5); background: rgba(245, 158, 11, 0.15); color: #fef08a; font-weight: 600; }
        .word-pill.low { border-color: rgba(239, 68, 68, 0.6); background: rgba(239, 68, 68, 0.2); color: #fca5a5; font-weight: 700; }

        .conf-val { font-size: 0.7rem; opacity: 0.8; font-family: monospace; }

        .toast {
            position: fixed;
            bottom: 24px;
            right: 24px;
            padding: 14px 24px;
            background: rgba(16, 185, 129, 0.9);
            color: white;
            border-radius: 8px;
            font-size: 0.9rem;
            box-shadow: 0 10px 25px rgba(0,0,0,0.5);
            display: none;
            backdrop-filter: blur(10px);
        }
    </style>
</head>
<body>
    <header>
        <div class="header-title">
            <span>📄 Document: <strong>{{DOC_ID}}</strong></span>
            <span class="type-pill">🏷️ {{TEMPLATE_NAME}} ({{TEMPLATE_NAME_MR}})</span>
            <span class="badge {{VERIFIED_BADGE_CLASS}}" id="statusBadge">{{VERIFIED_STATUS_TEXT}}</span>
        </div>
        <div class="header-actions">
            <a href="/" class="btn-header">← Back to Upload</a>
            <a href="/api/documents/{{DOC_ID}}/export/excel" class="btn-header" download>📥 Export Excel</a>
            <button class="btn-header btn-save" onclick="saveVerification()">✅ Save & Approve</button>
        </div>
    </header>

    <div class="workspace">
        <!-- Left: Scan Image -->
        <div class="scan-container">
            <img src="/api/documents/{{DOC_ID}}/image/1" alt="Scan Image" class="scan-image" id="scanImg" />
            <div class="zoom-controls">
                <button class="zoom-btn" onclick="zoom(0.2)">+</button>
                <button class="zoom-btn" onclick="zoom(-0.2)">-</button>
                <button class="zoom-btn" onclick="resetZoom()">↺</button>
            </div>
        </div>

        <!-- Right: Verification Panel -->
        <div class="edit-container">
            <div class="section-tabs">
                <div class="tab active" onclick="switchTab('structuredTab', this)">📋 Structured Fields</div>
                <div class="tab" onclick="switchTab('textTab', this)">📝 Full Text Editor</div>
                <div class="tab" onclick="switchTab('confidenceTab', this)">🔍 Confidence Inspector</div>
            </div>

            <!-- Tab 1: Structured Fields -->
            <div class="tab-content active" id="structuredTab">
                <p style="margin-bottom: 16px; font-size: 0.85rem; color: #9ca3af;">
                    Extracted schema fields mapped from the scan. Edit and verify values below:
                </p>
                <div class="form-grid" id="structuredForm">
                    <!-- Dynamic schema inputs -->
                </div>
            </div>

            <!-- Tab 2: Full Text Editor -->
            <div class="tab-content" id="textTab">
                <p style="margin-bottom: 12px; font-size: 0.85rem; color: #9ca3af;">
                    Review and make inline corrections to the extracted raw text:
                </p>
                <textarea class="editor" id="fullTextEditor">{{FULL_TEXT}}</textarea>
            </div>

            <!-- Tab 3: Confidence Inspector -->
            <div class="tab-content" id="confidenceTab">
                <div class="confidence-legend">
                    <div class="legend-item"><div class="dot dot-green"></div><span>High (≥85%)</span></div>
                    <div class="legend-item"><div class="dot dot-yellow"></div><span>Medium (70-85%)</span></div>
                    <div class="legend-item"><div class="dot dot-red"></div><span>Low (<70%) — Check Scan</span></div>
                </div>
                <div class="words-grid" id="wordsGrid"></div>
            </div>
        </div>
    </div>

    <div class="toast" id="toast">✅ Corrections saved & approved!</div>

    <script>
        const docId = "{{DOC_ID}}";
        let zoomLevel = 1.0;
        let currentStructuredFields = {};

        function zoom(delta) {
            zoomLevel = Math.max(0.5, Math.min(3.0, zoomLevel + delta));
            document.getElementById('scanImg').style.transform = `scale(${zoomLevel})`;
        }

        function resetZoom() {
            zoomLevel = 1.0;
            document.getElementById('scanImg').style.transform = 'scale(1)';
        }

        function switchTab(tabId, el) {
            document.querySelectorAll('.tab-content').forEach(tc => tc.classList.remove('active'));
            document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
            document.getElementById(tabId).classList.add('active');
            el.classList.add('active');
        }

        async function loadReviewData() {
            try {
                const res = await fetch(`/api/documents/${docId}/review`);
                const data = await res.json();

                currentStructuredFields = data.structured_fields || {};

                // Render structured fields form
                const form = document.getElementById('structuredForm');
                form.innerHTML = '';

                if (Object.keys(currentStructuredFields).length === 0) {
                    form.innerHTML = '<p style="color: #9ca3af; font-style: italic;">No specific schema fields mapped for this document.</p>';
                } else {
                    for (const [key, meta] of Object.entries(currentStructuredFields)) {
                        const group = document.createElement('div');
                        group.className = 'form-group';
                        group.innerHTML = `
                            <label class="form-label">${meta.label_en || key} (${meta.label_mr || ''}):</label>
                            <input type="text" class="form-input" data-field="${key}" value="${meta.value || ''}" placeholder="Enter ${meta.label_en || key}..." />
                        `;
                        form.appendChild(group);
                    }
                }

                // Populate words grid
                const grid = document.getElementById('wordsGrid');
                grid.innerHTML = '';
                data.words.forEach(w => {
                    const pill = document.createElement('div');
                    pill.className = `word-pill ${w.level}`;
                    pill.innerHTML = `<span>${w.text}</span><span class="conf-val">${(w.confidence * 100).toFixed(0)}%</span>`;
                    grid.appendChild(pill);
                });

            } catch (err) {
                console.error("Failed to load review data", err);
            }
        }

        async function saveVerification() {
            const text = document.getElementById('fullTextEditor').value;

            // Collect structured field values from form
            const updatedStructured = JSON.parse(JSON.stringify(currentStructuredFields));
            document.querySelectorAll('#structuredForm input').forEach(input => {
                const fieldKey = input.getAttribute('data-field');
                if (fieldKey && updatedStructured[fieldKey]) {
                    updatedStructured[fieldKey].value = input.value;
                }
            });

            try {
                const res = await fetch(`/api/documents/${docId}/review`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        full_text: text,
                        structured_fields: updatedStructured,
                        page_num: 1,
                        notes: "Approved via Review UI"
                    })
                });

                const result = await res.json();

                if (res.ok) {
                    const toast = document.getElementById('toast');
                    toast.style.display = 'block';
                    setTimeout(() => toast.style.display = 'none', 3000);

                    const badge = document.getElementById('statusBadge');
                    badge.className = 'badge badge-verified';
                    badge.textContent = 'APPROVED';
                } else {
                    alert('Save failed: ' + result.detail);
                }
            } catch (err) {
                alert('Save failed: ' + err.message);
            }
        }

        loadReviewData();
    </script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
async def upload_form():
    """Serve the upload form for quick testing."""
    return UPLOAD_HTML


@app.get("/review/{doc_id}", response_class=HTMLResponse)
async def review_page(doc_id: str):
    """Serve the interactive split-screen Human Review UI with classification & field schema."""
    try:
        payload = get_review_payload(doc_id, page_num=1)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))

    is_verified = payload.get("is_verified", False)
    badge_class = "badge-verified" if is_verified else "badge-pending"
    badge_text = "APPROVED" if is_verified else "PENDING REVIEW"

    classification = payload.get("classification", {})
    t_name = classification.get("template_name", "Generic Document")
    t_name_mr = classification.get("template_name_mr", "सामान्य दस्तऐवज")

    html = REVIEW_HTML.replace("{{DOC_ID}}", doc_id)
    html = html.replace("{{TEMPLATE_NAME}}", t_name)
    html = html.replace("{{TEMPLATE_NAME_MR}}", t_name_mr)
    html = html.replace("{{FULL_TEXT}}", payload.get("full_text", ""))
    html = html.replace("{{VERIFIED_BADGE_CLASS}}", badge_class)
    html = html.replace("{{VERIFIED_STATUS_TEXT}}", badge_text)

    return html


@app.post("/api/upload")
async def upload_document(file: UploadFile = File(...)):
    """Upload a document (image/PDF), run the full pipeline, and return OCR results."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")

    ext = Path(file.filename).suffix.lower()
    if ext not in config.SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported format: '{ext}'. Supported: {sorted(config.SUPPORTED_EXTENSIONS)}"
        )

    file_bytes = await file.read()
    if len(file_bytes) == 0:
        raise HTTPException(status_code=400, detail="Empty file")

    logger.info(f"Received upload: {file.filename} ({len(file_bytes)} bytes)")

    try:
        result = process_document(file_bytes, file.filename)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception(f"Pipeline failed for {file.filename}")
        raise HTTPException(status_code=500, detail=f"Processing failed: {str(e)}")

    return JSONResponse(content=result)


@app.get("/api/documents")
async def list_documents():
    """List all processed documents (by scanning the ocr_output directory)."""
    ocr_dir = config.DATA_OCR_DIR
    documents = []

    if ocr_dir.exists():
        for doc_dir in sorted(ocr_dir.iterdir(), reverse=True):
            if doc_dir.is_dir() and doc_dir.name.startswith("doc_"):
                parsed_files = list(doc_dir.glob("*_parsed.json"))
                verified_files = list(doc_dir.glob("*_verified.json"))
                structured_files = list(doc_dir.glob("*_structured.json"))
                page_count = len(parsed_files)

                summary = {"word_count": 0, "avg_confidence": 0, "is_verified": len(verified_files) > 0}
                if parsed_files:
                    try:
                        with open(parsed_files[0], "r", encoding="utf-8") as f:
                            first_page = json.load(f)
                            summary["word_count"] = first_page.get("word_count", 0)
                            summary["avg_confidence"] = first_page.get("avg_confidence", 0)
                    except Exception:
                        pass

                classification = {"template_name": "Generic Document"}
                if structured_files:
                    try:
                        with open(structured_files[0], "r", encoding="utf-8") as sf:
                            classification = json.load(sf).get("classification", classification)
                    except Exception:
                        pass

                documents.append({
                    "doc_id": doc_dir.name,
                    "page_count": page_count,
                    "classification": classification,
                    "summary": summary,
                })

    return {"documents": documents, "total": len(documents)}


@app.get("/api/documents/{doc_id}")
async def get_document(doc_id: str):
    """Get OCR results for a specific document."""
    ocr_dir = config.DATA_OCR_DIR / doc_id
    if not ocr_dir.exists():
        raise HTTPException(status_code=404, detail=f"Document not found: {doc_id}")

    pages = []
    for parsed_file in sorted(ocr_dir.glob("*_parsed.json")):
        with open(parsed_file, "r", encoding="utf-8") as f:
            pages.append(json.load(f))

    if not pages:
        raise HTTPException(status_code=404, detail=f"No OCR data found for: {doc_id}")

    combined_text = "\n\n".join(p.get("full_text", "") for p in pages)
    total_words = sum(p.get("word_count", 0) for p in pages)
    confidences = [p["avg_confidence"] for p in pages if p.get("avg_confidence", 0) > 0]
    avg_conf = round(sum(confidences) / len(confidences), 4) if confidences else 0

    return {
        "doc_id": doc_id,
        "page_count": len(pages),
        "pages": pages,
        "summary": {
            "combined_text": combined_text,
            "total_words": total_words,
            "overall_avg_confidence": avg_conf,
        },
    }


@app.get("/api/documents/{doc_id}/image/{page_num}")
async def get_document_image(doc_id: str, page_num: int):
    """Serve the preprocessed scan image for the document page."""
    preprocessed_dir = config.DATA_PREPROCESSED_DIR / doc_id
    raw_dir = config.DATA_RAW_DIR / doc_id

    candidates = [
        preprocessed_dir / f"page_{page_num:03d}_clean.png",
        raw_dir / f"page_{page_num:03d}.png",
        raw_dir / "original.png",
        raw_dir / "original.jpg",
        raw_dir / "original.jpeg",
    ]

    for path in candidates:
        if path.exists():
            media_type = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
            return FileResponse(path, media_type=media_type)

    raise HTTPException(status_code=404, detail=f"Image not found for document {doc_id} page {page_num}")


@app.get("/api/documents/{doc_id}/review")
async def get_review_data(doc_id: str, page_num: int = 1):
    """Get review payload for document."""
    try:
        return get_review_payload(doc_id, page_num)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/api/documents/{doc_id}/review")
async def submit_review(doc_id: str, submission: ReviewSubmission):
    """Submit human verification corrections for document."""
    try:
        result = save_verified_document(
            doc_id,
            submission.page_num,
            {
                "full_text": submission.full_text,
                "structured_fields": submission.structured_fields,
                "notes": submission.notes
            }
        )
        return result
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.exception(f"Review submission failed for {doc_id}")
        raise HTTPException(status_code=500, detail=str(e))


# --- Export Routes ---

@app.get("/api/documents/{doc_id}/export/json")
async def get_document_export_json(doc_id: str):
    """Download single document metadata and text as a JSON file."""
    try:
        data = export_document_json(doc_id)
        return JSONResponse(
            content=data,
            headers={"Content-Disposition": f"attachment; filename={doc_id}.json"}
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.exception(f"JSON export failed for {doc_id}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/documents/{doc_id}/export/csv")
async def get_document_export_csv(doc_id: str):
    """Download single document word table as a CSV (UTF-8-SIG encoded)."""
    try:
        csv_bytes = export_document_csv(doc_id)
        return Response(
            content=csv_bytes,
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={doc_id}.csv"}
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.exception(f"CSV export failed for {doc_id}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/documents/{doc_id}/export/excel")
async def get_document_export_excel(doc_id: str):
    """Download single document detailed Excel file."""
    try:
        excel_bytes = export_document_excel(doc_id)
        return Response(
            content=excel_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename={doc_id}.xlsx"}
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.exception(f"Excel export failed for {doc_id}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/documents/export/excel")
async def get_batch_export_excel():
    """Download a batch export Excel sheet of all digitized documents."""
    try:
        excel_bytes = export_batch_excel()
        return Response(
            content=excel_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=digitization_batch_summary.xlsx"}
        )
    except Exception as e:
        logger.exception("Batch Excel export failed")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/health")
async def health_check():
    """Health check — confirms server is running and API key is configured."""
    api_key_set = bool(config.GOOGLE_API_KEY and config.GOOGLE_API_KEY != "your-api-key-here")
    return {
        "status": "ok",
        "api_key_configured": api_key_set,
        "confidence_threshold": config.CONFIDENCE_THRESHOLD,
        "data_dirs": {
            "raw": str(config.DATA_RAW_DIR),
            "preprocessed": str(config.DATA_PREPROCESSED_DIR),
            "ocr_output": str(config.DATA_OCR_DIR),
        },
    }
