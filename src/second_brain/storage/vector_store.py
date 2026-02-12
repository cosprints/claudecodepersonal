"""ChromaDB vector store for semantic search over messages."""

from __future__ import annotations

from pathlib import Path

import chromadb

from second_brain.models import Message


class VectorStore:
    def __init__(self, chroma_path: Path) -> None:
        chroma_path.parent.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(chroma_path))
        self._collection = self._client.get_or_create_collection(
            name="messages",
            metadata={"hnsw:space": "cosine"},
        )

    def index_messages(self, messages: list[Message]) -> int:
        if not messages:
            return 0

        ids = [m.id for m in messages]
        documents = [m.content for m in messages]
        metadatas = [
            {
                "source": m.source.value,
                "sender_name": m.sender_name,
                "chat_name": m.chat_name,
                "timestamp": m.timestamp.isoformat(),
                "role": m.role.value,
            }
            for m in messages
        ]

        # ChromaDB handles deduplication by ID
        self._collection.upsert(ids=ids, documents=documents, metadatas=metadatas)
        return len(messages)

    def search(
        self,
        query: str,
        n_results: int = 20,
        source_filter: str | None = None,
        chat_filter: str | None = None,
    ) -> list[dict]:
        where_filters = {}
        if source_filter:
            where_filters["source"] = source_filter
        if chat_filter:
            where_filters["chat_name"] = chat_filter

        results = self._collection.query(
            query_texts=[query],
            n_results=n_results,
            where=where_filters if where_filters else None,
        )

        output = []
        if results["ids"] and results["ids"][0]:
            for i, doc_id in enumerate(results["ids"][0]):
                output.append({
                    "id": doc_id,
                    "content": results["documents"][0][i] if results["documents"] else "",
                    "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                    "distance": results["distances"][0][i] if results["distances"] else None,
                })
        return output

    @property
    def count(self) -> int:
        return self._collection.count()
