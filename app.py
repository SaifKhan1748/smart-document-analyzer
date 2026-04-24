"""
app.py – Smart Document Analyzer v2
Completely redesigned UI with premium dark theme, glassmorphism cards,
and live model selector.
"""
from __future__ import annotations
import time
from pathlib import Path
import streamlit as st
from config import settings
from src.utils.logger import get_logger

logger = get_logger(__name__)

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Smart Document Analyzer",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded",
    menu_items={"Get help": None, "Report a bug": None, "About": "Smart Document Analyzer v2"}
)

# ── Premium CSS Theme ─────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');

/* ── Base ── */
html, body, [class*="css"] { font-family: 'Space Grotesk', sans-serif; }
.stApp { background: linear-gradient(135deg, #0a0e1a 0%, #0d1224 50%, #0a1628 100%); }

/* ── Sidebar ── */
[data-testid="stSidebar"] {
    background: rgba(13,18,36,0.95) !important;
    border-right: 1px solid rgba(99,179,237,0.15) !important;
    backdrop-filter: blur(20px);
}
[data-testid="stSidebar"] * { color: #e2e8f0 !important; }

/* ── Headings ── */
h1,h2,h3 { color: #e2e8f0 !important; font-weight: 600 !important; letter-spacing: -0.3px; }

/* ── Tabs ── */
.stTabs [data-baseweb="tab-list"] {
    background: rgba(255,255,255,0.03) !important;
    border-radius: 12px !important;
    padding: 4px !important;
    border: 1px solid rgba(99,179,237,0.12) !important;
    gap: 2px;
}
.stTabs [data-baseweb="tab"] {
    color: #94a3b8 !important;
    border-radius: 8px !important;
    font-weight: 500 !important;
    font-size: 0.875rem !important;
    padding: 8px 18px !important;
    transition: all 0.2s ease !important;
}
.stTabs [aria-selected="true"] {
    background: linear-gradient(135deg, #1a56db, #0e3fa3) !important;
    color: #ffffff !important;
    box-shadow: 0 4px 15px rgba(26,86,219,0.4) !important;
}

/* ── Buttons ── */
.stButton > button {
    background: linear-gradient(135deg, #1a56db 0%, #1e429f 100%) !important;
    color: white !important;
    border: none !important;
    border-radius: 10px !important;
    font-family: 'Space Grotesk', sans-serif !important;
    font-weight: 600 !important;
    font-size: 0.875rem !important;
    padding: 10px 20px !important;
    transition: all 0.2s ease !important;
    box-shadow: 0 4px 12px rgba(26,86,219,0.3) !important;
}
.stButton > button:hover {
    transform: translateY(-1px) !important;
    box-shadow: 0 6px 20px rgba(26,86,219,0.5) !important;
    background: linear-gradient(135deg, #2563eb 0%, #1d4ed8 100%) !important;
}

/* ── Inputs ── */
.stTextInput > div > div > input,
.stTextArea > div > div > textarea,
.stSelectbox > div > div {
    background: rgba(255,255,255,0.05) !important;
    border: 1px solid rgba(99,179,237,0.2) !important;
    border-radius: 10px !important;
    color: #e2e8f0 !important;
    font-family: 'Space Grotesk', sans-serif !important;
}
.stTextInput > div > div > input:focus,
.stTextArea > div > div > textarea:focus {
    border-color: rgba(99,179,237,0.5) !important;
    box-shadow: 0 0 0 3px rgba(99,179,237,0.1) !important;
}

/* ── Metrics ── */
[data-testid="stMetric"] {
    background: rgba(255,255,255,0.03) !important;
    border: 1px solid rgba(99,179,237,0.12) !important;
    border-radius: 12px !important;
    padding: 16px !important;
}
[data-testid="stMetricValue"] { color: #63b3ed !important; font-weight: 700 !important; }
[data-testid="stMetricLabel"] { color: #94a3b8 !important; }

/* ── Info / Success / Error boxes ── */
.stInfo    { background: rgba(26,86,219,0.1)  !important; border-color: rgba(26,86,219,0.3)  !important; border-radius: 10px !important; }
.stSuccess { background: rgba(16,185,129,0.1) !important; border-color: rgba(16,185,129,0.3) !important; border-radius: 10px !important; }
.stError   { background: rgba(239,68,68,0.1)  !important; border-color: rgba(239,68,68,0.3)  !important; border-radius: 10px !important; }
.stWarning { background: rgba(245,158,11,0.1) !important; border-color: rgba(245,158,11,0.3) !important; border-radius: 10px !important; }

/* ── Expander ── */
[data-testid="stExpander"] {
    background: rgba(255,255,255,0.03) !important;
    border: 1px solid rgba(99,179,237,0.12) !important;
    border-radius: 10px !important;
}

/* ── Progress bar ── */
.stProgress > div > div > div { background: linear-gradient(90deg, #1a56db, #63b3ed) !important; border-radius: 4px !important; }

/* ── Divider ── */
hr { border-color: rgba(99,179,237,0.1) !important; }

/* ── File uploader ── */
[data-testid="stFileUploader"] {
    background: rgba(255,255,255,0.02) !important;
    border: 2px dashed rgba(99,179,237,0.2) !important;
    border-radius: 12px !important;
    padding: 8px !important;
    transition: all 0.2s ease !important;
}
[data-testid="stFileUploader"]:hover {
    border-color: rgba(99,179,237,0.4) !important;
    background: rgba(26,86,219,0.05) !important;
}

/* ── Dataframe ── */
[data-testid="stDataFrame"] { border: 1px solid rgba(99,179,237,0.12) !important; border-radius: 10px !important; overflow: hidden; }

/* ── Scrollbar ── */
::-webkit-scrollbar { width: 6px; height: 6px; }
::-webkit-scrollbar-track { background: rgba(255,255,255,0.02); }
::-webkit-scrollbar-thumb { background: rgba(99,179,237,0.3); border-radius: 3px; }
::-webkit-scrollbar-thumb:hover { background: rgba(99,179,237,0.5); }

/* ── Chat bubbles ── */
.user-msg {
    background: linear-gradient(135deg, #1a3a6e, #1e3a8a);
    color: #e0f2fe; border-radius: 18px 18px 4px 18px;
    padding: 12px 16px; margin: 6px 0 6px 15%;
    border: 1px solid rgba(99,179,237,0.2);
    box-shadow: 0 4px 12px rgba(0,0,0,0.3);
    font-size: 0.95rem; line-height: 1.6;
}
.bot-msg {
    background: rgba(255,255,255,0.04);
    color: #e2e8f0; border-radius: 18px 18px 18px 4px;
    padding: 14px 18px; margin: 6px 15% 6px 0;
    border: 1px solid rgba(99,179,237,0.15);
    border-left: 3px solid #1a56db;
    box-shadow: 0 4px 12px rgba(0,0,0,0.3);
    font-size: 0.95rem; line-height: 1.7;
}
.clearfix { clear: both; }

/* ── Source card ── */
.src-card {
    background: rgba(26,86,219,0.08);
    border: 1px solid rgba(26,86,219,0.2);
    border-radius: 10px; padding: 10px 14px; margin: 6px 0;
    font-size: 0.82rem; font-family: 'JetBrains Mono', monospace;
    color: #93c5fd; line-height: 1.5;
}
.src-card b { color: #60a5fa; }

/* ── Confidence badges ── */
.badge-high { color: #34d399; font-weight: 700; font-size: 0.8rem; background: rgba(52,211,153,0.1); padding: 2px 10px; border-radius: 20px; border: 1px solid rgba(52,211,153,0.3); }
.badge-med  { color: #fbbf24; font-weight: 700; font-size: 0.8rem; background: rgba(251,191,36,0.1);  padding: 2px 10px; border-radius: 20px; border: 1px solid rgba(251,191,36,0.3);  }
.badge-low  { color: #f87171; font-weight: 700; font-size: 0.8rem; background: rgba(248,113,113,0.1); padding: 2px 10px; border-radius: 20px; border: 1px solid rgba(248,113,113,0.3); }

/* ── Model badge ── */
.model-tag {
    display: inline-block; background: linear-gradient(135deg,rgba(26,86,219,0.3),rgba(30,64,175,0.3));
    color: #93c5fd; padding: 3px 12px; border-radius: 20px;
    font-size: 0.78rem; font-family: 'JetBrains Mono', monospace;
    border: 1px solid rgba(99,179,237,0.2); margin: 2px;
}

/* ── Hero header ── */
.hero-title {
    font-size: 1.9rem; font-weight: 700; letter-spacing: -0.5px;
    background: linear-gradient(135deg, #63b3ed, #a78bfa, #60a5fa);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    background-clip: text; margin-bottom: 4px;
}
.hero-sub { color: #64748b; font-size: 0.9rem; margin-bottom: 20px; }

/* ── Stat card ── */
.stat-card {
    background: rgba(255,255,255,0.03); border: 1px solid rgba(99,179,237,0.12);
    border-radius: 12px; padding: 16px; text-align: center;
}
.stat-val { font-size: 1.5rem; font-weight: 700; color: #63b3ed; }
.stat-lbl { font-size: 0.75rem; color: #64748b; margin-top: 2px; }

/* ── No-doc placeholder ── */
.no-doc {
    text-align: center; padding: 60px 20px; color: #475569;
}
.no-doc .icon { font-size: 3rem; margin-bottom: 12px; }
.no-doc p { font-size: 1rem; }
</style>
""", unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
#  GROQ MODEL REGISTRY  – all currently live models as of 2025
# ─────────────────────────────────────────────────────────────────────────────
GROQ_MODELS = {
    "llama-3.3-70b-versatile":   "Llama 3.3 70B  ⚡ Best quality",
    "llama-3.1-8b-instant":      "Llama 3.1 8B   🚀 Fastest",
    "llama-3.1-70b-versatile":   "Llama 3.1 70B  💪 Powerful",
    "gemma2-9b-it":              "Gemma 2 9B     🎯 Balanced",
    "mixtral-8x7b-32768":        "Mixtral 8x7B   📚 Long docs",
    "llama3-8b-8192":            "Llama 3 8B     ⚡ Fast",
}


# ── Session state ─────────────────────────────────────────────────────────────
def _init():
    defaults = {
        "chat_history":      [],
        "indexed_documents": [],
        "active_filter_doc": None,
        "selected_model":    "llama-3.3-70b-versatile",
        "show_thinking":     False,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v
_init()


# ── Cached resources ──────────────────────────────────────────────────────────
@st.cache_resource(show_spinner="⚡ Loading vector store…")
def get_vs():
    from src.embeddings.vectorstore import VectorStoreManager
    return VectorStoreManager()

@st.cache_resource(show_spinner="🔍 Initialising retrieval agent…")
def get_agent(_vs):
    from src.retrieval.agent import RetrievalAgent
    return RetrievalAgent(_vs)

@st.cache_resource(show_spinner="🤖 Loading AI model…")
def get_chain():
    from src.generation.rag_chain import RAGChain
    return RAGChain()


def _get_llm_direct():
    """Build a fresh LLM using the currently selected model (not cached)."""
    model = st.session_state.get("selected_model", "llama-3.3-70b-versatile")
    settings.GROQ_MODEL = model
    try:
        from langchain_groq import ChatGroq
        return ChatGroq(
            api_key=settings.GROQ_API_KEY,
            model=model,
            temperature=0.1,
            max_tokens=2048,
        )
    except Exception as e:
        st.error(f"LLM error: {e}")
        return None


# ─────────────────────────────────────────────────────────────────────────────
#  SIDEBAR
# ─────────────────────────────────────────────────────────────────────────────
def sidebar():
    with st.sidebar:
        # Logo / header
        st.markdown("""
        <div style='padding: 8px 0 16px 0;'>
            <div style='font-size:1.3rem; font-weight:700; color:#63b3ed; letter-spacing:-0.3px;'>
                🧠 Smart Doc Analyzer
            </div>
        </div>
        """, unsafe_allow_html=True)

        # ── Model Selector ─────────────────────────────────────────────────
        st.markdown("#### 🤖 AI Model")
        model_choice = st.selectbox(
            "Model",
            list(GROQ_MODELS.keys()),
            format_func=lambda k: GROQ_MODELS[k],
            index=list(GROQ_MODELS.keys()).index(
                st.session_state.get("selected_model", "llama-3.3-70b-versatile")
            ),
            label_visibility="collapsed",
        )
        if model_choice != st.session_state["selected_model"]:
            st.session_state["selected_model"] = model_choice
            settings.GROQ_MODEL = model_choice

        st.markdown(f'<span class="model-tag">⚡ {model_choice}</span>', unsafe_allow_html=True)
        st.divider()

        # ── PDF Upload ─────────────────────────────────────────────────────
        st.markdown("#### 📥 Upload PDFs")
        files = st.file_uploader(
            "Drop PDFs here",
            type=["pdf"],
            accept_multiple_files=True,
            label_visibility="collapsed",
            help="Supports multi-column, scanned, and table-heavy PDFs",
        )
        if files:
            c1, c2 = st.columns([3, 2])
            btn   = c1.button("⚡ Process", type="primary", use_container_width=True)
            force = c2.checkbox("Re-index", help="Force re-parse even if cached")
            if btn:
                _process_files(files, force)

        st.divider()

        # ── Indexed Documents ──────────────────────────────────────────────
        st.markdown("#### 📚 Indexed Documents")
        try:
            vs   = get_vs()
            docs = vs.list_documents()
            st.session_state["indexed_documents"] = [d["source"] for d in docs]

            if not docs:
                st.markdown('<div style="color:#475569;font-size:0.85rem;padding:8px 0;">No documents yet. Upload a PDF above.</div>', unsafe_allow_html=True)
            else:
                stats = vs.get_stats()
                col1, col2 = st.columns(2)
                col1.metric("Documents", len(docs))
                col2.metric("Chunks", stats["total_chunks"])
                st.markdown("")
                for doc in docs:
                    c1, c2 = st.columns([5, 1])
                    c1.markdown(
                        f"<div style='font-size:0.82rem;color:#93c5fd;'>📄 <b>{doc['source'][:28]}</b>"
                        f"<br><span style='color:#475569;font-size:0.75rem;'>{doc['chunks']} chunks · {doc['pages']} pages</span></div>",
                        unsafe_allow_html=True
                    )
                    if c2.button("🗑", key=f"del_{doc['source']}", help=f"Delete {doc['source']}"):
                        vs.delete_document(doc["source"])
                        st.rerun()
        except Exception as e:
            st.warning(f"Vector store: {e}")

        st.divider()

        # ── Retrieval Settings ─────────────────────────────────────────────
        with st.expander("⚙️ Retrieval Settings"):
            settings.RETRIEVER_TOP_K = st.slider("Candidates (top-k)", 3, 20, settings.RETRIEVER_TOP_K)
            settings.RERANKER_TOP_N  = st.slider("After reranking",    1, 10, settings.RERANKER_TOP_N)
            if st.session_state["indexed_documents"]:
                opt = st.selectbox(
                    "Filter to document:",
                    ["All documents"] + st.session_state["indexed_documents"],
                )
                st.session_state["active_filter_doc"] = None if opt == "All documents" else opt

        # ── Utilities ──────────────────────────────────────────────────────
        if st.button("🗑 Clear chat history", use_container_width=True):
            st.session_state["chat_history"] = []
            try: get_chain().clear_history()
            except: pass
            st.rerun()



def _process_files(files, force: bool):
    from src.ingestion.document_processor import DocumentProcessor
    from src.chunking.chunker import SmartChunker

    proc    = DocumentProcessor()
    chunker = SmartChunker()
    vs      = get_vs()
    prog    = st.sidebar.progress(0, "Starting…")
    status  = st.sidebar.empty()

    for i, f in enumerate(files):
        status.info(f"📄 Processing **{f.name}**…")
        prog.progress(i / len(files), f"Parsing {f.name}…")
        dest = Path(settings.UPLOAD_DIR) / f.name
        dest.write_bytes(f.read())
        try:
            parsed = proc.process(dest, force_reprocess=force)
            prog.progress((i + 0.5) / len(files), f"Indexing {f.name}…")
            chunks = chunker.chunk(parsed)
            added  = vs.index_documents(chunks)
            st.sidebar.success(f"✓ {f.name}: **{added}** chunks indexed")
        except Exception as e:
            st.sidebar.error(f"✗ {f.name}: {e}")
            logger.error(f"Processing failed for {f.name}: {e}")

    prog.progress(1.0, "✅ Done!")
    status.empty()
    time.sleep(0.8)
    prog.empty()
    st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
#  MAIN AREA
# ─────────────────────────────────────────────────────────────────────────────
def main_area():
    # Hero header
    st.markdown("""
    <div class="hero-title">Smart Document Analyzer</div>
    <div class="hero-sub">Ask questions · Get cited answers · Analyze any PDF instantly</div>
    """, unsafe_allow_html=True)

    t1, t2, t3, t4, t5 = st.tabs([
        "💬 Chat",
        "📋 Summary",
        "📊 Tables",
        "🔬 Analysis",
        "📈 Evaluation",
    ])
    with t1: tab_chat()
    with t2: tab_summary()
    with t3: tab_tables()
    with t4: tab_advanced()
    with t5: tab_eval()


# ── NO DOCUMENTS helper ───────────────────────────────────────────────────────
def _no_docs_msg():
    st.markdown("""
    <div class="no-doc">
        <div class="icon">📄</div>
        <p><b>No documents indexed yet</b><br>
        Upload a PDF using the sidebar to get started.</p>
    </div>
    """, unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
#  TAB 1 – CHAT
# ─────────────────────────────────────────────────────────────────────────────
def tab_chat():
    if not st.session_state["indexed_documents"]:
        _no_docs_msg()
        return

    # Display chat history
    chat_container = st.container()
    with chat_container:
        if not st.session_state["chat_history"]:
            st.markdown("""
            <div style='text-align:center;padding:40px 20px;color:#475569;'>
                <div style='font-size:2rem;margin-bottom:8px;'>💬</div>
                <p style='font-size:0.95rem;'>Ask anything about your documents.<br>
                I'll answer with precise, page-level citations.</p>
            </div>
            """, unsafe_allow_html=True)

        for msg in st.session_state["chat_history"]:
            if msg["role"] == "user":
                st.markdown(
                    f'<div class="user-msg">🧑 {msg["content"]}</div><div class="clearfix"></div>',
                    unsafe_allow_html=True
                )
            else:
                st.markdown(
                    f'<div class="bot-msg">🤖 {msg["content"]}</div><div class="clearfix"></div>',
                    unsafe_allow_html=True
                )
                # Citations
                if msg.get("citations"):
                    with st.expander(f"📎 {len(msg['citations'])} source(s)  ·  click to expand"):
                        for c in msg["citations"]:
                            st.markdown(
                                f'<div class="src-card">'
                                f'<b>📄 {c.source}</b> &nbsp;·&nbsp; Page {c.page_number} &nbsp;·&nbsp; <i>{c.chunk_type}</i><br>'
                                f'<span style="color:#64748b;">{c.excerpt[:250]}…</span>'
                                f'</div>',
                                unsafe_allow_html=True
                            )
                # Confidence badge
                if "confidence" in msg:
                    conf = msg["confidence"]
                    if conf >= 0.7:
                        badge = f'<span class="badge-high">✓ {conf:.0%} confidence</span>'
                    elif conf >= 0.4:
                        badge = f'<span class="badge-med">~ {conf:.0%} confidence</span>'
                    else:
                        badge = f'<span class="badge-low">⚠ {conf:.0%} confidence</span>'
                    st.markdown(badge, unsafe_allow_html=True)

    st.divider()

    # Input
    with st.form("chat_form", clear_on_submit=True):
        c1, c2 = st.columns([6, 1])
        q    = c1.text_input(
            "Ask a question",
            placeholder="e.g. What are the main findings? What does Table 3 show?",
            label_visibility="collapsed",
        )
        send = c2.form_submit_button("Send ➤", type="primary", use_container_width=True)

    if send and q.strip():
        st.session_state["chat_history"].append({"role": "user", "content": q})
        with st.spinner(f"🤖 Thinking with **{st.session_state['selected_model']}**…"):
            _run_chat(q)
        st.rerun()


def _run_chat(query: str):
    try:
        vs     = get_vs()
        agent  = get_agent(vs)
        filt   = ({"source": st.session_state["active_filter_doc"]}
                  if st.session_state["active_filter_doc"] else None)
        ret    = agent.retrieve(query, filter_meta=filt)

        # Use the selected model directly
        llm = _get_llm_direct()
        if llm is None:
            raise ValueError("LLM could not be initialised. Check GROQ_API_KEY in .env")

        # Build messages
        from langchain_core.messages import SystemMessage, HumanMessage
        from src.generation.rag_chain import SYSTEM_PROMPT

        ctx = ret.context or "No relevant context found."
        messages = [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(content=f"DOCUMENT CONTEXT:\n{ctx}\n\nQUESTION: {query}"),
        ]
        response = llm.invoke(messages)
        answer   = response.content.strip()

        st.session_state["chat_history"].append({
            "role": "assistant",
            "content": answer,
            "citations": ret.citations,
            "confidence": _confidence(answer, ret),
        })
    except Exception as e:
        logger.error(f"Chat error: {e}")
        st.session_state["chat_history"].append({
            "role": "assistant",
            "content": f"⚠️ **Error:** {e}\n\nTip: Check that your `GROQ_API_KEY` in `.env` is valid and the model `{st.session_state['selected_model']}` is available.",
            "citations": [], "confidence": 0.0,
        })


def _confidence(answer: str, ret) -> float:
    score = 0.5
    if len(ret.source_chunks) >= 3: score += 0.2
    elif len(ret.source_chunks) >= 1: score += 0.1
    if "[Source:" in answer or "Page" in answer: score += 0.15
    for w in ["may not", "unclear", "not sufficient", "cannot determine"]:
        if w in answer.lower(): score -= 0.15; break
    return max(0.0, min(1.0, score))


# ─────────────────────────────────────────────────────────────────────────────
#  TAB 2 – SUMMARY
# ─────────────────────────────────────────────────────────────────────────────
def tab_summary():
    if not st.session_state["indexed_documents"]:
        _no_docs_msg(); return

    c1, c2 = st.columns([3, 2])
    doc  = c1.selectbox("Document", ["All documents"] + st.session_state["indexed_documents"])
    mode = c2.radio("Type", ["Executive Summary", "Key Points"], horizontal=True)

    if st.button("🚀 Generate Summary", type="primary"):
        with st.spinner(f"Generating {mode.lower()} with {st.session_state['selected_model']}…"):
            try:
                vs   = get_vs()
                filt = None if doc == "All documents" else {"source": doc}
                res  = vs.search("overview introduction findings conclusion methodology results", k=20, filter_meta=filt)
                if not res:
                    st.warning("No relevant content found. Make sure the document is indexed."); return
                ctx  = "\n\n---\n\n".join(
                    f"[{d.metadata.get('source','?')}, p.{d.metadata.get('page_number','?')}]\n{d.page_content}"
                    for d in res)
                key  = "summary" if "Executive" in mode else "key_points"
                llm  = _get_llm_direct()
                from src.generation.rag_chain import ANALYSIS_PROMPT
                from langchain_core.messages import SystemMessage, HumanMessage
                prompts = {
                    "summary":    "Provide a comprehensive executive summary. Include: main topic, key arguments, important findings, conclusions. Cite page numbers.",
                    "key_points": "Extract the 10 most important points. Numbered list. Each point cites its source page.",
                }
                messages = [
                    SystemMessage(content=ANALYSIS_PROMPT),
                    HumanMessage(content=f"DOCUMENT CONTEXT:\n{ctx}\n\nINSTRUCTION: {prompts[key]}")
                ]
                result = llm.invoke(messages)
                st.markdown(result.content)
            except Exception as e:
                st.error(f"Summary failed: {e}")


# ─────────────────────────────────────────────────────────────────────────────
#  TAB 3 – TABLES
# ─────────────────────────────────────────────────────────────────────────────
def tab_tables():
    if not st.session_state["indexed_documents"]:
        _no_docs_msg(); return

    doc = st.selectbox("Document", ["All documents"] + st.session_state["indexed_documents"], key="tbl_doc")

    if st.button("🔍 Find Tables", type="primary"):
        with st.spinner("Searching for tables…"):
            try:
                vs   = get_vs()
                filt = {"chunk_type": "table"}
                if doc != "All documents": filt["source"] = doc
                results = vs.search("table data statistics figures numbers", k=30, filter_meta=filt)
                tables  = [r for r in results if r.metadata.get("chunk_type") == "table"]

                if not tables:
                    st.info("No table chunks found. Tables are extracted automatically during PDF processing.")
                    return

                st.success(f"Found **{len(tables)}** table chunk(s)")
                for i, t in enumerate(tables, 1):
                    with st.expander(
                        f"📊 Table {i}  ·  {t.metadata.get('source','?')}  ·  "
                        f"Page {t.metadata.get('page_number','?')}",
                        expanded=(i == 1)
                    ):
                        st.markdown(t.page_content)
            except Exception as e:
                st.error(f"Table extraction failed: {e}")


# ─────────────────────────────────────────────────────────────────────────────
#  TAB 4 – ADVANCED ANALYSIS
# ─────────────────────────────────────────────────────────────────────────────
def tab_advanced():
    if not st.session_state["indexed_documents"]:
        _no_docs_msg(); return

    st.markdown("#### 🔬 Custom Analysis Prompt")
    prompt = st.text_area(
        "Instruction",
        value="Compare and contrast the main arguments across all documents. Highlight agreements and contradictions. Cite specific page numbers for each point.",
        height=100,
        label_visibility="collapsed",
    )

    c1, c2, c3 = st.columns(3)
    doc = c1.selectbox("Scope", ["All documents"] + st.session_state["indexed_documents"], key="adv_doc")
    k   = c2.slider("Context chunks", 10, 50, 20)
    c3.markdown("<br>", unsafe_allow_html=True)
    run = c3.button("🚀 Run Analysis", type="primary", use_container_width=True)

    if run:
        with st.spinner(f"Running deep analysis with {st.session_state['selected_model']}…"):
            try:
                vs   = get_vs()
                filt = None if doc == "All documents" else {"source": doc}
                res  = vs.search(prompt[:200], k=k, filter_meta=filt)
                if not res:
                    st.warning("No relevant context found."); return
                ctx  = "\n\n---\n\n".join(
                    f"[{d.metadata.get('source','?')}, p.{d.metadata.get('page_number','?')}]\n{d.page_content}"
                    for d in res)
                from langchain_core.messages import SystemMessage, HumanMessage
                from src.generation.rag_chain import ANALYSIS_PROMPT
                llm = _get_llm_direct()
                messages = [
                    SystemMessage(content=ANALYSIS_PROMPT),
                    HumanMessage(content=f"DOCUMENT CONTEXT:\n{ctx}\n\nINSTRUCTION: {prompt}")
                ]
                result = llm.invoke(messages)
                st.markdown(result.content)

                with st.expander(f"📎 {len(res)} source chunks used"):
                    for d in res[:10]:
                        st.markdown(
                            f'<div class="src-card"><b>{d.metadata.get("source","?")}</b> · '
                            f'p.{d.metadata.get("page_number","?")} · {d.metadata.get("chunk_type","text")}</div>',
                            unsafe_allow_html=True
                        )
            except Exception as e:
                st.error(f"Analysis failed: {e}")


# ─────────────────────────────────────────────────────────────────────────────
#  TAB 5 – EVALUATION
# ─────────────────────────────────────────────────────────────────────────────
def tab_eval():
    if not st.session_state["indexed_documents"]:
        _no_docs_msg(); return

    st.markdown("""
    <div style='background:rgba(26,86,219,0.08);border:1px solid rgba(26,86,219,0.2);border-radius:10px;padding:12px 16px;margin-bottom:16px;font-size:0.88rem;color:#93c5fd;'>
    📊 <b>RAGAS Evaluation</b> — Tests pipeline quality using Faithfulness, Answer Relevancy, Context Precision and Recall.<br>
    Format: <code style="color:#a78bfa;">question | expected answer</code> (one per line)
    </div>
    """, unsafe_allow_html=True)

    sample = "What is the main topic of the document? | The document discusses ...\nWhat methodology was used? | The study employed ..."
    test_input = st.text_area("Test cases", value=sample, height=150, label_visibility="collapsed")

    if st.button("▶ Run Evaluation", type="primary"):
        lines = [l.strip() for l in test_input.strip().split("\n") if "|" in l and l.strip()]
        if not lines:
            st.warning("No valid test cases. Use format: question | expected answer"); return

        from src.evaluation.evaluator import RAGASEvaluator, TestCase
        import pandas as pd

        cases = [TestCase(l.split("|")[0].strip(), l.split("|")[1].strip()) for l in lines]

        with st.spinner(f"Evaluating {len(cases)} test case(s)…"):
            try:
                vs        = get_vs()
                chain     = get_chain()
                evaluator = RAGASEvaluator(chain, get_agent(vs))
                report    = evaluator.evaluate(cases)
                s         = report.summary()

                st.success(f"Evaluation complete — Overall score: **{s['overall_score']:.1%}**")

                cols = st.columns(4)
                for col, (label, key) in zip(cols, [
                    ("Faithfulness",  "avg_faithfulness"),
                    ("Relevancy",     "avg_answer_relevancy"),
                    ("Precision",     "avg_context_precision"),
                    ("Recall",        "avg_context_recall"),
                ]):
                    col.metric(label, f"{s[key]:.1%}")

                st.markdown("#### Per-case Results")
                rows = [{
                    "Question":  r.question[:65] + "…",
                    "Faith.":    f"{r.faithfulness:.2f}",
                    "Relev.":    f"{r.answer_relevancy:.2f}",
                    "Prec.":     f"{r.context_precision:.2f}",
                    "Recall":    f"{r.context_recall:.2f}",
                    "Avg ⭐":    f"{r.avg_score:.2f}",
                } for r in report.results]
                st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

            except Exception as e:
                st.error(f"Evaluation failed: {e}")


# ─────────────────────────────────────────────────────────────────────────────
#  ENTRY POINT
# ─────────────────────────────────────────────────────────────────────────────
def main():
    sidebar()
    main_area()

if __name__ == "__main__":
    main()
