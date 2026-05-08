"""
SmartHealth - Streamlit Application

A patient-friendly RAG chatbot that answers health questions using MedlinePlus data.
Includes robust error handling, step-by-step execution tracking, and debug visibility.
"""

import streamlit as st
import logging
import os
import sys
import time
from pathlib import Path
from dotenv import load_dotenv

# Add parent directory to path so src modules can be imported
sys.path.insert(0, str(Path(__file__).parent.parent))

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# ============================================================================
# PAGE CONFIGURATION
# ============================================================================

st.set_page_config(
    page_title="SmartHealth",
    page_icon="💬",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ============================================================================
# STYLING
# ============================================================================

st.markdown("""
<style>
    .main-header {
        color: #1f77b4;
        text-align: center;
        font-size: 2.5em;
        margin-bottom: 0.5em;
    }
    .disclaimer-box {
        background-color: #fff3cd;
        border: 2px solid #ffb3b3;
        border-radius: 5px;
        padding: 15px;
        margin: 10px 0;
        font-weight: bold;
    }
    .emergency-box {
        background-color: #f8d7da;
        border: 2px solid #f5c6cb;
        border-radius: 5px;
        padding: 20px;
        margin: 15px 0;
        font-weight: bold;
        color: #721c24;
    }
    .evidence-section {
        background-color: #f8f9fa;
        border-left: 4px solid #1f77b4;
        padding: 10px;
        margin: 10px 0;
        border-radius: 3px;
    }
    .citation-link {
        color: #1f77b4;
        text-decoration: none;
        font-weight: 500;
    }
    div[data-testid="stAlert"] * {
        color: #111 !important;
    }
</style>
""", unsafe_allow_html=True)

# ============================================================================
# SESSION STATE INITIALIZATION
# ============================================================================

if 'retriever' not in st.session_state:
    st.session_state.retriever = None

if 'messages' not in st.session_state:
    st.session_state.messages = []

if 'last_debug' not in st.session_state:
    st.session_state.last_debug = {}

if 'index_ready' not in st.session_state:
    st.session_state.index_ready = False

if 'last_evidence' not in st.session_state:
    st.session_state.last_evidence = []

if 'debug_mode' not in st.session_state:
    st.session_state.debug_mode = False


# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

def check_index_exists() -> bool:
    """Check if FAISS index exists."""
    base_path = Path(__file__).parent.parent
    index_path = base_path / "data" / "index" / "faiss.index"
    metadata_path = base_path / "data" / "index" / "chunk_metadata.json"
    return index_path.exists() and metadata_path.exists()


def build_index():
    """Build the FAISS index from scratch."""
    with st.spinner("🔨 Building index... This may take a few minutes"):
        try:
            # Step 1: Parse XML
            st.info("📄 Parsing MedlinePlus XML...")
            from src.parse.parse_medlineplus_xml import parse_health_topics, save_topics_jsonl
            
            base_path = Path(__file__).parent.parent
            xml_path = base_path / "data" / "mplus_dataset.xml"
            if not xml_path.exists():
                xml_path = base_path / "mplus_dataset.xml"
            topics_path = base_path / "data" / "processed" / "topics.jsonl"
            
            if not xml_path.exists():
                st.error(f"XML file not found at {xml_path}")
                return False
            
            topics = parse_health_topics(xml_path)
            save_topics_jsonl(topics, topics_path)
            st.success(f"Parsed {len(topics)} health topics")
            
            # Step 2: Chunk topics
            st.info("Chunking topics...")
            from src.chunking.chunk_topics import load_topics_jsonl, chunk_topics, save_chunks_jsonl
            from src.chunking.chunk_topics import load_config
            
            config = load_config()
            topics = load_topics_jsonl(topics_path)
            chunks = chunk_topics(topics, config['chunk_size_words'], config['chunk_overlap_words'])
            
            chunks_path = base_path / "data" / "processed" / "chunks.jsonl"
            save_chunks_jsonl(chunks, chunks_path)
            st.success(f"Created {len(chunks)} chunks")
            
            # Step 3: Build FAISS index
            st.info("Building FAISS index...")
            from src.index.build_faiss_index import load_chunks_jsonl, build_faiss_index, save_index
            
            chunks = load_chunks_jsonl(chunks_path)
            index, chunks_aligned = build_faiss_index(chunks)
            
            index_path = base_path / "data" / "index" / "faiss.index"
            metadata_path = base_path / "data" / "index" / "chunk_metadata.json"
            save_index(index, chunks_aligned, index_path, metadata_path)
            st.success("FAISS index built successfully")
            
            st.session_state.index_built = True
            return True
            
        except Exception as e:
            logger.error(f"Error building index: {e}")
            st.error(f"Error building index: {e}")
            return False


def load_retriever():
    """Load FAISS retriever."""
    if st.session_state.retriever is not None:
        return True
    
    try:
        from src.retrieval.retrieve import create_retriever
        st.session_state.retriever = create_retriever()
        return True
    except Exception as e:
        logger.error(f"Error loading retriever: {e}")
        return False


def detect_red_flags(query: str) -> tuple:
    """Detect red flags in user query. Returns (is_flag, reason, matched_terms)."""
    try:
        from src.safety.red_flags import detect_red_flags
        return detect_red_flags(query)
    except Exception as e:
        logger.error(f"Error in red flag detection: {e}")
        return False, "", []


def retrieve_evidence(query: str, top_k: int = 5) -> list:
    """Retrieve evidence chunks for a query."""
    try:
        if st.session_state.retriever is None:
            if not load_retriever():
                return []
        
        return st.session_state.retriever.retrieve(query, top_k)
    except Exception as e:
        logger.error(f"Error retrieving evidence: {e}")
        return []


def generate_answer(query: str, evidence_chunks: list) -> dict:
    """Generate answer from evidence."""
    try:
        from src.llm.generate import generate_answer as gen_answer
        return gen_answer(query, evidence_chunks)
    except Exception as e:
        logger.error(f"Error generating answer: {e}")
        return {
            "answer": "I encountered an error while processing your query. Please try again.",
            "citations": [],
            "disclaimer": "",
            "success": False
        }


def generate_answer_extractive(query: str, evidence_chunks: list) -> dict:
    """Generate extractive answer (fallback when LLM fails)."""
    try:
        from src.llm.generate import generate_answer_extractive
        return generate_answer_extractive(query, evidence_chunks)
    except Exception as e:
        logger.error(f"Error in extractive fallback: {e}")
        # Last resort: just concat evidence
        if evidence_chunks:
            snippets = [chunk.get("text", "")[:200] for chunk in evidence_chunks[:3]]
            answer = " ".join(snippets)
            return {
                "answer": answer,
                "citations": [{"title": c.get("title"), "url": c.get("url")} for c in evidence_chunks[:3]],
                "disclaimer": "This is a summary of available evidence.",
                "success": False
            }
        return {
            "answer": "No information available.",
            "citations": [],
            "disclaimer": "",
            "success": False
        }


def verify_answer(response: dict, evidence_chunks: list) -> tuple:
    """Verify generated answer. Returns (passed, issues_list)."""
    try:
        from src.verify.verifier import verify_answer as verify
        return verify(response, evidence_chunks)
    except Exception as e:
        logger.error(f"Error verifying answer: {e}")
        return False, [str(e)]


# ============================================================================
# SIDEBAR
# ============================================================================

with st.sidebar:
    st.markdown("### ⚙️ Settings & Tools")
    
    st.markdown("---")
    
    # Debug mode toggle
    st.session_state.debug_mode = st.checkbox("🐛 Debug Mode", value=st.session_state.debug_mode)
    
    st.markdown("---")
    
    # Index status
    if check_index_exists():
        st.success("✓ Index ready")
    else:
        st.warning("⚠️ Index not built yet")
    
    # Rebuild index button
    if st.button("🔨 Build / Rebuild Index", key="rebuild_index"):
        if build_index():
            st.session_state.retriever = None  # Reset retriever
            load_retriever()
            st.session_state.index_ready = True
            st.success("✓ Index rebuilt successfully!")
            st.rerun()
        else:
            st.error("Failed to rebuild index")
    
    st.markdown("---")
    
    # OpenAI API key status
    api_key = os.getenv('OPENAI_API_KEY')
    if api_key:
        st.info("✓ OpenAI API key detected - using GPT-3.5")
        mode = "LLM-based (OpenAI)"
    else:
        st.info("📌 No OpenAI key - using extractive summarization")
        mode = "Extractive"
    
    st.markdown(f"**Generation Mode:** {mode}")
    
    st.markdown("---")
    
    # Debug information
    if st.session_state.debug_mode:
        st.markdown("### 🔍 Debug Info")
        
        # Basic state
        st.json({
            "index_ready": st.session_state.index_ready,
            "message_count": len(st.session_state.messages),
            "last_evidence_count": len(st.session_state.last_evidence),
            "retriever_loaded": st.session_state.retriever is not None,
            "api_key_present": bool(api_key)
        })
        
        # Last pipeline debug info
        if st.session_state.last_debug:
            st.markdown("**Last Pipeline Execution:**")
            st.json(st.session_state.last_debug)
        
        # Last retrieved scores
        if st.session_state.last_evidence:
            st.markdown("**Last Retrieved Scores:**")
            for i, chunk in enumerate(st.session_state.last_evidence[:5]):
                score = float(chunk.get("score", 0.0))
                title = chunk.get("title", "Unknown")[:40]
                st.metric(f"Chunk {i+1}", f"{score:.3f}", title)
    
    st.markdown("---")
    
    # Info
    st.markdown("### ℹ️ About SmartHealth")
    st.markdown("""
    SmartHealth is a patient-friendly chatbot that answers health questions 
    using evidence from **MedlinePlus**.
    
    **Limitations:**
    - NOT a diagnostic tool
    - NOT a replacement for professional medical advice
    - For emergencies, call 911
    - Always consult a healthcare provider
    
    **Data Source:** MedlinePlus Health Topics
    """)


# ============================================================================
# MAIN CONTENT
# ============================================================================

st.markdown("<h1 class='main-header'>💬 SmartHealth</h1>", unsafe_allow_html=True)
st.markdown(
    "<p style='text-align: center; color: #666; font-size: 1.1em;'>"
    "Evidence-based health information from MedlinePlus"
    "</p>",
    unsafe_allow_html=True
)

# ============================================================================
# CHAT INTERFACE
# ============================================================================

st.markdown("---")

# Keep index status synced
st.session_state.index_ready = check_index_exists()

# Show warning if index not built, but still allow input
if not st.session_state.index_ready:
    st.warning("⚠️ **Index not found.** Click 'Build Index' in the sidebar to get started.")

# ============================================================================
# RENDER CHAT HISTORY (on every run)
# ============================================================================

if st.session_state.messages:
    for message in st.session_state.messages:
        with st.chat_message(message.get("role", "assistant")):
            content = message.get("content", "")
            st.markdown(content)
            
            # Render citations if present
            msg_citations = message.get("citations", [])
            if msg_citations:
                st.markdown("**Citations**")
                for idx, citation in enumerate(msg_citations, 1):
                    title = citation.get("title", "Unknown")
                    url = citation.get("url", "#")
                    source = citation.get("source", "MedlinePlus")
                    st.markdown(f"{idx}. [{title}]({url}) - {source}")

# Show last retrieved evidence in expander
if st.session_state.last_evidence:
    with st.expander("ℹ️ Last Retrieved Evidence"):
        for idx, chunk in enumerate(st.session_state.last_evidence, 1):
            title = chunk.get("title", "Unknown")
            score = float(chunk.get("score", 0.0))
            url = chunk.get("url", "#")
            text = chunk.get("text", "")
            snippet = text[:300] if text else "(No text available)"
            st.markdown(
                f"**{idx}. {title}**  \n"
                f"Relevance Score: `{score:.3f}`  \n"
                f"[View Source]({url})  \n"
                f"```\n{snippet}...\n```"
            )

# ============================================================================
# USER INPUT & PIPELINE
# ============================================================================

prompt = st.chat_input("Ask a health question...")

if prompt is not None and prompt.strip():
    # Check if index is ready
    if not st.session_state.index_ready:
        st.error("❌ Please build the index first using the button in the sidebar.")
    else:
        # ====================================================================
        # STEP 0: APPEND + RENDER USER MESSAGE IMMEDIATELY
        # ====================================================================
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)
        
        # ====================================================================
        # STEPS 1-4: RESPONSE PIPELINE (try/except wraps entire pipeline)
        # ====================================================================
        with st.chat_message("assistant"):
            assistant_response = None
            debug_log = {
                "steps": [],
                "total_duration_ms": 0,
                "error": None
            }
            
            pipeline_start_time = time.time()
            
            try:
                # ============================================================
                # STEP 1: RED FLAG DETECTION
                # ============================================================
                step_name = "red_flag_detect"
                step_start = time.time()
                
                is_red_flag, reason, matched_terms = detect_red_flags(prompt)
                
                step_duration_ms = int((time.time() - step_start) * 1000)
                debug_log["steps"].append({
                    "step": step_name,
                    "duration_ms": step_duration_ms,
                    "result": "red_flag_detected" if is_red_flag else "safe"
                })
                
                if is_red_flag:
                    # Escalation path - do not continue with retrieval/generation
                    escalation_message = (
                        "🚨 **This appears to be a medical emergency.** "
                        "Please call **911** (or your local emergency number) "
                        "or go to the nearest emergency room immediately."
                    )
                    st.markdown(escalation_message)
                    assistant_response = {
                        "role": "assistant",
                        "content": escalation_message,
                        "citations": []
                    }
                    
                    if st.session_state.debug_mode:
                        st.info(f"🔴 Red flag detected: {matched_terms}")
                
                else:
                    # ========================================================
                    # STEP 2: RETRIEVAL
                    # ========================================================
                    step_name = "retrieval"
                    step_start = time.time()
                    
                    with st.spinner("🔍 Searching MedlinePlus evidence..."):
                        evidence = retrieve_evidence(prompt, top_k=5)
                    
                    st.session_state.last_evidence = evidence
                    top_scores = [float(chunk.get("score", 0.0)) for chunk in evidence]
                    
                    step_duration_ms = int((time.time() - step_start) * 1000)
                    debug_log["steps"].append({
                        "step": step_name,
                        "duration_ms": step_duration_ms,
                        "retrieved_k": len(evidence),
                        "top_scores": [f"{s:.3f}" for s in top_scores[:5]]
                    })
                    
                    if st.session_state.debug_mode:
                        st.info(f"📊 Retrieved {len(evidence)} chunks")
                    
                    # ANTI-SILENT-FAILURE: No evidence → fallback message
                    if not evidence:
                        no_evidence_msg = (
                            "I couldn't find relevant MedlinePlus evidence for that question. "
                            "Try rephrasing or consult a healthcare professional."
                        )
                        st.markdown(no_evidence_msg)
                        assistant_response = {
                            "role": "assistant",
                            "content": no_evidence_msg,
                            "citations": []
                        }
                    
                    else:
                        # ====================================================
                        # STEP 3: GENERATION
                        # ====================================================
                        step_name = "generation"
                        step_start = time.time()
                        
                        with st.spinner("🤖 Generating answer from evidence..."):
                            response = generate_answer(prompt, evidence)
                        
                        step_duration_ms = int((time.time() - step_start) * 1000)
                        debug_log["steps"].append({
                            "step": step_name,
                            "duration_ms": step_duration_ms,
                            "success": response.get("success", False)
                        })
                        
                        # ANTI-SILENT-FAILURE: If generation failed, fallback to extractive
                        if not response.get("success", False):
                            logger.warning("LLM generation failed or timed out; trying extractive fallback...")
                            response = generate_answer_extractive(prompt, evidence)
                            debug_log["steps"].append({
                                "step": "generation_fallback_extractive",
                                "duration_ms": 0,
                                "used": True
                            })
                        
                        # ====================================================
                        # STEP 4: VERIFICATION
                        # ====================================================
                        step_name = "verification"
                        step_start = time.time()
                        
                        passed, issues = verify_answer(response, evidence)
                        
                        step_duration_ms = int((time.time() - step_start) * 1000)
                        debug_log["steps"].append({
                            "step": step_name,
                            "duration_ms": step_duration_ms,
                            "passed": passed,
                            "issues": issues if not passed else []
                        })
                        
                        if not passed and st.session_state.debug_mode:
                            st.info(f"⚠️ Verification issues: {issues}")
                        
                        answer_text = response.get("answer", "")
                        citations = response.get("citations", [])
                        disclaimer = response.get("disclaimer", "")
                        
                        # Render the answer
                        st.markdown(answer_text)
                        
                        # Render citations
                        if citations:
                            st.markdown("**📚 Citations**")
                            for idx, citation in enumerate(citations, 1):
                                title = citation.get("title", "Unknown")
                                url = citation.get("url", "#")
                                source = citation.get("source", "MedlinePlus")
                                st.markdown(f"{idx}. [{title}]({url}) - {source}")
                        
                        # Render disclaimer
                        if disclaimer:
                            st.warning(f"⚠️ {disclaimer}")
                        
                        assistant_response = {
                            "role": "assistant",
                            "content": answer_text,
                            "citations": citations
                        }
            
            except Exception as e:
                # ============================================================
                # CATCH-ALL: Any exception → graceful error + fallback message
                # ============================================================
                error_str = str(e)
                logger.exception(f"Pipeline error: {error_str}")
                
                error_message = (
                    "❌ Something went wrong while generating an answer. "
                    "Please try again or rebuild the index."
                )
                st.error(error_message)
                
                if st.session_state.debug_mode:
                    st.error(f"**Technical Error:** {error_str}")
                
                debug_log["error"] = error_str
                
                assistant_response = {
                    "role": "assistant",
                    "content": error_message,
                    "citations": []
                }
            
            # ================================================================
            # FINALIZE: Record debug, append message, force rerun
            # ================================================================
            
            debug_log["total_duration_ms"] = int((time.time() - pipeline_start_time) * 1000)
            st.session_state.last_debug = debug_log
            
            # ANTI-SILENT-FAILURE: ALWAYS append assistant response
            if assistant_response:
                st.session_state.messages.append(assistant_response)

# ============================================================================
# FOOTER
# ============================================================================

st.markdown("---")
st.info(
    "⚠️ **DISCLAIMER:** SmartHealth provides evidence-based information from MedlinePlus. "
    "It is **NOT** a diagnostic tool and **NOT a substitute** for professional medical advice. "
    "For emergencies, call **911** immediately. Always consult with a qualified healthcare provider."
)
st.markdown(
    "<div style='text-align: center; color: #999; font-size: 0.9em; margin-top: 20px;'>"
    "Built with Streamlit, FAISS vector search, and MedlinePlus health data"
    "</div>",
    unsafe_allow_html=True
)
