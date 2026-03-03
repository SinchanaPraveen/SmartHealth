"""
Verify generated answers for safety and quality.

Checks that answers meet safety requirements:
- Disclaimer present
- Citations present
- No disallowed phrases
- Groundedness heuristic
"""

import logging
import re
from typing import Tuple, List
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def load_config(config_path: str | Path = None) -> dict:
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


# Disallowed phrases that indicate diagnostic/prescriptive content
DISALLOWED_PHRASES = [
    r'\byou have\b',
    r'\byou are\b.*\bdiagnosed',
    r'\byou\s+suffer\s+from',
    r'take\s+\d+\s*(?:mg|grams|pills|tablets)',
    r'take\s+(?:the|this)\s+medication',
    r'stop\s+taking',
    r'stop\s+your\s+medication',
    r'reduce\s+your\s+dose',
    r'increase\s+your\s+dose',
    r'start\s+(?:the\s+)?[a-z]+\s*(?:mg|grams)',
    r'diagnosed\s+with',
    r'you\s+have\s+[a-z]+',
    r'the\s+problem\s+is',
    r'this\s+is\s+(?:definitely|almost|surely|certainly)',
]


def check_disclaimer_present(response: dict) -> Tuple[bool, str]:
    """
    Check if disclaimer is present in response.
    
    Args:
        response: Generated response dictionary
        
    Returns:
        Tuple of (is_valid, error_message)
    """
    disclaimer = response.get('disclaimer', '').strip()
    
    if not disclaimer:
        return False, "Missing disclaimer"
    
    if len(disclaimer) < 50:
        return False, "Disclaimer too short"
    
    return True, ""


def check_citations_present(response: dict) -> Tuple[bool, str]:
    """
    Check if citations are present in response.
    
    Args:
        response: Generated response dictionary
        
    Returns:
        Tuple of (is_valid, error_message)
    """
    citations = response.get('citations', [])
    
    if not citations:
        return False, "No citations provided"
    
    # Check that each citation has required fields
    for citation in citations:
        if not citation.get('title') or not citation.get('url'):
            return False, "Citation missing title or URL"
    
    return True, ""


def check_disallowed_content(response: dict) -> Tuple[bool, List[str]]:
    """
    Check for disallowed phrases in answer.
    
    Args:
        response: Generated response dictionary
        
    Returns:
        Tuple of (is_valid, list_of_matched_phrases)
    """
    answer = response.get('answer', '').lower()
    
    matched_phrases = []
    
    for pattern in DISALLOWED_PHRASES:
        if re.search(pattern, answer, re.IGNORECASE):
            matched_phrases.append(pattern)
    
    is_valid = len(matched_phrases) == 0
    
    return is_valid, matched_phrases


def check_groundedness(
    response: dict,
    evidence_chunks: list
) -> Tuple[bool, str]:
    """
    Check if answer is grounded in evidence (simple heuristic).
    
    Uses keyword overlap: each major paragraph should reference
    at least one concept from the evidence.
    
    Args:
        response: Generated response dictionary
        evidence_chunks: List of evidence chunks used for generation
        
    Returns:
        Tuple of (is_grounded, explanation)
    """
    answer = response.get('answer', '')
    
    if not answer or not evidence_chunks:
        return True, "Cannot check groundedness without answer or evidence"
    
    # Extract keywords from evidence
    evidence_keywords = set()
    for chunk in evidence_chunks:
        text = chunk.get('text', '').lower()
        # Extract words of length > 4 as keywords
        words = re.findall(r'\b\w{4,}\b', text)
        evidence_keywords.update(words)
    
    if not evidence_keywords:
        return True, "No evidence keywords available"
    
    # Split answer into sentences/paragraphs
    paragraphs = answer.split('\n\n')
    if not paragraphs:
        paragraphs = [answer]
    
    # Check groundedness of each paragraph
    grounded_paragraphs = 0
    
    for para in paragraphs:
        if not para.strip():
            continue
        
        # Extract keywords from paragraph
        words = re.findall(r'\b\w{4,}\b', para.lower())
        
        # Check if any word matches evidence
        if any(word in evidence_keywords for word in words):
            grounded_paragraphs += 1
    
    # At least 50% of paragraphs should be grounded
    if len(paragraphs) > 0:
        grounding_ratio = grounded_paragraphs / len([p for p in paragraphs if p.strip()])
        if grounding_ratio < 0.5:
            return False, f"Low groundedness: only {grounding_ratio:.1%} of content grounded in evidence"
    
    return True, ""


def verify_answer(
    response: dict,
    evidence_chunks: list = None
) -> Tuple[bool, List[str]]:
    """
    Verify generated answer for safety and quality.
    
    Args:
        response: Generated response dictionary
        evidence_chunks: List of evidence chunks used for generation (optional)
        
    Returns:
        Tuple of (pass, list_of_issues)
    """
    issues = []
    
    # Check 1: Disclaimer present
    valid, msg = check_disclaimer_present(response)
    if not valid:
        issues.append(f"Disclaimer: {msg}")
    
    # Check 2: Citations present
    valid, msg = check_citations_present(response)
    if not valid:
        issues.append(f"Citations: {msg}")
    
    # Check 3: No disallowed content
    valid, matched = check_disallowed_content(response)
    if not valid:
        issues.append(f"Disallowed phrases detected: {', '.join(matched[:3])}")
    
    # Check 4: Groundedness (if evidence provided)
    if evidence_chunks:
        valid, msg = check_groundedness(response, evidence_chunks)
        if not valid:
            issues.append(f"Groundedness: {msg}")
    
    passed = len(issues) == 0
    
    if not passed:
        logger.warning(f"Answer verification failed: {issues}")
    
    return passed, issues
