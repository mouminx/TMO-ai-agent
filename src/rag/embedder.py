"""
Embedder Module
Generates vector embeddings for text using Ollama's nomic-embed-text model.
These embeddings are what allow us to do semantic similarity search in the vector store.

Why embeddings?
    - "How do I upgrade my plan?" and "I want a better data plan" are semantically similar
      but share few keywords. Embeddings capture meaning, not just words.
"""

import requests
from typing import List


class Embedder:
    """Generates text embeddings via Ollama"""

    def __init__(self, base_url: str = "http://localhost:11434", model: str = "nomic-embed-text"):
        self.base_url = base_url
        self.model = model
        self.api_endpoint = f"{base_url}/api/embeddings"

    def embed(self, text: str) -> List[float]:
        """
        Convert a string into a vector embedding.

        Args:
            text: The text to embed

        Returns:
            A list of floats representing the embedding vector
        """
        response = requests.post(
            self.api_endpoint,
            json={"model": self.model, "prompt": text},
            timeout=30
        )
        response.raise_for_status()
        return response.json()["embedding"]

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """Embed a list of texts"""
        return [self.embed(t) for t in texts]

    def check_connection(self) -> bool:
        """Verify the embedding model is available"""
        try:
            self.embed("test")
            return True
        except Exception:
            return False
