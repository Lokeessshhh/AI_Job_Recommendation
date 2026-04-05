"""
Streamlit Frontend - AI Job Recommendation System
Premium SaaS-style UI with backend-controlled scraping
"""

import json
import os
import subprocess
import time
from pathlib import Path

import requests
import streamlit as st

# ──────────────────────────────────────────────────────────────────────────────
# CONFIG
# ──────────────────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="JobAI Pro",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="collapsed"
)

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
API_URL = "http://localhost:8000"

# ──────────────────────────────────────────────────────────────────────────────
# CUSTOM CSS
# ──────────────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600;700&family=DM+Sans:ital,wght@0,400;0,500;0,600;1,400&display=swap');

:root {
    --bg-primary: #0D0D0D;
    --bg-secondary: #0A0A0A;
    --bg-card: #161616;
    --bg-hover: #1A1A1A;
    --accent: #3B82F6;
    --accent-dim: rgba(59,130,246,0.15);
    --accent-border: rgba(59,130,246,0.4);
    --text-primary: #E8E8E8;
    --text-secondary: #888888;
    --text-muted: #555555;
    --border: rgba(255,255,255,0.08);
    --border-hover: rgba(59,130,246,0.35);
    --score-high: #3B82F6;
    --score-mid: #FFD600;
    --score-low: #FF5252;
    --grain: url("data:image/svg+xml,%3Csvg viewBox='0 0 256 256' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='noise'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='4' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23noise)' opacity='0.03'/%3E%3C/svg%3E");
}

/* Global */
.stApp {
    background: var(--bg-primary) !important;
    font-family: 'DM Sans', -apple-system, BlinkMacSystemFont, sans-serif !important;
    padding: 0 !important;
}

/* Grain texture overlay */
.stApp::before {
    content: '';
    position: fixed;
    top: 0;
    left: 0;
    width: 100%;
    height: 100%;
    background: var(--grain);
    pointer-events: none;
    z-index: 9999;
}

/* Typography */
h1, h2, h3 {
    font-family: 'JetBrains Mono', monospace !important;
    color: var(--text-primary) !important;
    font-weight: 600 !important;
}

.stMarkdown p {
    color: var(--text-secondary) !important;
}

/* Nav buttons styling - targets only first horizontal block (navigation) */
.stApp > div > div > div > div:first-child .stButton > button {
    background: #141414 !important;
    color: #888888 !important;
    font-weight: 500 !important;
    border-radius: 6px !important;
    border: 1px solid #2a2a2a !important;
    padding: 8px 16px !important;
    font-size: 0.85rem !important;
    box-shadow: none !important;
}

.stApp > div > div > div > div:first-child .stButton > button:hover {
    background: #1a1a1a !important;
    border-color: #3a3a3a !important;
    color: #e8e8e8 !important;
}

/* All other buttons (scrape, refresh, etc) */
.stButton > button {
    background: var(--accent) !important;
    color: #ffffff !important;
    font-weight: 600 !important;
    border: none !important;
    padding: 10px 24px !important;
    border-radius: 8px !important;
    box-shadow: 0 2px 8px rgba(59,130,246,0.2) !important;
}

.stButton > button:hover {
    background: #2563EB !important;
    box-shadow: 0 4px 12px rgba(59,130,246,0.3) !important;
}

/* Cards */
.card {
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 1.5rem;
    transition: all 0.2s ease;
    height: 100%;
}

.card:hover {
    border-color: var(--border-hover);
    transform: translateY(-2px);
    box-shadow: 0 4px 20px rgba(59,130,246,0.1);
}

/* Status cards */
.status-card {
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 1.5rem;
    display: flex;
    align-items: center;
    justify-content: space-between;
}

.status-icon {
    width: 48px;
    height: 48px;
    border-radius: 10px;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 1.5rem;
}

.status-icon.active {
    background: var(--accent-dim);
}

.status-icon.inactive {
    background: rgba(255,255,255,0.05);
}

.status-info h3 {
    margin: 0 0 4px 0;
    font-size: 1rem;
    color: var(--text-primary);
}

.status-info p {
    margin: 0;
    font-size: 0.85rem;
    color: var(--text-secondary);
}

