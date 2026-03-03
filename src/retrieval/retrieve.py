"""
Retrieve evidence chunks using FAISS.

Loads FAISS index and retrieves top-k most relevant chunks for a query.
"""

import logging
import json
from pathlib import Path
from typing import List, Dict, Any, Optional
from sentence_transformers import SentenceTransformer
import numpy as np

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class RetrieverConfig:
    """Configuration for retriever."""
    
    def __init__(
        self,
        index_path: str | Path,
        metadata_path: str | Path,
        embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2",
        top_k: int = 5
    ):
        """
        Initialize retriever configuration.
        
        Args:
            index_path: Path to FAISS index
            metadata_path: Path to chunk metadata JSON
            embedding_model: Sentence-transformers model name
            top_k: Number of top results to retrieve
        """
        self.index_path = Path(index_path)
        self.metadata_path = Path(metadata_path)
        self.embedding_model = embedding_model
        self.top_k = top_k


class Retriever:
    """FAISS-based retriever for evidence chunks."""
    
    def __init__(self, config: RetrieverConfig):
        """
        Initialize retriever with FAISS index.
        
        Args:
            config: RetrieverConfig instance
        """
        import faiss
        
        self.config = config
        self.embedding_model = SentenceTransformer(config.embedding_model)
        
        # Load FAISS index
        logger.info(f"Loading FAISS index from {config.index_path}")
        self.index = faiss.read_index(str(config.index_path))
        
        # Load metadata
        logger.info(f"Loading metadata from {config.metadata_path}")
        with open(config.metadata_path, 'r', encoding='utf-8') as f:
            self.metadata = json.load(f)
        
        logger.info(f"Index loaded with {self.index.ntotal} vectors, {len(self.metadata)} metadata entries")
    
    def retrieve(self, query: str, top_k: Optional[int] = None) -> List[Dict[str, Any]]:
        """
        Retrieve top-k evidence chunks for a query.
        
        Args:
            query: Search query
            top_k: Override config top_k value
            
        Returns:
            List of evidence objects with scores
        """
        if top_k is None:
            top_k = self.config.top_k
        
        # Embed query
        query_embedding = self.embedding_model.encode(query)
        query_embedding = np.array([query_embedding]).astype(np.float32)
        
        # Normalize for cosine similarity
        import faiss
        faiss.normalize_L2(query_embedding)
        
        # Search
        distances, indices = self.index.search(query_embedding, min(top_k, self.index.ntotal))
        
        # Format results
        results = []
        for score, idx in zip(distances[0], indices[0]):
            if idx >= 0 and idx < len(self.metadata):  # Valid index
                metadata_entry = self.metadata[int(idx)]
                result = {
                    "score": float(score),
                    "chunk_id": metadata_entry.get("chunk_id", ""),
                    "topic_id": metadata_entry.get("topic_id", ""),
                    "title": metadata_entry.get("title", ""),
                    "url": metadata_entry.get("url", ""),
                    "source": metadata_entry.get("source", "MedlinePlus"),
                    "text": metadata_entry.get("text", ""),
                    "chunk_index": metadata_entry.get("chunk_index", 0)
                }
                results.append(result)
        
        logger.debug(f"Retrieved {len(results)} chunks for query: {query[:50]}...")
        return results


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


def create_retriever(config_path: str | Path = None) -> Retriever:
    """
    Create and initialize a Retriever instance.
    
    Args:
        config_path: Path to config.yaml
        
    Returns:
        Initialized Retriever instance
    """
    config_dict = load_config(config_path)
    
    base_path = Path(__file__).parent.parent.parent
    index_path = base_path / config_dict['data']['index']['faiss']
    metadata_path = base_path / config_dict['data']['index']['metadata']
    
    retriever_config = RetrieverConfig(
        index_path=index_path,
        metadata_path=metadata_path,
        embedding_model=config_dict.get('embedding_model', 'sentence-transformers/all-MiniLM-L6-v2'),
        top_k=config_dict.get('top_k', 5)
    )
    
    return Retriever(retriever_config)
