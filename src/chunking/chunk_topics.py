"""
Chunk parsed topics into overlapping segments.

Segments health topics into chunks of ~chunk_size_words with overlap,
preserving metadata for retrieval.
"""

import logging
import json
from pathlib import Path
from typing import List, Dict, Any
import hashlib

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


def chunk_text(
    text: str,
    chunk_size_words: int = 500,
    overlap_words: int = 80
) -> List[str]:
    """
    Split text into overlapping chunks.
    
    Args:
        text: Text to chunk
        chunk_size_words: Target chunk size in words
        overlap_words: Overlap between chunks in words
        
    Returns:
        List of text chunks
    """
    words = text.split()
    
    if len(words) <= chunk_size_words:
        return [text]
    
    chunks = []
    step = chunk_size_words - overlap_words
    
    for i in range(0, len(words), step):
        chunk_words = words[i:i + chunk_size_words]
        chunk_text = ' '.join(chunk_words)
        chunks.append(chunk_text)
        
        # Stop if we've reached the end
        if i + chunk_size_words >= len(words):
            break
    
    return chunks


def load_topics_jsonl(input_path: str | Path) -> List[Dict[str, Any]]:
    """
    Load topics from JSONL file.
    
    Args:
        input_path: Path to topics.jsonl
        
    Returns:
        List of topic dictionaries
    """
    input_path = Path(input_path)
    topics = []
    
    with open(input_path, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                topic = json.loads(line)
                topics.append(topic)
            except json.JSONDecodeError as e:
                logger.error(f"Error parsing JSON at line {line_num}: {e}")
                continue
    
    logger.info(f"Loaded {len(topics)} topics")
    return topics


def chunk_topics(
    topics: List[Dict[str, Any]],
    chunk_size_words: int = 500,
    overlap_words: int = 80
) -> List[Dict[str, Any]]:
    """
    Chunk all topics into segments.
    
    Args:
        topics: List of topic dictionaries
        chunk_size_words: Target chunk size in words
        overlap_words: Overlap between chunks in words
        
    Returns:
        List of chunk dictionaries
    """
    chunks = []
    chunk_id_counter = 0
    
    for topic_idx, topic in enumerate(topics):
        topic_id = topic['topic_id']
        title = topic['title']
        url = topic['url']
        text = topic['text']
        source = topic.get('source', 'MedlinePlus')
        
        # Split topic text into chunks
        topic_chunks = chunk_text(text, chunk_size_words, overlap_words)
        
        for chunk_idx, chunk_text_content in enumerate(topic_chunks):
            # Generate chunk ID
            chunk_id = hashlib.md5(
                f"{topic_id}_{chunk_idx}".encode('utf-8')
            ).hexdigest()[:16]
            
            chunk_dict = {
                "chunk_id": chunk_id,
                "topic_id": topic_id,
                "title": title,
                "url": url,
                "source": source,
                "text": chunk_text_content,
                "chunk_index": chunk_idx
            }
            
            chunks.append(chunk_dict)
            chunk_id_counter += 1
        
        if (topic_idx + 1) % 500 == 0:
            logger.info(f"Chunked {topic_idx + 1} topics, total chunks: {chunk_id_counter}")
    
    logger.info(f"Created {len(chunks)} chunks from {len(topics)} topics")
    return chunks


def save_chunks_jsonl(chunks: List[Dict[str, Any]], output_path: str | Path) -> None:
    """
    Save chunks to JSONL format.
    
    Args:
        chunks: List of chunk dictionaries
        output_path: Output file path
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    logger.info(f"Saving {len(chunks)} chunks to {output_path}")
    
    with open(output_path, 'w', encoding='utf-8') as f:
        for chunk in chunks:
            f.write(json.dumps(chunk, ensure_ascii=False) + '\n')
    
    logger.info(f"Saved to {output_path}")


def main() -> None:
    """Main execution function."""
    # Load config
    config = load_config()
    chunk_size = config['chunk_size_words']
    overlap = config['chunk_overlap_words']
    
    # Paths
    base_path = Path(__file__).parent.parent.parent
    input_path = base_path / "data" / "processed" / "topics.jsonl"
    output_path = base_path / "data" / "processed" / "chunks.jsonl"
    
    # Load topics
    topics = load_topics_jsonl(input_path)
    
    # Chunk topics
    chunks = chunk_topics(topics, chunk_size, overlap)
    
    # Save chunks
    save_chunks_jsonl(chunks, output_path)
    
    logger.info("✓ Chunking complete")


if __name__ == "__main__":
    main()