/* Buttons */
.stButton > button {
    background: var(--accent) !important;
    color: #ffffff !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-weight: 600 !important;
    border-radius: 8px !important;
    border: none !important;
    padding: 10px 24px !important;
    font-size: 0.85rem !important;
    transition: all 0.2s ease !important;
    box-shadow: 0 2px 8px rgba(59,130,246,0.2) !important;
}

.stButton > button:hover {
    opacity: 0.9 !important;
    transform: translateY(-1px) !important;
    box-shadow: 0 4px 12px rgba(59,130,246,0.3) !important;
}

.stButton > button:disabled {
    opacity: 0.5 !important;
    cursor: not-allowed !important;
    transform: none !important;
}

/* Platform selector */
.platform-btn {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 8px 16px;
    border-radius: 6px;
    border: 1px solid #2a2a2a;
    background: #141414;
    color: #888888;
    font-size: 0.85rem;
    font-weight: 500;
    cursor: pointer;
    transition: all 0.2s ease;
}

.platform-btn:hover {
    background: #1a1a1a;
    border-color: #3a3a3a;
    color: #e8e8e8;
}

.platform-btn.active {
    background: #1a1a1a;
    border-color: #4a4a4a;
    color: #e8e8e8;
    font-weight: 600;
}

/* Score badges */
.badge {
    display: inline-flex;
    align-items: center;
    padding: 4px 10px;
    border-radius: 999px;
    font-size: 0.75rem;
    font-weight: 600;
    font-family: 'JetBrains Mono', monospace;
}

.badge-score-high {
    background: rgba(59,130,246,0.1);
    color: #3B82F6;
}

.badge-score-mid {
    background: rgba(255,214,0,0.1);
    color: #ffd600;
}

.badge-score-low {
    background: rgba(255,82,82,0.1);
    color: #ff5252;
}

.badge-ea {
    background: rgba(255,255,255,0.05);
    color: #888888;
    font-size: 0.7rem;
    padding: 3px 8px;
}

/* Skill chips */
.skill-chip {
    display: inline-block;
    background: #1a1a1a;
    color: #e8e8e8;
    font-size: 0.75rem;
    font-family: 'JetBrains Mono', monospace;
    padding: 6px 12px;
    border-radius: 999px;
    margin: 4px 4px 4px 0;
    border: 1px solid #2a2a2a;
}

/* Metrics */
.metric-card {
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 1.5rem;
    text-align: center;
}

.metric-value {
    font-family: 'JetBrains Mono', monospace;
    font-size: 2rem;
    font-weight: 700;
    color: #e8e8e8;
    margin: 0;
}

.metric-label {
    font-size: 0.85rem;
    color: #888888;
    margin: 4px 0 0 0;
}

/* Dividers */
.divider {
    border: none;
    border-top: 1px solid var(--border);
    margin: 1.5rem 0;
}

/* Form elements */
[data-baseweb="select"] > div {
    background: var(--bg-card) !important;
    border-color: var(--border) !important;
    border-radius: 8px !important;
}

[data-baseweb="input"] > div {
    background: var(--bg-card) !important;
    border-color: var(--border) !important;
    border-radius: 8px !important;
}

[data-baseweb="tag"] > div {
    background: var(--bg-hover) !important;
}

/* Status & progress */
[data-testid="stStatus"] {
    background: var(--bg-card) !important;
    border: 1px solid var(--border) !important;
    border-radius: 10px !important;
}

/* Hide default Streamlit elements */
#MainMenu {visibility: hidden;}
footer {visibility: hidden;}
header {visibility: hidden;}
.stDeployButton {visibility: hidden;}

/* File uploader */
[data-testid="stFileUploader"] {
    background: var(--bg-card) !important;
    border: 2px dashed var(--border) !important;
    border-radius: 12px !important;
}

/* Code blocks */
.stCode {
    background: var(--bg-secondary) !important;
    border: 1px solid var(--border) !important;
    border-radius: 8px !important;
    max-height: 300px;
}

