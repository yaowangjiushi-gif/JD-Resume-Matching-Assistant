$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
.\.venv\Scripts\streamlit.exe run app.py --server.port 8501 --server.headless true --browser.gatherUsageStats false
