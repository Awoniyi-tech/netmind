import base64
import streamlit as st
from pathlib import Path

from src.engine import stream_query
from src.memory import ConversationMemory
from src.retrieval import get_vector_store, get_indexed_sources, add_uploaded_document
from src.code_generator import generate_script, save_script
from src.topology import render_topology, detect_topology
from src.export import export_chat_to_pdf
from src.config import settings, SUPPORTED_VENDORS, VENDOR_COLORS
from frontend.quiz_page import render_quiz_page
from frontend.exam_page import render_exam_page


st.set_page_config(
    page_title="NetMind",
    page_icon="assets/logo.png" if Path("assets/logo.png").exists() else "🧠",
    layout="wide",
    initial_sidebar_state="expanded",
)

_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', sans-serif;
}

:root {
    --bg-primary:   #0F172A;
    --bg-secondary: #1E293B;
    --bg-card:      #1E293B;
    --border:       #334155;
    --text-primary: #F1F5F9;
    --text-muted:   #94A3B8;
    --accent:       #6366F1;
    --accent-soft:  #818CF8;
    --success:      #22C55E;
    --warning:      #F59E0B;
    --danger:       #EF4444;
    --huawei:       #CF0A2C;
    --cisco:        #1BA0D7;
}

.stApp { background-color: var(--bg-primary); color: var(--text-primary); }

section[data-testid="stSidebar"] {
    background-color: var(--bg-secondary);
    border-right: 1px solid var(--border);
}

.netmind-logo {
    font-size: 1.5rem;
    font-weight: 700;
    color: var(--text-primary);
    letter-spacing: -0.5px;
    padding: 0.75rem 0 1.5rem 0;
    border-bottom: 1px solid var(--border);
    margin-bottom: 1.5rem;
}

.netmind-logo span {
    color: var(--accent-soft);
}

.mode-badge {
    display: inline-block;
    padding: 2px 10px;
    border-radius: 20px;
    font-size: 0.7rem;
    font-weight: 600;
    letter-spacing: 0.05em;
    text-transform: uppercase;
}

