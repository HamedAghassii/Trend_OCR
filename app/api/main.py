from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import os
from dotenv import load_dotenv
from pathlib import Path

# Load environment variables
load_dotenv()

app = FastAPI(title="Instagram Analytics API")

# Get Supabase credentials from environment
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY")

# Debug: Check what we're actually getting
print(f"Raw ANON KEY from env: '{SUPABASE_ANON_KEY}'")
print(f"First 10 chars: '{SUPABASE_ANON_KEY[:10] if SUPABASE_ANON_KEY else 'None'}'")
print(f"Key starts with 'eyJ': {SUPABASE_ANON_KEY.startswith('eyJ') if SUPABASE_ANON_KEY else False}")

class SubmitRequest(BaseModel):
    url: str

@app.get("/", response_class=HTMLResponse)
async def root():
    login_path = Path("app/static/login.html")
   
    if login_path.exists():
        # Read the HTML file
        with open(login_path, "r") as f:
            html_content = f.read()
       
        # Replace placeholders with actual values
        html_content = html_content.replace(
            'SUPABASE_URL_PLACEHOLDER',
            SUPABASE_URL or ''
        )
        html_content = html_content.replace(
            'SUPABASE_ANON_KEY_PLACEHOLDER',
            SUPABASE_ANON_KEY or ''
        )
       
        return HTMLResponse(content=html_content)
    else:
        return HTMLResponse(content=f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Instagram Analytics</title>
        </head>
        <body>
            <h1>Error: Login page not found</h1>
            <p>Expected at: {login_path.absolute()}</p>
            <p>Current directory: {os.getcwd()}</p>
        </body>
        </html>
        """)

@app.get("/upload", response_class=HTMLResponse)
async def upload_page():
    upload_path = Path("app/static/upload.html")
    
    if upload_path.exists():
        # Read the HTML file
        with open(upload_path, "r") as f:
            html_content = f.read()
        
        # Replace placeholders with actual values
        html_content = html_content.replace(
            'SUPABASE_URL_PLACEHOLDER', 
            SUPABASE_URL or ''
        )
        html_content = html_content.replace(
            'SUPABASE_ANON_KEY_PLACEHOLDER', 
            SUPABASE_ANON_KEY or ''
        )
        
        return HTMLResponse(content=html_content)
    else:
        return HTMLResponse(content="""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Upload Video - TREND OCR</title>
            <style>
                body {
                    background: #1a1a1a;
                    color: white;
                    font-family: Arial;
                    padding: 2rem;
                }
            </style>
        </head>
        <body>
            <h1>Error: Upload page not found</h1>
            <p>Upload functionality file missing at app/static/upload.html</p>
            <a href="/" style="color: #4A90E2;">Back to login</a>
        </body>
        </html>
        """)

@app.post("/api/submit")
async def submit_task(request: SubmitRequest):
    # Later this will trigger your video processing
    return {
        "status": "pending",
        "job_id": "test_123",
        "message": f"Processing video from: {request.url}"
    }

@app.get("/api/status/{job_id}")
async def get_status(job_id: str):
    return {
        "job_id": job_id,
        "status": "processing",
        "progress": 50,
        "message": "Processing video frames..."
    }

# Add the results endpoint that the upload page expects
@app.get("/api/results/{job_id}")
async def get_results(job_id: str):
    # Placeholder results for testing
    return {
        "job_id": job_id,
        "status": "completed",
        "metrics": {
            "views": 12450,
            "likes": 832,
            "comments": 45,
            "shares": 23,
            "reach": 15670,
            "profile_visits": 234
        }
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)