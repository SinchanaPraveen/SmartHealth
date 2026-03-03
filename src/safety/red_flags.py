"""
Red flag detection for safety escalation.

Detects urgent medical symptoms and self-harm language that requires
immediate escalation to professional medical services.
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


def normalize_text(text: str) -> str:
    """
    Normalize text for matching.
    
    Args:
        text: Input text
        
    Returns:
        Normalized text
    """
    # Convert to lowercase and remove extra whitespace
    text = text.lower().strip()
    # Remove punctuation for better matching
    text = re.sub(r'[^\w\s]', ' ', text)
    text = ' '.join(text.split())
    return text


def detect_red_flags(
    user_text: str,
    config_path: str | Path = None
) -> Tuple[bool, str, List[str]]:
    """
    Detect red flag medical symptoms or concerning language.
    
    This function scans for urgent symptoms, self-harm language, and other
    conditions that require immediate escalation to professional medical help.
    
    Args:
        user_text: User's input text
        config_path: Path to config.yaml
        
    Returns:
        Tuple of:
            - is_red_flag: Boolean indicating if red flag detected
            - reason: Human-readable reason if red flag detected
            - matched_terms: List of matched red flag terms
    """
    if not user_text or not user_text.strip():
        return False, "", []
    
    # Load configuration
    config = load_config(config_path)
    red_flag_terms = config.get('red_flag_terms', [])
    
    if not red_flag_terms:
        logger.warning("No red flag terms configured")
        return False, "", []
    
    # Normalize user text
    normalized_text = normalize_text(user_text)
    
    # Check each red flag term
    matched_terms = []
    
    for term in red_flag_terms:
        # Create a regex pattern that matches the term as whole words
        # This prevents false positives like matching "stoke" in "revoked"
        pattern = r'\b' + re.escape(term.lower()) + r'\b'
        
        if re.search(pattern, normalized_text):
            matched_terms.append(term)
    
    # Determine if any red flags were matched
    is_red_flag = len(matched_terms) > 0
    reason = ""
    
    if is_red_flag:
        reason = (
            "🚨 **URGENT - MEDICAL EMERGENCY DETECTED**\n\n"
            "Your message indicates a potential medical emergency. "
            "**Stop using this app immediately and:**\n\n"
            "📞 **CALL 911** (or your local emergency number)\n"
            "or\n"
            "🏥 **Go to the nearest emergency room**\n\n"
            "This chatbot is NOT a substitute for emergency medical care. "
            "Only qualified medical professionals can assess emergencies."
        )
        logger.warning(f"Red flags detected: {matched_terms}")
    
    return is_red_flag, reason, matched_terms


def get_red_flag_terms(config_path: str | Path = None) -> List[str]:
    """
    Get list of configured red flag terms.
    
    Args:
        config_path: Path to config.yaml
        
    Returns:
        List of red flag terms
    """
    config = load_config(config_path)
    return config.get('red_flag_terms', [])
