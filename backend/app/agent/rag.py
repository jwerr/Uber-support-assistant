"""Vector store setup for support-policy documents (RAG).

Uses Chroma with OpenAI embeddings. The collection is built once from the
markdown files in `app/agent/policies/` and persisted to disk so subsequent
container starts don't re-embed everything.
"""
import os
from pathlib import Path

from langchain_chroma import Chroma
from langchain_openai import OpenAIEmbeddings
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

from app.config import get_settings

settings = get_settings()

POLICIES_DIR = Path(__file__).parent / "policies"

_vectorstore: Chroma | None = None


def _load_policy_documents():
    header_splitter = MarkdownHeaderTextSplitter(
        headers_to_split_on=[("#", "title"), ("##", "section")]
    )
    char_splitter = RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=100)

    docs = []
    for path in sorted(POLICIES_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        header_chunks = header_splitter.split_text(text)
        chunks = char_splitter.split_documents(header_chunks)
        for chunk in chunks:
            chunk.metadata["source_file"] = path.name
        docs.extend(chunks)
    return docs


def get_vectorstore() -> Chroma:
    global _vectorstore
    if _vectorstore is not None:
        return _vectorstore

    embeddings = OpenAIEmbeddings(
        model=settings.embedding_model, api_key=settings.openai_api_key
    )

    persist_dir = settings.chroma_persist_dir
    already_built = os.path.isdir(persist_dir) and len(os.listdir(persist_dir)) > 0

    _vectorstore = Chroma(
        collection_name=settings.chroma_collection_name,
        embedding_function=embeddings,
        persist_directory=persist_dir,
    )

    if not already_built:
        docs = _load_policy_documents()
        if docs:
            _vectorstore.add_documents(docs)

    return _vectorstore


def search_policies(query: str, k: int = 3) -> list[dict]:
    """Returns the top-k most relevant policy chunks for a query."""
    vs = get_vectorstore()
    results = vs.similarity_search_with_score(query, k=k)
    return [
        {
            "source": doc.metadata.get("source_file", "unknown"),
            "section": doc.metadata.get("section") or doc.metadata.get("title"),
            "content": doc.page_content,
            "score": float(score),
        }
        for doc, score in results
    ]
