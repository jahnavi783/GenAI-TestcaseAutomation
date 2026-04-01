"""
Test-Case Generation Pipeline.

Steps:
  1. fetch_repo_context   — pull file tree + key file contents from GitHub
  2. generate_bdd         — generate BDD (Gherkin) scenarios
  3. generate_functional  — generate functional test cases table
  4. save_docx            — build and save .docx report
"""

import os
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from dotenv import load_dotenv

from github.fetcher import fetch_repo_context
from llm.model import get_llm
from llm.prompts import BDD_TEMPLATE, FUNCTIONAL_TEST_TEMPLATE
from agent.excel_builder import build_test_xlsx
from agent.feature_builder import build_feature_file
from agent.job_status import update_job          # noqa — imported via main, not needed here directly

_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=_ENV_PATH, override=True)

PIPELINE_ORDER = [
    "fetch_repo_context",
    "generate_bdd",
    "generate_functional",
    "save_docx",
]


def run_pipeline(
    owner: str,
    repo: str,
    branch: str = "main",
    on_step_update: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    print(f"\n{'=' * 55}")
    print("Test Case Generation pipeline started")
    print(f"Repo  : {owner}/{repo}  Branch: {branch}")
    print(f"{'=' * 55}\n")

    # Override env so fetcher uses this repo
    os.environ["GITHUB_OWNER"] = owner
    os.environ["GITHUB_REPO"]  = repo

    ctx: dict[str, Any] = {
        "owner":  owner,
        "repo":   repo,
        "branch": branch,
    }

    steps_completed: list[str] = []
    result: dict[str, Any] = {
        "owner":           owner,
        "repo":            repo,
        "branch":          branch,
        "status":          "failed",
        "docx_path":       None,
        "feature_path":    None,
        "error":           None,
        "steps_completed": steps_completed,
        "current_step":    None,
    }

    def _notify(step: str):
        result["current_step"] = step
        if on_step_update:
            on_step_update({
                "current_step":    step,
                "steps_completed": list(steps_completed),
            })

    # ── Step functions ────────────────────────────────────────────────────────

    def fetch_repo_ctx():
        repo_data = fetch_repo_context()
        ctx["file_tree"]         = repo_data["file_tree"]
        ctx["key_file_contents"] = repo_data["key_file_contents"]
        print(f"  Fetched repo context: {len(ctx['file_tree'])} files")

    def generate_bdd():
        llm = get_llm()
        file_tree_text  = "\n".join(ctx["file_tree"][:300])
        key_files_text  = _build_key_files_text(ctx["key_file_contents"], char_limit=20000)
        prompt = BDD_TEMPLATE.format(
            repo_name         = repo,
            file_tree         = file_tree_text,
            key_files_content = key_files_text,
        )
        ctx["bdd_scenarios"] = str(llm.invoke(prompt))
        print("  BDD scenarios generated")

    def generate_functional():
        llm = get_llm()
        file_tree_text  = "\n".join(ctx["file_tree"][:300])
        key_files_text  = _build_key_files_text(ctx["key_file_contents"], char_limit=20000)
        prompt = FUNCTIONAL_TEST_TEMPLATE.format(
            repo_name         = repo,
            file_tree         = file_tree_text,
            key_files_content = key_files_text,
        )
        ctx["functional_tests"] = str(llm.invoke(prompt))
        print("  Functional test cases generated")

    def save_xlsx():
        xlsx_path    = build_test_xlsx(ctx)
        feature_path = build_feature_file(ctx)
        ctx["xlsx_path"]    = xlsx_path
        ctx["feature_path"] = feature_path
        result["docx_path"]    = xlsx_path
        result["feature_path"] = feature_path
        print(f"  XLSX saved    : {xlsx_path}")
        print(f"  Feature saved : {feature_path}")

    step_fns = {
        "fetch_repo_context":  fetch_repo_ctx,
        "generate_bdd":        generate_bdd,
        "generate_functional": generate_functional,
        "save_docx":           save_xlsx,   # key kept for pipeline order compatibility
    }

    try:
        for step_name in PIPELINE_ORDER:
            _notify(step_name)
            step_fns[step_name]()
            steps_completed.append(step_name)
            if on_step_update:
                on_step_update({
                    "current_step":    step_name,
                    "steps_completed": list(steps_completed),
                })

        result["status"] = "success"
        if on_step_update:
            on_step_update({
                "status":          "success",
                "steps_completed": list(steps_completed),
                "docx_path":       result["docx_path"],
                "feature_path":    result["feature_path"],
                "error":           None,
            })

        print(f"\n{'=' * 55}")
        print("Pipeline completed successfully")
        print(f"XLSX    : {ctx.get('xlsx_path')}")
        print(f"Feature : {ctx.get('feature_path')}")
        print(f"{'=' * 55}\n")

    except Exception as error:
        result["error"] = str(error)
        if on_step_update:
            on_step_update({
                "status":          "failed",
                "current_step":    result["current_step"],
                "steps_completed": list(steps_completed),
                "error":           result["error"],
            })
        print(f"Pipeline failed at '{result['current_step']}': {error}")

    return result


# ── Helpers ───────────────────────────────────────────────────────────────────

def _build_key_files_text(key_file_contents: dict, char_limit: int = 20000) -> str:
    text = ""
    for filepath, content in key_file_contents.items():
        text += f"\n--- {filepath} ---\n{content[:2000]}\n"
        if len(text) > char_limit:
            break
    return text
