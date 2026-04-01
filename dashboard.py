"""
Test Case Generator Dashboard
Streamlit frontend for the FastAPI backend.

Run with:
    streamlit run dashboard.py
"""

import time
from datetime import datetime

import requests
import streamlit as st

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Test Case Generator",
    page_icon="🧪",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Styles ────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
.repo-card {
    background: #f0f4f8;
    border: 1px solid #d0dce8;
    border-radius: 8px;
    padding: 10px 14px;
    margin-bottom: 8px;
    cursor: pointer;
}
.repo-card:hover { background: #e2ecf7; }
.repo-card .repo-name { font-weight: 600; font-size: 14px; color: #1a3a5c; }
.repo-card .repo-meta { font-size: 11px; color: #6b7c93; margin-top: 2px; }
.repo-card .status-dot {
    display: inline-block; width: 8px; height: 8px;
    border-radius: 50%; margin-right: 6px;
}
.dot-success  { background: #22c55e; }
.dot-running  { background: #f59e0b; }
.dot-failed   { background: #ef4444; }
.dot-queued   { background: #94a3b8; }
.section-card {
    background: white;
    border: 1px solid #e5eaf0;
    border-radius: 12px;
    padding: 24px 28px;
    margin-bottom: 20px;
}
.banner-success { background:#f0fdf4; border:1px solid #bbf7d0; border-radius:8px; padding:12px 16px; color:#166534; }
.banner-error   { background:#fef2f2; border:1px solid #fecaca; border-radius:8px; padding:12px 16px; color:#991b1b; }
.banner-info    { background:#eff6ff; border:1px solid #bfdbfe; border-radius:8px; padding:12px 16px; color:#1e40af; }
.banner-warning { background:#fffbeb; border:1px solid #fde68a; border-radius:8px; padding:12px 16px; color:#92400e; }
div.stButton > button[kind="primary"] {
    background-color: #16a34a !important;
    border-color: #16a34a !important;
    color: white !important;
}
div.stButton > button[kind="primary"]:hover {
    background-color: #15803d !important;
    border-color: #15803d !important;
}
</style>
""", unsafe_allow_html=True)

# ── Session state defaults ────────────────────────────────────────────────────
if "base_url"          not in st.session_state: st.session_state.base_url          = "http://localhost:8001"
if "active_job_id"     not in st.session_state: st.session_state.active_job_id     = None
if "selected_repo"     not in st.session_state: st.session_state.selected_repo     = None
if "all_jobs"          not in st.session_state: st.session_state.all_jobs           = []
if "all_xlsx_files"    not in st.session_state: st.session_state.all_xlsx_files     = []
if "all_feature_files" not in st.session_state: st.session_state.all_feature_files  = []
if "last_refreshed"    not in st.session_state: st.session_state.last_refreshed     = None


# ── API helpers ───────────────────────────────────────────────────────────────
def api(method: str, path: str, **kwargs):
    url = st.session_state.base_url.rstrip("/") + path
    try:
        r = getattr(requests, method)(url, timeout=10, **kwargs)
        r.raise_for_status()
        return r.json(), None
    except requests.exceptions.ConnectionError:
        return None, "Cannot reach backend. Is FastAPI running?"
    except requests.exceptions.HTTPError as e:
        return None, f"HTTP {e.response.status_code}: {e.response.text[:200]}"
    except Exception as e:
        return None, str(e)


def fetch_jobs():
    data, err = api("get", "/jobs?limit=100")
    if data:
        st.session_state.all_jobs = data.get("jobs", [])
    return err


def fetch_files():
    data, err = api("get", "/tests-list")
    if data:
        st.session_state.all_xlsx_files    = data.get("xlsx_files", [])
        st.session_state.all_feature_files = data.get("feature_files", [])
    return err


def get_job(job_id: str):
    data, _ = api("get", f"/jobs/{job_id}")
    return data


def _fmt_time(iso: str | None) -> str:
    if not iso:
        return "—"
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return dt.strftime("%b %d, %Y  %H:%M")
    except Exception:
        return iso[:16]


def _status_dot(status: str) -> str:
    cls = {
        "success": "dot-success",
        "running": "dot-running",
        "failed":  "dot-failed",
    }.get(status, "dot-queued")
    return f'<span class="status-dot {cls}"></span>'


# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## 🧪 Test Generator")
    st.caption("Auto-generates test cases from GitHub repos")
    st.divider()

    new_url = st.text_input("FastAPI Base URL", value=st.session_state.base_url, key="url_input")
    if new_url != st.session_state.base_url:
        st.session_state.base_url = new_url

    if st.button("Check Health", use_container_width=True):
        data, err = api("get", "/health")
        if data:
            st.success(f"✅ Online — model: `{data.get('model','?')}`")
        else:
            st.error(f"❌ {err}")

    st.divider()

    if st.button("＋ New Repository", use_container_width=True, type="primary"):
        st.session_state.selected_repo = None
        st.session_state.active_job_id = None

    st.markdown("#### Your Repositories")

    if not st.session_state.all_jobs:
        fetch_jobs()
        fetch_files()

    seen_repos: set[str] = set()
    sidebar_repos: list[dict] = []
    for job in st.session_state.all_jobs:
        repo_key = job.get("commit_sha", "")
        if repo_key and repo_key not in seen_repos:
            seen_repos.add(repo_key)
            sidebar_repos.append(job)

    if not sidebar_repos:
        st.caption("No repositories yet. Generate your first test suite above.")
    else:
        for job in sidebar_repos:
            repo_label = job.get("commit_sha", "Unknown repo")
            branch     = job.get("branch", "main")
            status     = job.get("status", "queued")
            updated    = _fmt_time(job.get("updated_at"))
            job_id     = job.get("job_id")

            dot = _status_dot(status)
            card_html = f"""
            <div class="repo-card">
                <div class="repo-name">{dot} 📁 {repo_label}</div>
                <div class="repo-meta">Branch: {branch} &nbsp;|&nbsp; {updated}</div>
            </div>
            """
            st.markdown(card_html, unsafe_allow_html=True)
            if st.button("Open", key=f"open_{job_id}", use_container_width=True):
                st.session_state.selected_repo = job
                st.session_state.active_job_id = job_id
                st.rerun()

    st.divider()
    if st.button("🔄 Refresh", use_container_width=True):
        fetch_jobs()
        fetch_files()
        st.rerun()


# ── Main content ──────────────────────────────────────────────────────────────

if st.session_state.selected_repo:
    job = st.session_state.selected_repo
    repo_name = job.get("commit_sha", "Unknown")
    branch    = job.get("branch", "main")
    job_id    = job.get("job_id")

    live_job = get_job(job_id) or job
    status   = live_job.get("status", "queued")

    st.title(f"📁 {repo_name}")
    st.caption(f"Branch: `{branch}`")

    col1, col2, col3 = st.columns(3)
    with col1:
        emoji = {"success": "✅", "running": "⏳", "failed": "❌", "queued": "🕐"}.get(status, "🕐")
        st.metric("Status", f"{emoji} {status.capitalize()}")
    with col2:
        st.metric("Started", _fmt_time(live_job.get("started_at")))
    with col3:
        st.metric("Finished", _fmt_time(live_job.get("finished_at")))

    steps = live_job.get("steps_completed", [])
    all_steps = ["fetch_repo_context", "generate_bdd", "generate_functional", "save_docx"]
    step_labels = {
        "fetch_repo_context":  "1. Fetch repo context",
        "generate_bdd":        "2. Generate BDD scenarios",
        "generate_functional": "3. Generate functional TCs",
        "save_docx":           "4. Save Excel file",
    }
    st.markdown("**Pipeline steps**")
    cols = st.columns(4)
    for i, step in enumerate(all_steps):
        with cols[i]:
            if step in steps:
                st.success(step_labels[step])
            elif live_job.get("current_step") == step and status == "running":
                st.warning(f"⏳ {step_labels[step]}")
            else:
                st.markdown(f"<div style='color:#aaa;font-size:13px;'>◯ {step_labels[step]}</div>", unsafe_allow_html=True)

    if live_job.get("error"):
        st.error(f"**Error:** {live_job['error']}")

    # Manual refresh only — no auto-refresh
    if status in ("running", "queued"):
        st.info("⏳ Job is in progress — click **Refresh Status** to check for updates.")
        if st.button("🔄 Refresh Status", use_container_width=True):
            refreshed = get_job(job_id)
            if refreshed:
                st.session_state.selected_repo = refreshed
            st.rerun()

    if status == "success":
        st.divider()
        st.subheader("📥 Download Generated Files")

        col_xl, col_ft = st.columns(2)

        xlsx_path    = live_job.get("docx_path", "")
        feature_path = live_job.get("feature_path", "")
        xlsx_name    = xlsx_path.split("/")[-1].split("\\")[-1]    if xlsx_path    else ""
        feature_name = feature_path.split("/")[-1].split("\\")[-1] if feature_path else ""

        with col_xl:
            if xlsx_name:
                dl_url = f"{st.session_state.base_url.rstrip('/')}/tests/download/{xlsx_name}"
                st.markdown(f"""
                <div class="banner-success">
                    <strong>Functional Test Cases</strong><br>
                    <code style="font-size:11px;">{xlsx_name}</code><br><br>
                    <a href="{dl_url}" download="{xlsx_name}" target="_blank"
                       style="display:inline-block;background:#16a34a;color:white;padding:7px 16px;
                              border-radius:6px;text-decoration:none;font-weight:500;font-size:13px;">
                       ⬇ Download .xlsx
                    </a>
                </div>
                """, unsafe_allow_html=True)

        with col_ft:
            if feature_name:
                dl_url = f"{st.session_state.base_url.rstrip('/')}/tests/download/{feature_name}"
                st.markdown(f"""
                <div class="banner-info">
                    <strong>BDD Scenarios</strong><br>
                    <code style="font-size:11px;">{feature_name}</code><br><br>
                    <a href="{dl_url}" download="{feature_name}" target="_blank"
                       style="display:inline-block;background:#1e40af;color:white;padding:7px 16px;
                              border-radius:6px;text-decoration:none;font-weight:500;font-size:13px;">
                       ⬇ Download .feature
                    </a>
                </div>
                """, unsafe_allow_html=True)

    st.divider()
    if st.button("← Back to Generator"):
        st.session_state.selected_repo = None
        st.session_state.active_job_id = None
        st.rerun()


else:
    st.title("Test Case Generator Dashboard")
    st.caption("Streamlit frontend for the FastAPI backend that generates BDD and functional test case documents.")

    st.subheader("Generate Test Cases")
    with st.container(border=True):
        github_url = st.text_input(
            "GitHub Repository URL",
            placeholder="https://github.com/owner/repo",
            help="Paste any public GitHub repository URL",
        )
        branch = st.text_input("Branch", value="main")

        if st.button("Generate Tests", use_container_width=True, type="primary"):
            if not github_url.strip():
                st.error("Please enter a GitHub repository URL.")
            else:
                data, err = api("post", "/generate", json={"github_url": github_url.strip(), "branch": branch.strip()})
                if err:
                    st.error(f"❌ {err}")
                else:
                    job_id    = data.get("job_id")
                    repo_disp = f"{data.get('owner','')}/{data.get('repo','')}"
                    st.markdown(f"""
                    <div class="banner-success">
                        ✅ Generating BDD Scenarios &amp; Functional Test Cases for
                        <strong>{repo_disp}</strong> on branch <strong>'{branch}'</strong>
                    </div>
                    """, unsafe_allow_html=True)
                    fetch_jobs()
                    fetch_files()
                    new_job = get_job(job_id)
                    if new_job:
                        st.session_state.selected_repo = new_job
                        st.session_state.active_job_id = job_id
                    time.sleep(1)
                    st.rerun()

    st.divider()

    st.subheader("Job History")
    if st.button("Refresh Jobs", use_container_width=True):
        fetch_jobs()
        fetch_files()
        st.rerun()

    if not st.session_state.all_jobs:
        st.caption("No jobs loaded yet.")
    else:
        for job in st.session_state.all_jobs[:20]:
            repo_name  = job.get("commit_sha", "Unknown")
            branch_val = job.get("branch", "main")
            status     = job.get("status", "queued")
            updated    = _fmt_time(job.get("updated_at"))
            job_id     = job.get("job_id", "")

            emoji = {"success": "✅", "running": "⏳", "failed": "❌", "queued": "🕐"}.get(status, "🕐")

            col_a, col_b, col_c, col_d = st.columns([3, 1.5, 1.5, 1])
            with col_a:
                st.markdown(f"**📁 {repo_name}** &nbsp; `{branch_val}`")
            with col_b:
                st.markdown(f"{emoji} {status.capitalize()}")
            with col_c:
                st.caption(updated)
            with col_d:
                if st.button("Open", key=f"history_open_{job_id}"):
                    st.session_state.selected_repo = job
                    st.session_state.active_job_id = job_id
                    st.rerun()
            st.divider()

    st.subheader("Generated Files")
    if st.button("Refresh Files", use_container_width=True):
        fetch_jobs()
        fetch_files()
        st.rerun()

    col_xl, col_ft = st.columns(2)

    with col_xl:
        st.markdown("**Functional TCs (.xlsx)**")
        if not st.session_state.all_xlsx_files:
            st.caption("No Excel files yet.")
        else:
            for fname in st.session_state.all_xlsx_files:
                dl_url = f"{st.session_state.base_url.rstrip('/')}/tests/download/{fname}"
                c1, c2 = st.columns([5, 1])
                with c1:
                    st.markdown(f"📊 `{fname}`")
                with c2:
                    st.markdown(
                        f'<a href="{dl_url}" download="{fname}" target="_blank">'
                        f'<button style="padding:4px 10px;border-radius:5px;background:#16a34a;'
                        f'color:white;border:none;cursor:pointer;font-size:12px;">⬇</button></a>',
                        unsafe_allow_html=True,
                    )
                st.divider()

    with col_ft:
        st.markdown("**BDD Scenarios (.feature)**")
        if not st.session_state.all_feature_files:
            st.caption("No feature files yet.")
        else:
            for fname in st.session_state.all_feature_files:
                dl_url = f"{st.session_state.base_url.rstrip('/')}/tests/download/{fname}"
                c1, c2 = st.columns([5, 1])
                with c1:
                    st.markdown(f"🥒 `{fname}`")
                with c2:
                    st.markdown(
                        f'<a href="{dl_url}" download="{fname}" target="_blank">'
                        f'<button style="padding:4px 10px;border-radius:5px;background:#1e40af;'
                        f'color:white;border:none;cursor:pointer;font-size:12px;">⬇</button></a>',
                        unsafe_allow_html=True,
                    )
                st.divider()