/* Footer */
.footer {
    text-align: center;
    padding: 2rem 0;
    color: var(--text-muted);
    font-size: 0.75rem;
    font-family: 'JetBrains Mono', monospace;
    border-top: 1px solid var(--border);
    margin-top: 3rem;
}
</style>
""", unsafe_allow_html=True)

# ──────────────────────────────────────────────────────────────────────────────
# STATE MANAGEMENT
# ──────────────────────────────────────────────────────────────────────────────
if "page" not in st.session_state:
    st.session_state.page = "auth"
if "selected_platform" not in st.session_state:
    st.session_state.selected_platform = None
if "platform_options" not in st.session_state:
    st.session_state.platform_options = {}
if "form_values" not in st.session_state:
    st.session_state.form_values = {}

# ──────────────────────────────────────────────────────────────────────────────
# HELPERS
# ──────────────────────────────────────────────────────────────────────────────
def api_get(endpoint):
    """Make GET request to backend API."""
    try:
        return requests.get(f"{API_URL}{endpoint}", timeout=5).json()
    except:
        return None


def api_post(endpoint, json_data=None):
    """Make POST request to backend API."""
    try:
        return requests.post(f"{API_URL}{endpoint}", json=json_data, timeout=5).json()
    except:
        return None


def run_subprocess_task(script_path, args=None, label="Task"):
    """Run a backend script with real-time stdout streaming."""
    cmd = ["python", script_path] + (args or [])
    output_lines = []
    code_block = st.empty()
    
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            cwd=str(BASE_DIR)
        )
        
        for line in proc.stdout:
            output_lines.append(line.strip())
            if len(output_lines) > 50:
                output_lines = output_lines[-50:]
            code_block.code("\n".join(output_lines), language="log")
        
        proc.wait()
        return proc.returncode == 0
    except Exception as e:
        st.error(f"Error: {str(e)}")
        return False


def load_platform_options():
    """Load platform options from backend."""
    data = api_get("/api/scraper/options")
    if data and "platforms" in data:
        platforms = {p["platform"]: p for p in data["platforms"]}
        st.session_state.platform_options = platforms
        return platforms
    return {}


def load_latest_resume():
    """Load the latest parsed resume from data directory."""
    resume_files = list(DATA_DIR.glob("resume_*.json"))
    if resume_files:
        latest = max(resume_files, key=lambda p: p.stat().st_mtime)
        try:
            return json.loads(latest.read_text())
        except:
            return None
    return None


# ──────────────────────────────────────────────────────────────────────────────
# NAVIGATION BAR
# ──────────────────────────────────────────────────────────────────────────────
def render_nav():
    """Render minimal inline navigation."""
    pages = [
        ("auth", "Auth"),
        ("resume", "Resume"),
        ("scraper", "Scraper"),
        ("recommend", "Recommendations"),
        ("analytics", "Analytics")
    ]
    
    cols = st.columns(len(pages))
    for i, (pid, label) in enumerate(pages):
        with cols[i]:
            active = st.session_state.page == pid
            if st.button(
                f"{'● ' if active else '○ '}{label}",
                key=f"nav_{pid}",
                use_container_width=True
            ):
                st.session_state.page = pid
                st.session_state.selected_platform = None
                st.rerun()


# ──────────────────────────────────────────────────────────────────────────────
# PAGE: RESUME
# ──────────────────────────────────────────────────────────────────────────────
def render_resume():
    st.markdown("<h1 style='font-size:1.8rem;margin:0 0 0.5rem 0'>Resume Parser</h1>", unsafe_allow_html=True)
    st.markdown("<p style='color:var(--text-muted);margin:0 0 2rem 0'>Upload your resume to get AI-powered job recommendations</p>", unsafe_allow_html=True)
    
    # File uploader
    uploaded = st.file_uploader("Drop your resume here (PDF or DOCX)", type=["pdf", "docx", "doc"], label_visibility="collapsed")
    
    if uploaded:
        # Save uploaded file
        tmp_path = DATA_DIR / f"_upload_{uploaded.name}"
        tmp_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path.write_bytes(uploaded.read())
        
        # Parse resume
        with st.status(f"Parsing {uploaded.name}…", expanded=True) as status:
            code = st.empty()
            out = ""
            
            proc = subprocess.Popen(
                ["python", str(BASE_DIR / "app/utils/resume_parser.py"), str(tmp_path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                cwd=str(BASE_DIR)
            )
            
            for line in proc.stdout:
                out += line
                code.code(out[-3000:], language="log")
            
            proc.wait()
            success = proc.returncode == 0
            status.update(
                label="✓ Resume parsed successfully" if success else f"✗ Failed (exit {proc.returncode})",
                state="complete" if success else "error"
            )
        
        if success:
            st.toast("Resume parsed!", icon="✅")
            st.rerun()
    
    # Load and display parsed resume
    resume = load_latest_resume()
    if resume:
        st.markdown('<hr class="divider">', unsafe_allow_html=True)

        # Profile header
        c1, c2, c3 = st.columns([2, 2, 1])
        with c1:
            st.markdown(f"### {resume.get('name', 'Unknown')}")
            st.caption(resume.get('role', 'No role detected'))
        with c2:
            st.markdown(f"**📧 Email:** {resume.get('email', 'N/A')}")
            st.markdown(f"**📍 Location:** {resume.get('location', 'N/A')}")
            if resume.get('phone'):
                st.markdown(f"**📱 Phone:** {resume['phone']}")
        with c3:
            st.metric("Experience", resume.get('experience', 'N/A'))

        # Professional Intro
        intro = resume.get('intro', '')
        if intro:
            st.markdown("### 👤 Professional Summary")
            st.markdown(f"<p style='color:var(--text-secondary);line-height:1.6'>{intro}</p>", unsafe_allow_html=True)

        # Skills
        skills = resume.get('skills', [])
        if skills:
            st.markdown("### 🛠 Skills")
            skills_html = "".join([f'<span class="skill-chip">{skill}</span>' for skill in skills])
            st.markdown(skills_html, unsafe_allow_html=True)
        
        # Search queries
        queries = resume.get('search_queries', [])
        if queries:
            st.markdown("### 🔍 Search Queries")
            for q in queries:
                role = q.get('role', 'Unknown')
                location = q.get('location', '')
                st.markdown(f"- **{role}** in {location}")

        # Work Experience
        work_exp = resume.get('work_experience', [])
        if work_exp:
            st.markdown("### 💼 Work Experience")
            for exp in work_exp:
                title = exp.get('title', 'Unknown')
                company = exp.get('company', 'Unknown')
                duration = exp.get('duration', '')
                description = exp.get('description', '')
                st.markdown(f"**{title}** at {company}")
                if duration:
                    st.caption(duration)
                if description:
                    st.markdown(f"<p style='color:var(--text-muted);font-size:0.9rem'>{description}</p>", unsafe_allow_html=True)
                    st.markdown("")

        # Projects
        projects = resume.get('projects', [])
        if projects:
            st.markdown("### 🚀 Projects")
            for proj in projects:
                name = proj.get('name', 'Unknown')
                description = proj.get('description', '')
                tech = proj.get('technologies', [])
                st.markdown(f"**{name}**")
                if description:
                    st.markdown(f"<p style='color:var(--text-muted);font-size:0.9rem'>{description}</p>", unsafe_allow_html=True)
                if tech:
                    tech_html = "".join([f'<span class="skill-chip">{t}</span>' for t in tech])
                    st.markdown(tech_html, unsafe_allow_html=True)
                st.markdown("")

        # Education
        education = resume.get('education', [])
        if education:
            st.markdown("### 🎓 Education")
            for edu in education:
                degree = edu.get('degree', 'Unknown')
                institution = edu.get('institution', '')
                year = edu.get('year', '')
                st.markdown(f"**{degree}**")
                if institution:
                    st.caption(institution)
                if year:
                    st.caption(year)

        # Certifications
        certs = resume.get('certifications', [])
        if certs:
            st.markdown("### 📜 Certifications")
            for cert in certs:
                st.markdown(f"- {cert}")

        # Links
        links = resume.get('links', [])
        if links:
            st.markdown("### 🔗 Links")
            for link in links:
                st.markdown(f"- [{link}]({link})")
    
    else:
        st.info("👆 Upload your resume to see your profile here")


# ──────────────────────────────────────────────────────────────────────────────
# PAGE: AUTH
# ──────────────────────────────────────────────────────────────────────────────
def render_auth():
    st.header("Authentication")
    st.caption("Connect your LinkedIn and Indeed accounts for job scraping")

    # Check session status
    status = api_get("/api/auth/status")
    if not status:
        st.error("⚠️ Could not connect to backend. Make sure the API server is running.")
        return

    linkedin_active = status.get("linkedin", {}).get("active", False)
    indeed_active = status.get("indeed", {}).get("active", False)

    st.markdown("---")

    # LinkedIn card
    st.subheader("🔗 LinkedIn")
    if linkedin_active:
        st.success("✅ Session active — you're logged in")
    else:
        st.warning("⚠️ No active session — click below to login")

    if st.button("🔑 Login to LinkedIn", type="primary" if not linkedin_active else "secondary", use_container_width=True, key="auth_li_btn"):
        with st.status("Connecting to LinkedIn…", expanded=True) as status_box:
            response = api_post("/api/auth/linkedin")
            if response and "task_id" in response:
                task_id = response["task_id"]
                st.info(f"Task ID: `{task_id}`")

                for _ in range(120):
                    task = api_get(f"/api/tasks/{task_id}")
                    if task:
                        status_msg = task.get("message", "In progress…")
                        status_box.update(label=status_msg, state="running")
                        if task["status"] == "completed":
                            status_box.update(label="✅ Session saved successfully!", state="complete")
                            st.rerun()
                            break
                        elif task["status"] == "failed":
                            status_box.update(label=f"✗ {task.get('message', 'Authentication failed')}", state="error")
                            break
                    time.sleep(2)
            else:
                st.error("Failed to start authentication task")

    st.markdown("---")

    # Indeed card
    st.subheader("🔗 Indeed")
    if indeed_active:
        st.success("✅ Session active — you're logged in")
    else:
        st.warning("⚠️ No active session — click below to login")

    if st.button("🔑 Login to Indeed", type="primary" if not indeed_active else "secondary", use_container_width=True, key="auth_in_btn"):
        with st.status("Connecting to Indeed…", expanded=True) as status_box:
            response = api_post("/api/auth/indeed")
            if response and "task_id" in response:
                task_id = response["task_id"]
                st.info(f"Task ID: `{task_id}`")

                for _ in range(120):
                    task = api_get(f"/api/tasks/{task_id}")
                    if task:
                        status_msg = task.get("message", "In progress…")
                        status_box.update(label=status_msg, state="running")
                        if task["status"] == "completed":
                            status_box.update(label="✅ Session saved successfully!", state="complete")
                            st.rerun()
                            break
                        elif task["status"] == "failed":
                            status_box.update(label=f"✗ {task.get('message', 'Authentication failed')}", state="error")
                            break
                    time.sleep(2)
            else:
                st.error("Failed to start authentication task")


# ──────────────────────────────────────────────────────────────────────────────
# PAGE: JOB SEARCH (SCRAPER)
# ──────────────────────────────────────────────────────────────────────────────
def render_scraper():
    st.markdown("<h1 style='font-size:1.8rem;margin:0 0 0.5rem 0'>Job Scraper</h1>", unsafe_allow_html=True)
    st.markdown("<p style='color:var(--text-muted);margin:0 0 2rem 0'>Configure filters and scrape jobs from multiple platforms</p>", unsafe_allow_html=True)

    # Load platforms
    if not st.session_state.platform_options:
        load_platform_options()

    platforms = st.session_state.platform_options

    if not platforms:
        st.warning("⚠️ Backend not connected. Make sure FastAPI is running on port 8000.")
        return

    # Load resume queries if available
    if not hasattr(st.session_state, 'resume_queries'):
        resume_data = load_latest_resume()
        if resume_data and 'search_queries' in resume_data:
            st.session_state.resume_queries = resume_data['search_queries']
        else:
            st.session_state.resume_queries = []

    # Show resume queries info if available
    if st.session_state.resume_queries:
        query_roles = [q.get('role', 'Unknown') for q in st.session_state.resume_queries]
        st.success(f"✨ Found {len(query_roles)} personalized search queries from your resume: {', '.join(query_roles)}")

    # Platform selector
    st.markdown("### Select Platform")
    platform_cols = st.columns(len(platforms))

    for i, (pid, pdata) in enumerate(platforms.items()):
        with platform_cols[i]:
            is_selected = st.session_state.selected_platform == pid
            btn_class = f"platform-btn {'active' if is_selected else ''}"

            if st.button(
                f"{pdata['label']}",
                key=f"plat_{pid}",
                use_container_width=True
            ):
                st.session_state.selected_platform = pid
                st.session_state.form_values = {}
                st.rerun()

    if not st.session_state.selected_platform:
        st.markdown('<div style="text-align:center;padding:3rem;color:var(--text-muted)">Click a platform to configure scraping options</div>', unsafe_allow_html=True)
        return

    # Show platform-specific options
    selected = st.session_state.selected_platform
    platform_data = platforms[selected]

    st.markdown(f"### ⚙️ Configure {platform_data['label']}")
    st.markdown(f'<p style="color:var(--text-secondary);margin-top:-1rem">Set filters for {platform_data["label"]} job scraping</p>', unsafe_allow_html=True)

    # Build form from backend options
    form_values = {}
    num_options = len(platform_data["options"])
    option_cols = st.columns(num_options)

    for i, opt in enumerate(platform_data["options"]):
        with option_cols[i]:
            current_val = st.session_state.form_values.get(opt["name"], opt["default"])

            if opt["type"] == "select":
                idx = opt["options"].index(current_val) if current_val in opt["options"] else 0
                val = st.selectbox(
                    opt["label"],
                    options=opt["options"],
                    index=idx,
                    key=f"opt_{opt['name']}"
                )
            elif opt["type"] == "number":
                val = st.number_input(
                    opt["label"],
                    min_value=1,
                    max_value=10,
                    value=int(current_val),
                    key=f"opt_{opt['name']}"
                )
            else:
                val = st.text_input(
                    opt["label"],
                    value=str(current_val),
                    key=f"opt_{opt['name']}"
                )

            form_values[opt["name"]] = val

    st.session_state.form_values = form_values

    # Scraping controls
    st.markdown('<hr class="divider">', unsafe_allow_html=True)

    c1, c2 = st.columns([1, 2])
    with c1:
        if st.button(f"▶ Start {platform_data['label']} Scraping", type="primary", use_container_width=True):
            with st.status(f"Scraping {platform_data['label']}…", expanded=True) as status:
                # Add resume queries to form values
                if st.session_state.resume_queries:
                    form_values["queries"] = json.dumps(st.session_state.resume_queries)

                # Call backend API
                response = api_post(f"/api/jobs/{selected}", json_data=form_values)

                if response and "task_id" in response:
                    task_id = response["task_id"]
                    st.success(f"✅ Task started: {task_id}")

                    # Placeholder for live job count
                    job_count_placeholder = st.empty()

                    # Get initial job count
                    initial_count_data = api_get("/api/jobs/scraped/count")
                    initial_count = initial_count_data.get("total", 0) if initial_count_data else 0

                    # Poll task
                    for _ in range(120):  # Increased timeout to 4 minutes
                        task = api_get(f"/api/tasks/{task_id}")
                        if task:
                            # Get current job count from DB
                            count_data = api_get("/api/jobs/scraped/count")
                            current_total = count_data.get("total", 0) if count_data else 0
                            new_jobs = current_total - initial_count

                            # Show live job count from DB
                            if current_total > 0 or new_jobs > 0:
                                count_text = f"🔄 Scraping in progress: **{current_total} jobs in database**"
                                if new_jobs > 0:
                                    count_text += f" (+{new_jobs} this session)"
                                
                                # Show breakdown by source if available
                                by_source = count_data.get("by_source", {}) if count_data else {}
                                if by_source:
                                    count_text += "\n\n"
                                    for source, count in by_source.items():
                                        icon = "💼" if source == "linkedin" else "📄" if source == "indeed" else "📋"
                                        count_text += f"{icon} {source.title()}: {count} jobs\n"
                                
                                job_count_placeholder.info(count_text)

                            if task["status"] == "completed":
                                # Final count from DB
                                final_count_data = api_get("/api/jobs/scraped/count")
                                final_total = final_count_data.get("total", 0) if final_count_data else 0

                                status.update(
                                    label=f"✓ {platform_data['label']} scraping complete - {final_total} jobs in database!",
                                    state="complete"
                                )
                                st.toast(f"{platform_data['label']} scraping done! {final_total} jobs saved to database!", icon="✅")
                                st.rerun()
                                break
                            elif task["status"] == "failed":
                                status.update(
                                    label=f"✗ Failed: {task.get('error', 'Unknown')}",
                                    state="error"
                                )
                                break
                        time.sleep(2)
                else:
                    status.update(label="✗ Failed to start task", state="error")
                    st.error("Failed to start scraping task")


# ──────────────────────────────────────────────────────────────────────────────
# PAGE: RECOMMENDATIONS
# ──────────────────────────────────────────────────────────────────────────────
def render_recommendations():
    st.markdown("<h1 style='font-size:1.8rem;margin:0 0 0.5rem 0'>Recommendations</h1>", unsafe_allow_html=True)
    st.markdown("<p style='color:var(--text-muted);margin:0 0 2rem 0'>AI-ranked jobs matching your profile</p>", unsafe_allow_html=True)

    # Tabs for Recommendations vs All Jobs
    tab1, tab2 = st.tabs(["🎯 Recommended Jobs", "📋 All Scraped Jobs"])
    
    with tab1:
        render_recommendations_tab()
    
    with tab2:
        render_all_jobs_tab()


def render_recommendations_tab():
    # Refresh button
    c1, c2 = st.columns([1, 3])
    with c1:
        if st.button("🔄 Refresh Recommendations", type="primary", use_container_width=True):
            with st.status("Running recommender…", expanded=True) as status:
                response = api_post("/api/recommendations/refresh")
                if response and "task_id" in response:
                    task_id = response["task_id"]
                    for _ in range(60):
                        task = api_get(f"/api/tasks/{task_id}")
                        if task and task["status"] in ["completed", "failed"]:
                            status.update(
                                label=f"{'✓' if task['status'] == 'completed' else '✗'} {task['message']}",
                                state="complete" if task["status"] == "completed" else "error"
                            )
                            st.rerun()
                            break
                        time.sleep(2)
    
    # Filters
    c1, c2, c3 = st.columns([1, 1, 2])
    with c1:
        min_score = st.slider("Min Score", 0.0, 1.0, 0.30, 0.01)
    with c2:
        ea_only = st.checkbox("Easy Apply only", key="recommendations_easy_apply")
    
    # Load recommendations
    data = api_get("/api/recommendations?min_score=0.0&limit=100")
    if not data or "jobs" not in data:
        st.warning("⚠️ Failed to load recommendations. Try refreshing.")
        return
    
    if not data["jobs"]:
        st.info("No recommendations yet. Click **🔄 Refresh** to generate recommendations from your scraped jobs.")
        return

    jobs = data["jobs"]
    st.success(f"✅ Loaded {len(jobs)} recommended jobs from database")
    
    # Apply filters
    filtered = [j for j in jobs if j.get("_recommendation_score", 0) >= min_score]
    if ea_only:
        filtered = [j for j in filtered if j.get("has_easy_apply", False)]

    st.markdown(f"**{len(filtered)}** jobs match your filters")

    # Job cards using native Streamlit components
    cols = st.columns(3)
    for i, job in enumerate(filtered[:30]):
        title = job.get("job_title", "Unknown")
        company = job.get("company", "Unknown")
        location = job.get("location", "")
        salary = job.get("salary", "")
        score = job.get("_recommendation_score", 0)
        ea = job.get("has_easy_apply", False)
        sc = job.get("_content_similarity", 0)
        sk = job.get("_knowledge_score", 0)
        si = job.get("_implicit_score", 0)
        job_url = job.get("job_url", "#")

        with cols[i % 3]:
            with st.container(border=True):
                # Score + Easy Apply
                c1, c2 = st.columns([3, 1])
                with c2:
                    if ea:
                        st.caption("⚡ Easy Apply")
                with c1:
                    score_color = "🟢" if score >= 0.6 else "🟡" if score >= 0.4 else "🔴"
                    st.caption(f"{score_color} **{score:.2f}**")

                # Job info
                st.markdown(f"**{title}**")
                st.caption(f"🏢 {company}")
                st.caption(f"📍 {location}")
                if salary:
                    st.caption(f"💰 {salary}")

                # Sub-scores
                st.caption(f"C:{sc:.2f} · K:{sk:.2f} · I:{si:.2f}")

                # Link
                st.markdown(f"[View Job →]({job_url})")


def render_all_jobs_tab():
    """Display all scraped jobs from both LinkedIn and Indeed."""
    st.markdown("### 📋 All Scraped Jobs")
    st.markdown("<p style='color:var(--text-muted);margin:0 0 1rem 0'>Jobs scraped from LinkedIn and Indeed</p>", unsafe_allow_html=True)
    
    # Load all scraped jobs
    try:
        data = api_get("/api/jobs/scraped?limit=500")
    except Exception as e:
        st.error(f"❌ Failed to load jobs: {e}")
        return
    
    if not data or "jobs" not in data:
        st.warning("⚠️ Invalid response from API")
        return
    
    jobs = data["jobs"]
    total = data.get("total", len(jobs))
    
    if not jobs:
        st.info("📭 No jobs scraped yet. Go to **Scraper** tab and scrape some jobs first!")
        return
    
    st.success(f"📊 **{len(jobs)}** jobs found in database")
    
    # Platform filter
    c1, c2 = st.columns([1, 1])
    with c1:
        platform_filter = st.selectbox("Platform", ["All", "LinkedIn", "Indeed"])
    with c2:
        ea_filter = st.checkbox("Easy Apply only", key="all_jobs_easy_apply")
    
    # Apply filters
    filtered = jobs
    if platform_filter != "All":
        filtered = [j for j in filtered if j.get("source", "").lower() == platform_filter.lower()]
    if ea_filter:
        filtered = [j for j in filtered if j.get("has_easy_apply", False)]
    
    if not filtered:
        st.info("No jobs match your filters. Try different settings.")
        return
    
    st.info(f"📋 Showing {len(filtered)} jobs")

    # Display jobs using native Streamlit components (no HTML leaking)
    for i, job in enumerate(filtered[:50]):
        try:
            title = job.get("job_title", "Unknown")
            company = job.get("company", "Unknown")
            location = job.get("location", "")
            salary = job.get("salary", "")
            source = job.get("source", "unknown").upper()
            ea = job.get("has_easy_apply", False)
            job_url = job.get("job_url", "#")
            posted = job.get("posted_time", "")
            workplace = job.get("workplace_type", "")
            job_type = job.get("job_type", "")

            with st.container(border=True):
                # Header row
                c1, c2 = st.columns([4, 1])
                with c1:
                    st.markdown(f"**{source}**", help="Source platform")
                with c2:
                    if ea:
                        st.markdown("⚡ Easy Apply")

                # Job details
                st.markdown(f"### {title}")
                st.markdown(f"🏢 **{company}**")

                meta_parts = []
                if location:
                    meta_parts.append(f"📍 {location}")
                if salary:
                    meta_parts.append(f"💰 {salary}")
                if posted:
                    meta_parts.append(f"🕒 {posted}")
                tags = []
                if workplace:
                    tags.append(workplace)
                if job_type:
                    tags.append(job_type)
                if tags:
                    meta_parts.append(f"🏷️ {' | '.join(tags)}")

                st.markdown(" · ".join(meta_parts))

                # Link
                st.markdown(f"[View Job →]({job_url})", help="Open on source website")
        except Exception as e:
            st.warning(f"⚠️ Error rendering job #{i+1}: {e}")
            continue

    if len(filtered) > 50:
        st.info(f"📊 Showing first 50 of {len(filtered)} jobs")


# ──────────────────────────────────────────────────────────────────────────────
# PAGE: ANALYTICS
# ──────────────────────────────────────────────────────────────────────────────
def render_analytics():
    st.header("Analytics")
    st.caption("Overview of your job search pipeline")

    # Load analytics
    data = api_get("/api/analytics")
    if not data:
        st.info("No analytics data available yet.")
        return

    # Metrics
    cols = st.columns(4)
    metrics = [
        ("Total Scraped", data["total_scraped"], "📥"),
        ("Recommended", data["recommended"], "🎯"),
        ("Easy Apply", data["easy_apply"], "⚡"),
        ("Avg Score", f"{data['avg_score']:.2f}", "📈")
    ]

    for i, (label, value, icon) in enumerate(metrics):
        with cols[i]:
            st.metric(label=label, value=value)
    
    # Top companies
    if data.get("top_companies"):
        st.subheader("🏢 Top Companies")
        for co in data["top_companies"][:10]:
            c1, c2 = st.columns([3, 1])
            with c1:
                st.markdown(f"**{co['company']}**")
            with c2:
                st.markdown(f"`{co['count']} jobs`")


# ──────────────────────────────────────────────────────────────────────────────
# MAIN APP
# ──────────────────────────────────────────────────────────────────────────────
def main():
    render_nav()
    
    if st.session_state.page == "resume":
        render_resume()
    elif st.session_state.page == "scraper":
        render_scraper()
    elif st.session_state.page == "recommend":
        render_recommendations()
    elif st.session_state.page == "analytics":
        render_analytics()
    elif st.session_state.page == "auth":
        render_auth()
    
    # Footer
    st.markdown("""
    <div class="footer">
        JobAI Pro • Hybrid AI Recommender • Built with ❤️
    </div>
    """, unsafe_allow_html=True)


if __name__ == "__main__":
    main()
