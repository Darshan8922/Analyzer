import streamlit as st
import requests
import time
import json

API_URL = "http://127.0.0.1:8000"

st.title("Multi-Agent Code Documentation System")

if "token" not in st.session_state:
    st.session_state["token"] = None
if "user_info" not in st.session_state:
    st.session_state["user_info"] = None
if "artifacts" not in st.session_state:
    st.session_state["artifacts"] = []
if "events" not in st.session_state:
    st.session_state["events"] = []
if "last_event_id" not in st.session_state:
    st.session_state["last_event_id"] = 0


st.header("Authentication")

with st.expander("Sign Up", expanded=False):
    signup_email = st.text_input("Email", key="signup_email")
    signup_password = st.text_input("Password", type="password", key="signup_password")
    if st.button("Create Account"):
        try:
            res = requests.post(
                f"{API_URL}/auth/signup",
                json={"email": signup_email, "password": signup_password},
                timeout=10,
            )
        except Exception as e:
            st.error(f"Signup request failed: {e}")
        else:
            if res.status_code == 200:
                st.success("Account created. Please login.")
            else:
                try:
                    err = res.json().get("detail")
                except Exception:
                    err = res.text
                st.error(err or "Signup failed")


st.subheader("Login")
login_email = st.text_input("Email", key="login_email")
login_password = st.text_input("Password", type="password", key="login_password")

if st.button("Login"):
    try:
        res = requests.post(
            f"{API_URL}/auth/login",
            json={"email": login_email, "password": login_password},
            timeout=10,
        )
    except Exception as e:
        st.error(f"Login request failed: {e}")
    else:
        if res.status_code == 200:
            token = res.json().get("access_token")
            st.success("Login successful")
            st.session_state["token"] = token
            st.session_state["user_info"] = None
        else:
            try:
                err = res.json().get("detail")
            except Exception:
                err = res.text
            st.error(err or "Invalid credentials")


