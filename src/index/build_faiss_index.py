"""
Build FAISS index from chunks.

Embeds chunks using sentence-transformers and builds a FAISS index
for efficient vector search.
"""

import logging
import json
from pathlib import Path
from typing import List, Dict, Any
import numpy as np
from sentence_transformers import SentenceTransformer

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


def load_chunks_jsonl(input_path: str | Path) -> List[Dict[str, Any]]:
    """
    Load chunks from JSONL file.
    
    Args:
        input_path: Path to chunks.jsonl
        
    Returns:
        List of chunk dictionaries
    """
    input_path = Path(input_path)
    chunks = []
    
    with open(input_path, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                chunk = json.loads(line)
                chunks.append(chunk)
            except json.JSONDecodeError as e:
                logger.error(f"Error parsing JSON at line {line_num}: {e}")
                continue
    
    logger.info(f"Loaded {len(chunks)} chunks")
    return chunks


def build_faiss_index(
    chunks: List[Dict[str, Any]],
    model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
    batch_size: int = 128
) -> tuple[Any, List[Dict[str, Any]]]:
    """
    Build FAISS index from chunks.
    
    Args:
        chunks: List of chunk dictionaries
        model_name: Name of sentence-transformers model
        batch_size: Batch size for embedding inference
        
    Returns:
        Tuple of (FAISS index, aligned metadata list)
    """
    import faiss
    
    logger.info(f"Loading embedding model: {model_name}")
    model = SentenceTransformer(model_name)
    
    # Extract texts to embed
    texts = [chunk['text'] for chunk in chunks]
    
    # Embed in batches
    logger.info(f"Embedding {len(texts)} chunks...")
    embeddings = model.encode(texts, batch_size=batch_size, show_progress_bar=True)
    
    # Convert to float32 and normalize for cosine similarity
    embeddings = embeddings.astype(np.float32)
    faiss.normalize_L2(embeddings)
    
    # Build FAISS index
    logger.info("Building FAISS index with cosine similarity (normalized L2)...")
    d = embeddings.shape[1]  # Dimension
    index = faiss.IndexFlatIP(d)  # Inner product on normalized vectors = cosine similarity
    index.add(embeddings)
    
    logger.info(f"Index built with {index.ntotal} vectors")
    
    return index, chunks


def save_index(
    index: Any,
    metadata: List[Dict[str, Any]],
    index_path: str | Path,
    metadata_path: str | Path
) -> None:
    """
    Save FAISS index and metadata to disk.
    
    Args:
        index: FAISS index
        metadata: List of metadata dictionaries
        index_path: Path to save index
        metadata_path: Path to save metadata
    """
    import faiss
    
    index_path = Path(index_path)
    metadata_path = Path(metadata_path)
    
    # Create directories
    index_path.parent.mkdir(parents=True, exist_ok=True)
    metadata_path.parent.mkdir(parents=True, exist_ok=True)
    
    # Save index
    logger.info(f"Saving FAISS index to {index_path}")
    faiss.write_index(index, str(index_path))
    
    # Save metadata as JSON
    logger.info(f"Saving metadata to {metadata_path}")
    with open(metadata_path, 'w', encoding='utf-8') as f:
        json.dump(metadata, f, ensure_ascii=False, indent=2)
    
    logger.info("✓ Index and metadata saved")


def main() -> None:
    """Main execution function."""
    # Load config
    config = load_config()
    embedding_model = config.get('embedding_model', 'sentence-transformers/all-MiniLM-L6-v2')
    
    # Paths
    base_path = Path(__file__).parent.parent.parent
    chunks_path = base_path / "data" / "processed" / "chunks.jsonl"
    index_path = base_path / "data" / "index" / "faiss.index"
    metadata_path = base_path / "data" / "index" / "chunk_metadata.json"
    
    # Load chunks
    chunks = load_chunks_jsonl(chunks_path)
    
    # Build index
    index, chunks_aligned = build_faiss_index(chunks, embedding_model)
    
    # Save index and metadata
    save_index(index, chunks_aligned, index_path, metadata_path)
    
    logger.info("✓ FAISS indexing complete")


if __name__ == "__main__":
    main()