.mode-learn        { background: #1e3a5f; color: #60a5fa; }
.mode-troubleshoot { background: #3b1a1a; color: #f87171; }
.mode-quiz         { background: #1a3b2a; color: #4ade80; }
.mode-codegen      { background: #2d1b4e; color: #a78bfa; }

.msg-user {
    background: var(--bg-secondary);
    border: 1px solid var(--border);
    border-radius: 12px 12px 4px 12px;
    padding: 0.85rem 1.1rem;
    margin: 0.5rem 0;
    font-size: 0.93rem;
    color: var(--text-primary);
}

.msg-assistant {
    background: linear-gradient(135deg, #1e293b 0%, #1a2744 100%);
    border: 1px solid #334155;
    border-left: 3px solid var(--accent);
    border-radius: 4px 12px 12px 12px;
    padding: 0.85rem 1.1rem;
    margin: 0.5rem 0;
    font-size: 0.93rem;
    color: var(--text-primary);
    line-height: 1.65;
}

.msg-assistant code {
    font-family: 'JetBrains Mono', monospace;
    background: #0F172A;
    padding: 2px 6px;
    border-radius: 4px;
    font-size: 0.85em;
    color: #a78bfa;
}

.msg-assistant pre {
    background: #0F172A;
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 1rem;
    overflow-x: auto;
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.82rem;
    color: #e2e8f0;
}

.source-tag {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 2px 8px;
    border-radius: 6px;
    font-size: 0.72rem;
    font-weight: 500;
    margin: 2px;
    background: #0F172A;
    border: 1px solid var(--border);
    color: var(--text-muted);
}

.confidence-bar {
    height: 3px;
    border-radius: 2px;
    background: linear-gradient(90deg, var(--accent) 0%, var(--accent-soft) 100%);
    margin-top: 6px;
}

.vendor-pill {
    display: inline-block;
    padding: 2px 8px;
    border-radius: 20px;
    font-size: 0.7rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.04em;
}

.vendor-huawei  { background: #3b0a14; color: #f87171; border: 1px solid #7f1d1d; }
.vendor-cisco   { background: #0c2233; color: #60a5fa; border: 1px solid #1e3a5f; }
.vendor-all     { background: #1e1b4b; color: #a78bfa; border: 1px solid #3730a3; }

.quiz-option {
    background: var(--bg-secondary);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 0.6rem 1rem;
    margin: 0.3rem 0;
    cursor: pointer;
    transition: border-color 0.15s;
}

.quiz-option:hover { border-color: var(--accent); }
.quiz-correct   { border-color: var(--success) !important; background: #052e16; }
.quiz-incorrect { border-color: var(--danger)  !important; background: #2d0a0a; }

.stats-card {
    background: var(--bg-secondary);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 1rem;
    text-align: center;
}

.stats-card .value {
    font-size: 1.6rem;
    font-weight: 700;
    color: var(--accent-soft);
}

.stats-card .label {
    font-size: 0.75rem;
    color: var(--text-muted);
    margin-top: 2px;
}

.upload-zone {
    border: 2px dashed var(--border);
    border-radius: 10px;
    padding: 1.5rem;
    text-align: center;
    color: var(--text-muted);
    transition: border-color 0.2s;
}

.upload-zone:hover { border-color: var(--accent); }

div[data-testid="stButton"] > button {
    background: var(--accent);
    color: white;
    border: none;
    border-radius: 8px;
    font-weight: 600;
    font-size: 0.88rem;
    padding: 0.5rem 1.2rem;
    transition: opacity 0.15s;
}

div[data-testid="stButton"] > button:hover { opacity: 0.85; }

div[data-testid="stTextInput"] input,
div[data-testid="stTextArea"] textarea,
div[data-testid="stSelectbox"] select {
    background: var(--bg-secondary);
    border: 1px solid var(--border);
    color: var(--text-primary);
    border-radius: 8px;
}

div[data-testid="stChatInput"] {
    background: var(--bg-secondary);
    border-top: 1px solid var(--border);
}

div[data-testid="stChatInput"] textarea {
    background: var(--bg-secondary);
    color: var(--text-primary);
}

.section-header {
    font-size: 0.7rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--text-muted);
    margin: 1.2rem 0 0.5rem 0;
}
</style>
"""

st.markdown(_CSS, unsafe_allow_html=True)


# ── Session state ─────────────────────────────────────────────
def _init_state():
    defaults = {
        "memory":         ConversationMemory(),
        "mode":           "learn",
        "vendor":         "all",
        "quiz_state":     None,
        "quiz_score":     {"correct": 0, "total": 0},
        "bookmarks":      [],
        "db_initialized": False,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

_init_state()


# ── Sidebar ───────────────────────────────────────────────────
with st.sidebar:
    st.markdown(
        '<div class="netmind-logo">Net<span>Mind</span></div>',
        unsafe_allow_html=True,
    )

    st.markdown('<div class="section-header">Mode</div>', unsafe_allow_html=True)
    mode = st.radio(
        "mode_select",
        options=["learn", "troubleshoot", "quiz", "exam", "codegen"],
        format_func=lambda x: {
            "learn":        "Learn",
            "troubleshoot": "Troubleshoot",
            "quiz":         "Quiz (Generate)",
            "exam":         "Exam (Dump PDF)",
            "codegen":      "Code Generator",
        }[x],
        index=["learn", "troubleshoot", "quiz", "exam", "codegen"].index(
            st.session_state.mode
        ),
        label_visibility="collapsed",
    )
    st.session_state.mode = mode

    st.markdown('<div class="section-header">Vendor Filter</div>', unsafe_allow_html=True)
    vendor = st.selectbox(
        "vendor_select",
        options=["all", "huawei", "cisco", "juniper", "mikrotik"],
        format_func=lambda x: x.title(),
        index=["all", "huawei", "cisco", "juniper", "mikrotik"].index(
            st.session_state.vendor
        ),
        label_visibility="collapsed",
    )
    st.session_state.vendor = vendor

    st.markdown('<div class="section-header">Knowledge Base</div>', unsafe_allow_html=True)
    with st.expander("Indexed Documents", expanded=False):
        try:
            sources = get_indexed_sources()
            if sources:
                for s in sources:
                    v = s.get("vendor", "unknown")
                    color = VENDOR_COLORS.get(v, "#6B7280")
                    st.markdown(
                        f'<span class="vendor-pill vendor-{v}">{v}</span> '
                        f'<small style="color:#94A3B8">{s["filename"]}</small>',
                        unsafe_allow_html=True,
                    )
            else:
                st.caption("No documents indexed yet.")
        except Exception:
            st.caption("Loading knowledge base...")

    st.markdown('<div class="section-header">Upload Document</div>', unsafe_allow_html=True)
    uploaded = st.file_uploader(
        "upload",
        type=["md", "pdf", "txt"],
        label_visibility="collapsed",
    )
    if uploaded:
        upload_vendor = st.selectbox(
            "Document vendor",
            ["huawei", "cisco", "juniper", "mikrotik", "unknown"],
        )
        if st.button("Add to Knowledge Base"):
            with st.spinner("Processing..."):
                try:
                    n = add_uploaded_document(
                        uploaded.read(),
                        uploaded.name,
                        vendor=upload_vendor,
                    )
                    st.success(f"Added {n} chunks from {uploaded.name}")
                except Exception as e:
                    st.error(f"Upload failed: {e}")

    st.divider()

    col1, col2 = st.columns(2)
    with col1:
        if st.button("Clear Chat", use_container_width=True):
            st.session_state.memory.clear()
            st.session_state.quiz_state = None
            st.rerun()
    with col2:
        if st.button("Export PDF", use_container_width=True):
            msgs = st.session_state.memory.to_list()
            if msgs:
                path = export_chat_to_pdf(msgs)
                st.success(f"Saved: {path.name}")
            else:
                st.warning("No messages to export.")

    if st.session_state.quiz_score["total"] > 0:
        st.divider()
        st.markdown('<div class="section-header">Quiz Score</div>', unsafe_allow_html=True)
        c, t = (
            st.session_state.quiz_score["correct"],
            st.session_state.quiz_score["total"],
        )
        pct = round(c / t * 100)
        st.markdown(
            f'<div class="stats-card">'
            f'<div class="value">{pct}%</div>'
            f'<div class="label">{c} / {t} correct</div>'
            f'</div>',
            unsafe_allow_html=True,
        )


# ── Main area ─────────────────────────────────────────────────
mode_labels = {
    "learn":        ("Learn Mode",        "mode-learn"),
    "troubleshoot": ("Troubleshoot Mode", "mode-troubleshoot"),
    "quiz":         ("Quiz Mode",         "mode-quiz"),
    "exam":         ("Exam Mode",         "mode-quiz"),
    "codegen":      ("Code Generator",    "mode-codegen"),
}
label, badge_class = mode_labels[st.session_state.mode]
vendor_badge = st.session_state.vendor

st.markdown(
    f'<div style="display:flex;align-items:center;gap:10px;margin-bottom:1rem;">'
    f'<h2 style="margin:0;font-size:1.3rem;font-weight:700;">NetMind</h2>'
    f'<span class="mode-badge {badge_class}">{label}</span>'
    f'<span class="vendor-pill vendor-{vendor_badge}">{vendor_badge.title()}</span>'
    f'</div>',
    unsafe_allow_html=True,
)

# ── Render chat history ───────────────────────────────────────
chat_container = st.container()
with chat_container:
    for i, msg in enumerate(st.session_state.memory.to_list()):
        if msg["role"] == "human":
            st.markdown(
                f'<div class="msg-user">{msg["content"]}</div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f'<div class="msg-assistant">{msg["content"]}</div>',
                unsafe_allow_html=True,
            )
            sources = msg.get("sources", [])
            confidence = msg.get("confidence", 0)
            if sources:
                src_html = "".join(
                    f'<span class="source-tag">{s["source"].split("/")[-1]}</span>'
                    for s in sources[:4]
                )
                bar_width = min(100, int(confidence))
                st.markdown(
                    f'<div style="margin-top:6px;">{src_html}</div>'
                    f'<div class="confidence-bar" style="width:{bar_width}%"></div>'
                    f'<div style="font-size:0.7rem;color:#64748B;margin-top:2px;">'
                    f'Relevance: {confidence}%</div>',
                    unsafe_allow_html=True,
                )
            content = msg["content"]
            if detect_topology(content):
                img_b64 = render_topology(content)
                if img_b64:
                    with st.expander("Topology Diagram", expanded=True):
                        st.image(
                            base64.b64decode(img_b64),
                            use_column_width=True,
                        )


# ── Quiz mode UI ──────────────────────────────────────────────
if st.session_state.mode == "quiz":
    render_quiz_page(vendor_filter=st.session_state.vendor)

# ── Exam mode UI ───────────────────────────────────────────────
if st.session_state.mode == "exam":
    render_exam_page(vendor_filter=st.session_state.vendor)


# ── Code generator UI ─────────────────────────────────────────
if st.session_state.mode == "codegen":
    st.divider()
    st.markdown(
        '<div class="section-header">Script Generator</div>',
        unsafe_allow_html=True,
    )
    col1, col2, col3 = st.columns([3, 1, 1])
    with col1:
        task_input = st.text_input(
            "Task",
            placeholder="e.g. Configure OSPF on all routers in the topology...",
            label_visibility="collapsed",
        )
    with col2:
        lib = st.selectbox(
            "Library",
            ["netmiko", "napalm"],
            label_visibility="collapsed",
        )
    with col3:
        if st.button("Generate Script"):
            if task_input:
                with st.spinner("Writing script..."):
                    result = generate_script(
                        task=task_input,
                        vendor=st.session_state.vendor,
                        library=lib,
                    )
                    st.session_state["last_script"] = result
                    st.rerun()

    if "last_script" in st.session_state:
        sc = st.session_state["last_script"]
        st.code(sc["code"], language="python")
        col_a, col_b = st.columns(2)
        with col_a:
            if st.button("Download Script"):
                path = save_script(sc["code"], sc["task"])
                st.success(f"Saved: {path.name}")
        with col_b:
            st.download_button(
                "Copy to Clipboard",
                data=sc["code"],
                file_name="netmind_script.py",
                mime="text/plain",
            )


# ── Chat input ────────────────────────────────────────────────
if st.session_state.mode not in ("quiz", "codegen"):
    user_input = st.chat_input(
        placeholder={
            "learn":        "Ask anything about network engineering...",
            "troubleshoot": "Describe the network issue...",
        }.get(st.session_state.mode, "Type your message...")
    )

    if user_input:
        with st.spinner(""):
            response_placeholder = st.empty()
            full_response = ""

            for chunk in stream_query(
                user_input=user_input,
                memory=st.session_state.memory,
                mode=st.session_state.mode,
                vendor_filter=(
                    st.session_state.vendor
                    if st.session_state.vendor != "all"
                    else None
                ),
            ):
                full_response += chunk
                response_placeholder.markdown(
                    f'<div class="msg-assistant">{full_response}▌</div>',
                    unsafe_allow_html=True,
                )

            response_placeholder.empty()
        st.rerun()
