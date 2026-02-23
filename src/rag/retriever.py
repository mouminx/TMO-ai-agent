"""
RAG Retriever Module
The main interface for the RAG system. Handles indexing knowledge base
documents and retrieving relevant context for any query.

How it fits in the pipeline:
    1. At startup: Knowledge base docs are chunked, embedded, and stored
    2. Per request: User query is embedded and matched against stored docs
    3. Top-k results are returned as context strings for the NLG prompt
"""

import os
from typing import List, Dict, Any, Optional

from .embedder import Embedder
from .vector_store import VectorStore


# Distance threshold: only return results that are semantically close enough.
# ChromaDB cosine distance: 0.0 = identical, 2.0 = completely opposite.
# 0.7 is a good threshold for "relevant" results.
RELEVANCE_THRESHOLD = 0.7


class RAGRetriever:
    """
    Main RAG interface. Indexes knowledge base documents at startup
    and retrieves relevant context at query time.
    """

    def __init__(
        self,
        ollama_base_url: str = "http://localhost:11434",
        persist_dir: str = "src/rag/chroma_store",
        knowledge_dir: str = "src/knowledge"
    ):
        """
        Initialize the RAG retriever with embedder and vector store.

        Args:
            ollama_base_url: Ollama API URL
            persist_dir: Where ChromaDB persists to disk
            knowledge_dir: Where knowledge base .md files live
        """
        self.embedder = Embedder(base_url=ollama_base_url)
        self.store = VectorStore(persist_dir=persist_dir)
        self.knowledge_dir = knowledge_dir

    def index_knowledge_base(self, force_reindex: bool = False) -> int:
        """
        Load, chunk, embed, and store all knowledge base documents.
        Skips indexing if docs are already stored (unless force_reindex=True).

        Args:
            force_reindex: If True, wipe and rebuild the index from scratch

        Returns:
            Number of chunks indexed
        """
        if not self.store.is_empty() and not force_reindex:
            print(f"  Knowledge base already indexed ({self.store.count()} chunks). Skipping.")
            return self.store.count()

        if force_reindex:
            print("  Force re-indexing knowledge base...")
            self.store.delete_collection()

        # Load all .md files from the knowledge directory
        chunks, embeddings, metadatas, ids = [], [], [], []

        if not os.path.exists(self.knowledge_dir):
            print(f"  [WARNING] Knowledge directory not found: {self.knowledge_dir}")
            return 0

        for filename in os.listdir(self.knowledge_dir):
            if not filename.endswith(".md"):
                continue

            filepath = os.path.join(self.knowledge_dir, filename)
            category = filename.replace(".md", "")

            with open(filepath, "r", encoding="utf-8") as f:
                content = f.read()

            # Split into chunks (by section headers "##")
            doc_chunks = self._chunk_document(content, category)

            print(f"  Embedding {len(doc_chunks)} chunks from {filename}...")

            for i, chunk in enumerate(doc_chunks):
                chunk_id = f"{category}_{i}"
                embedding = self.embedder.embed(chunk["text"])

                chunks.append(chunk["text"])
                embeddings.append(embedding)
                metadatas.append({
                    "source": filename,
                    "category": category,
                    "title": chunk.get("title", category)
                })
                ids.append(chunk_id)

        if chunks:
            self.store.add_documents(chunks, embeddings, metadatas, ids)

        print(f"  Indexed {len(chunks)} total chunks.")
        return len(chunks)

    def retrieve(
        self,
        query: str,
        n_results: int = 3,
        category_filter: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Retrieve the most relevant knowledge base chunks for a query.

        Args:
            query: The user query or topic to search for
            n_results: Max number of results to return
            category_filter: Optionally restrict to a category (e.g., "faq")

        Returns:
            List of result dicts: {"text", "source", "category", "title", "distance"}
        """
        if self.store.is_empty():
            return []

        query_embedding = self.embedder.embed(query)

        where = {"category": category_filter} if category_filter else None
        raw_results = self.store.query(query_embedding, n_results=n_results, where=where)

        # Unpack and filter by relevance threshold
        results = []
        docs = raw_results.get("documents", [[]])[0]
        metas = raw_results.get("metadatas", [[]])[0]
        distances = raw_results.get("distances", [[]])[0]

        for doc, meta, dist in zip(docs, metas, distances):
            if dist <= RELEVANCE_THRESHOLD:
                results.append({
                    "text": doc,
                    "source": meta.get("source", "unknown"),
                    "category": meta.get("category", "unknown"),
                    "title": meta.get("title", ""),
                    "distance": round(dist, 3)
                })

        return results

    def format_context(self, results: List[Dict[str, Any]]) -> str:
        """
        Format retrieved results into a readable context block for injection
        into the NLG prompt.

        Args:
            results: Output of retrieve()

        Returns:
            Formatted context string
        """
        if not results:
            return ""

        context_lines = ["Relevant T-Mobile knowledge:"]
        for r in results:
            context_lines.append(f"\n[{r['title']}]\n{r['text']}")

        return "\n".join(context_lines)

    def _chunk_document(self, content: str, category: str) -> List[Dict[str, str]]:
        """
        Split a markdown document into chunks by ## section headers.
        Each section becomes one chunk.

        Args:
            content: Full markdown file content
            category: Category label for metadata

        Returns:
            List of {"title", "text"} dicts
        """
        chunks = []
        current_title = category
        current_lines = []

        for line in content.splitlines():
            if line.startswith("## "):
                # Save previous chunk if it has content
                if current_lines:
                    text = "\n".join(current_lines).strip()
                    if text:
                        chunks.append({"title": current_title, "text": text})
                # Start new chunk
                current_title = line.lstrip("# ").strip()
                current_lines = []
            elif line.startswith("# "):
                # Top-level title — use as metadata but don't start a chunk
                continue
            else:
                current_lines.append(line)

        # Don't forget the last chunk
        if current_lines:
            text = "\n".join(current_lines).strip()
            if text:
                chunks.append({"title": current_title, "text": text})

        return chunks
