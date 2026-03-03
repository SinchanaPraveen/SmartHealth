"""
Generate answers using LLM or extractive summarization.

Generates evidence-grounded answers with proper disclaimers and citations.
Supports both OpenAI API (if available) and fallback extractive mode.
"""

import logging
import os
from typing import Dict, Any, List, Optional
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def load_config(config_path: str | Path = None) -> Dict[str, Any]:
    """
    Load configuration from YAML file.
    
    Args:
        config_path: Path to config.yaml
        
    Returns:
        Configuration dictionary
    """
    import yaml
    
    if config_path is None:
        config_path = Path(__file__).parent.parent.parent / "config.yaml"
    
    with open(config_path, 'r') as f:
        config = yaml.safe_load(f)
    
    return config


def get_disclaimer() -> str:
    """Get the standard disclaimer text."""
    config = load_config()
    return config.get('disclaimer', '')


def deduplicate_citations(citations: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """
    Remove duplicate citations by URL.
    
    Args:
        citations: List of citation dictionaries
        
    Returns:
        List of deduplicated citations
    """
    seen_urls = set()
    unique_citations = []
    
    for citation in citations:
        url = citation.get('url', '')
        if url and url not in seen_urls:
            seen_urls.add(url)
            unique_citations.append(citation)
        elif not url:
            unique_citations.append(citation)
    
    return unique_citations


def extract_key_points(text: str, max_sentences: int = 3) -> str:
    """
    Extract key points from text.
    
    Args:
        text: Input text
        max_sentences: Maximum sentences to extract
        
    Returns:
        Extracted key points
    """
    # Simple sentence splitting
    sentences = [s.strip() for s in text.split('.') if s.strip()]
    
    # Take first max_sentences
    selected = sentences[:max_sentences]
    
    return '. '.join(selected) + ('.' if selected else '')


def generate_answer_with_openai(
    query: str,
    evidence_chunks: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Generate answer using OpenAI API.
    
    Args:
        query: User query
        evidence_chunks: Retrieved evidence chunks with citations
        
    Returns:
        Generation result dictionary
    """
    try:
        from openai import OpenAI
    except ImportError:
        logger.warning("OpenAI library not installed, falling back to extractive mode")
        return generate_answer_extractive(query, evidence_chunks)
    
    api_key = os.getenv('OPENAI_API_KEY')
    if not api_key:
        logger.info("OPENAI_API_KEY not set, using extractive mode")
        return generate_answer_extractive(query, evidence_chunks)
    
    # Build evidence context
    evidence_text = "\n\n".join([
        f"[Source: {chunk['title']} ({chunk['url']})]\n{chunk['text']}"
        for chunk in evidence_chunks
    ])
    
    config = load_config()
    model = config.get('model', 'gpt-3.5-turbo')
    temperature = config.get('temperature', 0.7)
    max_tokens = config.get('max_completion_tokens', 1000)
    
    system_prompt = """You are a patient-friendly health information assistant based on MedlinePlus.
Your role is to:
1. Answer health questions using ONLY the provided evidence
2. NEVER diagnose conditions or prescribe medications
3. NEVER recommend dosage changes or drug interactions
4. Use plain, non-technical language
5. Always include "when to seek care" guidance
6. Never claim personal medical certainty
7. Emphasize consulting healthcare providers

Critical prohibitions:
- DO NOT say "you have" or "you are diagnosed with"
- DO NOT recommend "take X mg" or "stop taking"
- DO NOT act as a diagnostic tool
- DO NOT provide specific treatment plans

If information is not in the evidence, say "I don't have that information" and suggest seeing a clinician."""
    
    user_message = f"""Based on the following evidence from MedlinePlus, answer this patient question:

Question: {query}

Evidence:
{evidence_text}

Guidelines:
- Use only the evidence provided
- Use clear, patient-friendly language
- Include information about when to seek professional care
- Do not diagnose or prescribe
- Cite the sources"""
    
    try:
        client = OpenAI(api_key=api_key)
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message}
            ],
            temperature=temperature,
            max_tokens=max_tokens
        )
        
        answer_text = response.choices[0].message.content.strip()
        
        # Extract citations
        citations = deduplicate_citations([
            {
                "title": chunk['title'],
                "url": chunk['url'],
                "source": chunk.get('source', 'MedlinePlus')
            }
            for chunk in evidence_chunks
        ])
        
        return {
            "answer": answer_text,
            "citations": citations,
            "disclaimer": get_disclaimer(),
            "success": True
        }
        
    except Exception as e:
        logger.error(f"OpenAI API error: {e}")
        # Fallback to extractive
        return generate_answer_extractive(query, evidence_chunks)


def generate_answer_extractive(
    query: str,
    evidence_chunks: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Generate answer using extractive summarization (fallback).
    
    Args:
        query: User query
        evidence_chunks: Retrieved evidence chunks with citations
        
    Returns:
        Generation result dictionary
    """
    if not evidence_chunks:
        return {
            "answer": "I don't have information relevant to your question. Please consult a healthcare provider.",
            "citations": [],
            "disclaimer": get_disclaimer(),
            "success": True
        }
    
    # Build answer from evidence
    answer_parts = []
    
    for i, chunk in enumerate(evidence_chunks):
        key_points = extract_key_points(chunk['text'], max_sentences=2)
        if key_points:
            answer_parts.append(key_points)
    
    answer_text = " ".join(answer_parts)
    
    if not answer_text:
        answer_text = "I don't have specific information available. Please consult a healthcare provider."
    else:
        answer_text += (
            "\n\n**When to seek care:** If you have concerns or symptoms worsen, "
            "please see a healthcare provider for professional evaluation."
        )
    
    # Extract citations
    citations = deduplicate_citations([
        {
            "title": chunk['title'],
            "url": chunk['url'],
            "source": chunk.get('source', 'MedlinePlus')
        }
        for chunk in evidence_chunks
    ])
    
    return {
        "answer": answer_text,
        "citations": citations,
        "disclaimer": get_disclaimer(),
        "success": True
    }


def generate_answer(
    query: str,
    evidence_chunks: List[Dict[str, Any]],
    use_openai: bool = True
) -> Dict[str, Any]:
    """
    Generate answer from evidence chunks.
    
    Args:
        query: User query
        evidence_chunks: Retrieved evidence chunks with citations
        use_openai: Whether to attempt OpenAI generation
        
    Returns:
        Generation result dictionary with answer, citations, and disclaimer
    """
    if not evidence_chunks:
        logger.warning("No evidence chunks provided for answer generation")
    
    if use_openai and os.getenv('OPENAI_API_KEY'):
        return generate_answer_with_openai(query, evidence_chunks)
    else:
        logger.info("Using extractive mode for answer generation")
        return generate_answer_extractive(query, evidence_chunks)
