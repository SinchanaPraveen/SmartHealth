"""
Parse MedlinePlus XML and extract health topics.

Extracts structured health topic data from the MedlinePlus XML file
and outputs JSONL format for downstream processing.
"""

import logging
import json
import html
import re
import warnings
from pathlib import Path
from datetime import datetime
from lxml import etree
from typing import List, Dict, Any
import hashlib
from bs4 import BeautifulSoup, MarkupResemblesLocatorWarning

warnings.filterwarnings("ignore", category=MarkupResemblesLocatorWarning)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def html_to_text(raw: str) -> str:
    """
    Convert HTML content to plain text.

    - Strips all HTML tags.
    - Converts anchors into "anchor text (url)" when href exists.
    - Collapses whitespace to single spaces.
    
    Args:
        raw: Raw text that may contain HTML / entities
        
    Returns:
        Cleaned plain text
    """
    if not raw:
        return ""

    try:
        decoded = html.unescape(raw)
        soup = BeautifulSoup(decoded, "html.parser")

        # Convert anchor tags to: anchor text (url)
        for anchor in soup.find_all("a"):
            href = (anchor.get("href") or "").strip()
            anchor_text = anchor.get_text(" ", strip=True)
            if href:
                replacement = f"{anchor_text} ({href})" if anchor_text else href
            else:
                replacement = anchor_text
            anchor.replace_with(replacement)

        text = soup.get_text(" ", strip=True)
        text = re.sub(r"\s+", " ", text).strip()
        return text
    except Exception as e:
        logger.warning(f"Failed to clean HTML text; returning whitespace-collapsed raw: {e}")
        return re.sub(r"\s+", " ", raw).strip()


def extract_text_from_element(element: etree._Element) -> str:
    """
    Extract all text content from an XML element recursively.
    
    Args:
        element: XML element
        
    Returns:
        Combined text content
    """
    if element is None:
        return ""
    
    text_parts = []
    
    # Get direct text
    if element.text:
        text_parts.append(element.text)
    
    # Get text from child elements
    for child in element:
        text_parts.append(extract_text_from_element(child))
        if child.tail:
            text_parts.append(child.tail)
    
    return ' '.join(text_parts).strip()


def parse_health_topics(xml_path: str | Path) -> List[Dict[str, Any]]:
    """
    Parse MedlinePlus XML file and extract health topics.
    
    Args:
        xml_path: Path to mplus_dataset.xml
        
    Returns:
        List of topic dictionaries with extracted data
    """
    xml_path = Path(xml_path)
    if not xml_path.exists():
        raise FileNotFoundError(f"XML file not found: {xml_path}")
    
    logger.info(f"Parsing XML from {xml_path}")
    
    topics = []
    
    try:
        tree = etree.parse(str(xml_path))
        root = tree.getroot()
        
        # Find all health-topic elements
        health_topics = root.findall('.//health-topic')
        logger.info(f"Found {len(health_topics)} health topics")
        
        for idx, topic_elem in enumerate(health_topics):
            try:
                # Extract basic attributes
                topic_id = topic_elem.get('id', '')
                title = html_to_text(topic_elem.get('title', ''))
                url = topic_elem.get('url', '')
                
                # Generate stable hash if no ID
                if not topic_id:
                    hash_input = f"{title}_{url}".encode('utf-8')
                    topic_id = hashlib.md5(hash_input).hexdigest()[:16]
                
                # Extract synonyms (also-called elements)
                synonyms = []
                for also_called in topic_elem.findall('.//also-called'):
                    synonym = html_to_text(extract_text_from_element(also_called))
                    if synonym:
                        synonyms.append(synonym)
                
                # Extract full summary (main content)
                summary_elem = topic_elem.find('.//full-summary')
                summary_text = ""
                if summary_elem is not None:
                    summary_html = etree.tostring(summary_elem, encoding='unicode')
                    summary_text = html_to_text(summary_html)
                
                # Extract meta description
                meta_desc = html_to_text(topic_elem.get('meta-desc', ''))
                
                # Combine text: meta_desc + summary
                combined_text = html_to_text(" ".join([meta_desc, summary_text]).strip())

                # Unit-style sanity check for residual tags
                if "<" in combined_text and ">" in combined_text:
                    logger.warning(
                        "Potential residual HTML tags after cleaning for topic '%s'",
                        title
                    )
                
                if not combined_text:
                    logger.warning(f"Topic {topic_id} has no text content, skipping")
                    continue
                
                topic_dict = {
                    "topic_id": topic_id,
                    "title": title,
                    "url": url,
                    "text": combined_text,
                    "synonyms": synonyms,
                    "source": "MedlinePlus",
                    "date_accessed": datetime.now().strftime("%Y-%m-%d")
                }
                
                topics.append(topic_dict)
                
                if (idx + 1) % 500 == 0:
                    logger.info(f"Processed {idx + 1} topics...")
                    
            except Exception as e:
                logger.error(f"Error processing topic at index {idx}: {e}")
                continue
        
        logger.info(f"Successfully extracted {len(topics)} topics")
        return topics
        
    except etree.XMLSyntaxError as e:
        logger.error(f"XML parsing error: {e}")
        raise
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        raise


def save_topics_jsonl(topics: List[Dict[str, Any]], output_path: str | Path) -> None:
    """
    Save topics to JSONL format.
    
    Args:
        topics: List of topic dictionaries
        output_path: Output file path
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    logger.info(f"Saving {len(topics)} topics to {output_path}")
    
    with open(output_path, 'w', encoding='utf-8') as f:
        for topic in topics:
            f.write(json.dumps(topic, ensure_ascii=False) + '\n')
    
    logger.info(f"Saved to {output_path}")


def main() -> None:
    """Main execution function."""
    # Get paths from config or use defaults
    base_path = Path(__file__).parent.parent.parent
    xml_path = base_path / "data" / "mplus_dataset.xml"
    if not xml_path.exists():
        xml_path = base_path / "mplus_dataset.xml"
    output_path = base_path / "data" / "processed" / "topics.jsonl"
    
    # Parse XML
    topics = parse_health_topics(xml_path)
    
    # Save to JSONL
    save_topics_jsonl(topics, output_path)
    
    logger.info("✓ XML parsing complete")


if __name__ == "__main__":
    main()
