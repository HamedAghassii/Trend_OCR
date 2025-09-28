\# Instagram Analytics OCR



Video processing system for extracting Instagram metrics.



\## Setup

1\. Install dependencies: `pip install -r requirements.txt`

2\. Copy `.env.example` to `.env` and add your keys

3\. Run: `uvicorn app.api.main:app --reload`



\## Features

\- Frame extraction from videos

\- ML-based frame classification

\- Instagram metrics extraction using Gemini API

\- Web interface with authentication



\## Project Structure

\- `app/core/` - Core processing modules

\- `app/api/` - FastAPI server

\- `app/static/` - Frontend files

\- `models/` - ML models

\- `data/` - Processing directories

