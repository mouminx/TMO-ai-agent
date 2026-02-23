"""
Vector Store Module
Uses ChromaDB as a local, persistent vector database to store and query
knowledge base documents by semantic similarity.

Why ChromaDB?
    - Runs fully locally (no server, no API keys)
    - Persists to disk between runs
    - Simple Python API
    - Supports custom embedding functions
    - Free and open source
"""

import chromadb
from chromadb import Settings
from typing import List, Dict, Any, Optional
import os


class VectorStore:
    """
    Local vector store backed by ChromaDB.
    Stores document chunks with their embeddings for semantic retrieval.
    """

    def __init__(self, persist_dir: str = "src/rag/chroma_store", collection_name: str = "tmobile_knowledge"):
        """
        Initialize the ChromaDB vector store.

        Args:
            persist_dir: Directory to persist the database
            collection_name: Name of the ChromaDB collection
        """
        os.makedirs(persist_dir, exist_ok=True)

        # Use the new ChromaDB client API (v0.4+)
        self.client = chromadb.PersistentClient(
            path=persist_dir,
            settings=Settings(anonymized_telemetry=False)
        )

        self.collection = self.client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"}  # Use cosine similarity
        )

    def add_documents(
        self,
        documents: List[str],
        embeddings: List[List[float]],
        metadatas: List[Dict[str, Any]],
        ids: List[str]
    ) -> None:
        """
        Add documents with their pre-computed embeddings to the store.

        Args:
            documents: Raw text chunks
            embeddings: Pre-computed embedding vectors for each chunk
            metadatas: Metadata for each chunk (e.g., source, category)
            ids: Unique IDs for each chunk
        """
        self.collection.add(
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas,
            ids=ids
        )

    def query(
        self,
        query_embedding: List[float],
        n_results: int = 3,
        where: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """
        Retrieve the most semantically similar documents.

        Args:
            query_embedding: Embedding vector of the query text
            n_results: Number of results to return
            where: Optional metadata filter (e.g., {"category": "plans"})

        Returns:
            ChromaDB query result with documents, distances, and metadata
        """
        kwargs = {
            "query_embeddings": [query_embedding],
            "n_results": min(n_results, self.count()),
            "include": ["documents", "metadatas", "distances"]
        }
        if where:
            kwargs["where"] = where

        return self.collection.query(**kwargs)

    def count(self) -> int:
        """Return number of documents in the store"""
        return self.collection.count()

    def is_empty(self) -> bool:
        """Check if the store has no documents"""
        return self.count() == 0

    def delete_collection(self) -> None:
        """Wipe the collection (useful for re-indexing)"""
        self.client.delete_collection(self.collection.name)
        self.collection = self.client.get_or_create_collection(
            name=self.collection.name,
            metadata={"hnsw:space": "cosine"}
        )
