import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from agent.job_status import create_job, get_job, list_jobs, update_job
from agent.pipeline import run_pipeline

_ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(dotenv_path=_ENV_PATH, override=True)

app = FastAPI(title="Test Case Generator Agent", version="1.0.0")

TESTS_FOLDER = os.getenv("TESTS_FOLDER", "./generated_tests")
os.makedirs(TESTS_FOLDER, exist_ok=True)


# ── Background task ───────────────────────────────────────────────────────────

def run_pipeline_job(job_id: str, owner: str, repo: str, branch: str) -> None:
    def step_update(fields: dict):
        update_job(job_id, fields)

    update_job(job_id, {"status": "running", "current_step": None, "steps_completed": [], "error": None})
    result = run_pipeline(owner, repo, branch, on_step_update=step_update)
    update_job(job_id, {
        "status":          result.get("status", "failed"),
        "current_step":    result.get("current_step"),
        "steps_completed": result.get("steps_completed", []),
        "docx_path":       result.get("docx_path"),
        "feature_path":    result.get("feature_path"),
        "error":           result.get("error"),
    })


# ── Routes ────────────────────────────────────────────────────────────────────

class GenerateRequest(BaseModel):
    github_url: str
    branch: str = "main"


@app.post("/generate")
async def generate_tests(body: GenerateRequest, bg: BackgroundTasks):
    """
    Accepts a GitHub repo URL and generates BDD Scenarios + Functional Test Cases.

    Example body:
        { "github_url": "https://github.com/owner/repo", "branch": "main" }
    """
    from github.url_parser import parse_github_url
    try:
        owner, repo = parse_github_url(body.github_url)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

    job_id = create_job(f"{owner}/{repo}", body.branch)
    bg.add_task(run_pipeline_job, job_id, owner, repo, body.branch)

    return {
        "status":          "processing",
        "message":         f"Generating BDD Scenarios & Functional Test Cases for {owner}/{repo} on branch '{body.branch}'",
        "owner":           owner,
        "repo":            repo,
        "branch":          body.branch,
        "job_id":          job_id,
        "track_progress":  f"/jobs/{job_id}",
    }


@app.get("/jobs")
def get_jobs(limit: int = 100):
    return {"total": len(list_jobs(limit=1_000_000)), "jobs": list_jobs(limit=limit)}


@app.get("/jobs/{job_id}")
def get_job_by_id(job_id: str):
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@app.get("/tests-list")
def list_tests():
    xlsx_files    = sorted([f for f in os.listdir(TESTS_FOLDER) if f.endswith(".xlsx")],    reverse=True)
    feature_files = sorted([f for f in os.listdir(TESTS_FOLDER) if f.endswith(".feature")], reverse=True)
    return {
        "total":         len(xlsx_files) + len(feature_files),
        "xlsx_files":    xlsx_files,
        "feature_files": feature_files,
    }


@app.get("/tests/download/{filename}")
def download_test(filename: str):
    filepath = os.path.join(TESTS_FOLDER, filename)
    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail="File not found")

    if filename.endswith(".xlsx"):
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    elif filename.endswith(".feature"):
        media_type = "text/plain"
    else:
        media_type = "application/octet-stream"

    return FileResponse(path=filepath, filename=filename, media_type=media_type)


@app.get("/health")
def health():
    load_dotenv(dotenv_path=_ENV_PATH, override=True)
    return {
        "status":  "running",
        "version": "1.0.0",
        "model":   os.getenv("LLM_MODEL"),
    }