if st.session_state.get("token"):
    headers = {"Authorization": f"Bearer {st.session_state['token']}"}
    if st.session_state.get("user_info") is None:
        try:
            res = requests.get(f"{API_URL}/auth/me", headers=headers, timeout=10)
            if res.status_code == 200:
                st.session_state["user_info"] = res.json()
        except Exception:
            st.session_state["user_info"] = None

    user_info = st.session_state.get("user_info") or {}
    st.info(f"Logged in as {user_info.get('email', 'unknown')} ({user_info.get('role', 'user')})")

    st.header("Create Project")
    uploaded_file = st.file_uploader("Upload ZIP file", type=["zip"])
    personas = st.multiselect("Select Personas", options=["SDE", "PM"], default=["SDE"])
    repo_url = st.text_input("Or provide a GitHub repository URL (optional)")
    analysis_depth = st.selectbox("Analysis Depth", options=["quick", "standard", "deep"], index=1)
    verbosity = st.selectbox("Documentation Verbosity", options=["low", "medium", "high"], index=1)

    st.subheader("Feature Toggles")
    col_a, col_b, col_c = st.columns(3)
    with col_a:
        enable_web = st.checkbox("Web research", value=True)
    with col_b:
        enable_semantic = st.checkbox("Semantic search", value=True)
    with col_c:
        enable_diagrams = st.checkbox("Diagrams", value=True)

    st.subheader("Diagram Preferences")
    col_d, col_e, col_f, col_g = st.columns(4)
    with col_d:
        include_er = st.checkbox("ER", value=True)
    with col_e:
        include_flow = st.checkbox("Flow", value=True)
    with col_f:
        include_sequence = st.checkbox("Sequence", value=True)
    with col_g:
        include_state = st.checkbox("State", value=True)

    config_payload = {
        "depth": analysis_depth,
        "verbosity": verbosity,
        "features": {"web_research": enable_web, "semantic_search": enable_semantic, "diagrams": enable_diagrams},
        "diagram_prefs": {
            "include_er": include_er,
            "include_flow": include_flow,
            "include_sequence": include_sequence,
            "include_state": include_state,
        },
    }

    st.subheader("Config Templates")
    template_name = st.text_input("Save config as template (optional)")
    if st.button("Save Template"):
        if not template_name.strip():
            st.error("Template name is required.")
        else:
            try:
                res = requests.post(
                    f"{API_URL}/projects/config/templates",
                    data={"name": template_name, "config": json.dumps(config_payload)},
                    headers=headers,
                    timeout=10,
                )
                if res.status_code == 200:
                    st.success("Template saved")
                else:
                    st.error(res.text)
            except Exception as e:
                st.error(f"Template save failed: {e}")
    if st.button("Load Templates"):
        try:
            res = requests.get(f"{API_URL}/projects/config/templates", headers=headers, timeout=10)
            if res.status_code == 200:
                st.table(res.json().get("templates", []))
            else:
                st.error(res.text)
        except Exception as e:
            st.error(f"Template load failed: {e}")

    if st.button("Start Analysis"):
        if repo_url:
            payload = {
                "repo_url": repo_url,
                "personas": personas,
                "config": config_payload,
            }
            try:
                res = requests.post(f"{API_URL}/projects/create", json=payload, headers=headers, timeout=60)
            except Exception as e:
                st.error(f"Request failed: {e}")
                res = None
        else:
            if not uploaded_file:
                st.error("Please upload a ZIP file or provide a GitHub URL.")
                res = None
            else:
                files = {"file": (uploaded_file.name or "project.zip", uploaded_file.getvalue(), "application/zip")}
                data = {
                    "personas": ",".join(personas),
                    "analysis_depth": analysis_depth,
                    "verbosity": verbosity,
                    "features": json.dumps(config_payload["features"]),
                    "diagram_prefs": json.dumps(config_payload["diagram_prefs"]),
                }
                try:
                    res = requests.post(f"{API_URL}/projects/create", files=files, data=data, headers=headers, timeout=120)
                except Exception as e:
                    st.error(f"Upload request failed: {e}")
                    res = None

        if res is not None:
            if res.status_code == 200:
                data = res.json()
                st.success("Analysis Started")
                st.write("Project ID:", data.get("project_id"))
                st.write("Status:", data.get("status"))
            else:
                try:
                    msg = res.json().get("detail")
                except Exception:
                    msg = res.text
                st.error(f"Create failed: {msg}")

    st.header("Your Projects")
    if st.button("Refresh Projects"):
        pass
    try:
        res = requests.get(f"{API_URL}/projects", headers=headers, timeout=10)
    except Exception as e:
        st.error(f"Failed to load projects: {e}")
        res = None
    if res is not None and res.status_code == 200:
        projects = res.json().get("projects", [])
        if projects:
            st.table(projects)
        else:
            st.write("No projects yet.")
    elif res is not None:
        try:
            err = res.json().get("detail")
        except Exception:
            err = res.text
        st.error(err or "Failed to load projects")

    st.header("Project Control & Progress")
    project_id = st.text_input("Project ID", key="artifact_project_id")
    if "current_project_id" not in st.session_state:
        st.session_state["current_project_id"] = ""
    if project_id and project_id != st.session_state["current_project_id"]:
        st.session_state["current_project_id"] = project_id
        st.session_state["events"] = []
        st.session_state["last_event_id"] = 0
    if not project_id:
        st.caption("Enter a project ID to manage or view artifacts.")
    auto_refresh = st.checkbox("Auto-refresh (every 3s)", value=True)
    col1, col2, col3 = st.columns(3)
    with col1:
        if st.button("Pause"):
            try:
                res = requests.post(f"{API_URL}/projects/{project_id}/pause", headers=headers, timeout=10)
                if res.status_code == 200:
                    st.success("Project paused")
                else:
                    st.error(res.text)
            except Exception as e:
                st.error(f"Pause failed: {e}")
    with col2:
        if st.button("Resume"):
            try:
                res = requests.post(f"{API_URL}/projects/{project_id}/resume", headers=headers, timeout=10)
                if res.status_code == 200:
                    st.success("Project resumed")
                else:
                    st.error(res.text)
            except Exception as e:
                st.error(f"Resume failed: {e}")
    with col3:
        if st.button("Check Status"):
            try:
                res = requests.get(f"{API_URL}/projects/{project_id}", headers=headers, timeout=10)
                if res.status_code == 200:
                    st.write(res.json())
                else:
                    st.error(res.text)
            except Exception as e:
                st.error(f"Status check failed: {e}")

    if project_id:
        try:
            res = requests.get(
                f"{API_URL}/projects/{project_id}/events",
                headers=headers,
                params={"poll": True, "after_id": st.session_state["last_event_id"]},
                timeout=10,
            )
            if res.status_code == 200:
                payload = res.json()
                status_info = payload.get("status") or {}
                events = payload.get("events") or []
                if events:
                    st.session_state["events"].extend(events)
                    st.session_state["last_event_id"] = max(
                        st.session_state["last_event_id"], events[-1]["id"]
                    )
                progress = status_info.get("progress", 0) or 0
                st.progress(progress / 100)
                st.write(
                    f"Status: {status_info.get('status')} | Stage: {status_info.get('current_stage')} | Agent: {status_info.get('current_agent')}"
                )
                st.caption(f"SSE: {API_URL}/projects/{project_id}/events | WS: ws://127.0.0.1:8000/projects/{project_id}/ws?token=...")
            else:
                st.error(res.text)
        except Exception as e:
            st.error(f"Progress update failed: {e}")

        if st.session_state.get("events"):
            st.subheader("Activity Feed")
            for item in st.session_state["events"][-25:]:
                st.write(f"[{item.get('level')}] {item.get('message')}")

    st.header("Q&A and Context")
    question = st.text_input("Ask a question about the analysis", key="qa_question")
    persona = st.selectbox("Persona", options=["SDE", "PM"], index=0)
    if st.button("Ask Question") and project_id and question:
        try:
            res = requests.post(
                f"{API_URL}/projects/{project_id}/ask",
                data={"question": question, "persona": persona},
                headers=headers,
                timeout=20,
            )
            if res.status_code == 200:
                data = res.json()
                st.write(data.get("answer"))
                for c in data.get("citations", []):
                    st.code(f"{c.get('file')}:{c.get('start_line')}\n{c.get('snippet')}")
            else:
                st.error(res.text)
        except Exception as e:
            st.error(f"Q&A failed: {e}")

    st.subheader("Semantic Search")
    search_query = st.text_input("Search the codebase", key="search_query")
    if st.button("Run Search") and project_id and search_query:
        try:
            res = requests.get(
                f"{API_URL}/projects/{project_id}/search",
                params={"query": search_query},
                headers=headers,
                timeout=10,
            )
            if res.status_code == 200:
                for result in res.json().get("results", []):
                    st.code(f"{result.get('file_path')}:{result.get('start_line')}\n{result.get('content')[:400]}")
            else:
                st.error(res.text)
        except Exception as e:
            st.error(f"Search failed: {e}")

    context_note = st.text_area("Add context or instructions for the analysis", key="context_note")
    if st.button("Add Context") and project_id and context_note:
        try:
            res = requests.post(
                f"{API_URL}/projects/{project_id}/context",
                data={"note": context_note},
                headers=headers,
                timeout=10,
            )
            if res.status_code == 200:
                st.success("Context saved")
            else:
                st.error(res.text)
        except Exception as e:
            st.error(f"Context update failed: {e}")

    st.header("Artifacts & Export")
    if st.button("Load Artifacts") and project_id:
        try:
            res = requests.get(f"{API_URL}/projects/{project_id}/artifacts", headers=headers, timeout=10)
        except Exception as e:
            st.error(f"Failed to load artifacts: {e}")
            res = None
        if res is not None and res.status_code == 200:
            st.session_state["artifacts"] = [a["name"] for a in res.json().get("artifacts", [])]
        elif res is not None:
            st.error(res.text)

    if st.session_state.get("artifacts"):
        selected = st.selectbox("Artifact", st.session_state["artifacts"])
        if st.button("View Artifact"):
            try:
                text_res = requests.get(
                    f"{API_URL}/projects/{project_id}/artifacts/{selected}",
                    headers=headers,
                    timeout=10,
                )
                if text_res.status_code == 200:
                    st.code(text_res.text)
                else:
                    st.error(text_res.text)
            except Exception as e:
                st.error(f"Failed to load artifact: {e}")
    elif project_id:
        st.write("No artifacts loaded.")

    col_export1, col_export2 = st.columns(2)
    with col_export1:
        if st.button("Export Markdown") and project_id:
            try:
                res = requests.get(f"{API_URL}/projects/{project_id}/export", params={"format": "md"}, headers=headers)
                if res.status_code == 200:
                    st.success(f"Exported to {res.json().get('path')}")
                else:
                    st.error(res.text)
            except Exception as e:
                st.error(f"Export failed: {e}")
    with col_export2:
        if st.button("Export PDF") and project_id:
            try:
                res = requests.get(f"{API_URL}/projects/{project_id}/export", params={"format": "pdf"}, headers=headers)
                if res.status_code == 200:
                    st.success(f"Exported to {res.json().get('path')}")
                else:
                    st.error(res.text)
            except Exception as e:
                st.error(f"Export failed: {e}")

    if auto_refresh and project_id:
        time.sleep(3)
        st.experimental_rerun()

    if user_info.get("role") == "admin":
        st.header("Admin Dashboard")
        try:
            metrics = requests.get(f"{API_URL}/admin/metrics", headers=headers, timeout=10)
            if metrics.status_code == 200:
                st.json(metrics.json())
        except Exception as e:
            st.error(f"Metrics load failed: {e}")

        st.subheader("Users")
        try:
            users_res = requests.get(f"{API_URL}/admin/users", headers=headers, timeout=10)
            if users_res.status_code == 200:
                st.table(users_res.json().get("users", []))
        except Exception as e:
            st.error(f"User list failed: {e}")

        st.subheader("Projects")
        admin_projects = []
        try:
            projects_res = requests.get(f"{API_URL}/admin/projects", headers=headers, timeout=10)
            if projects_res.status_code == 200:
                admin_projects = projects_res.json().get("projects", [])
                st.table(admin_projects)
        except Exception as e:
            st.error(f"Project list failed: {e}")

        st.subheader("LLM Usage Summary")
        project_choices = [p.get("id") for p in admin_projects if p.get("id")]
        selected_project = st.selectbox("Project", options=project_choices or [""])
        if st.button("Load LLM Summary") and selected_project:
            try:
                summary_res = requests.get(
                    f"{API_URL}/admin/projects/{selected_project}/llm/summary",
                    headers=headers,
                    timeout=10,
                )
                if summary_res.status_code == 200:
                    st.json(summary_res.json())
                else:
                    st.error(summary_res.text)
            except Exception as e:
                st.error(f"LLM summary load failed: {e}")

        st.subheader("Agent Traces")
        if st.button("Load Traces") and selected_project:
            try:
                traces_res = requests.get(
                    f"{API_URL}/admin/projects/{selected_project}/traces",
                    headers=headers,
                    timeout=10,
                )
                if traces_res.status_code == 200:
                    st.table(traces_res.json().get("traces", []))
                else:
                    st.error(traces_res.text)
            except Exception as e:
                st.error(f"Trace load failed: {e}")
