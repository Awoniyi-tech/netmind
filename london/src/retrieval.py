import os
from pathlib import Path
from typing import Optional

from langchain_chroma import Chroma
from langchain_core.documents import Document
from loguru import logger

from src.config import settings
from src.ingestion import load_new_documents, process_uploaded_file


_vector_store: Optional[Chroma] = None
_embeddings = None


def _get_embeddings():
    global _embeddings
    if _embeddings is None:
        logger.info(f"Loading embedding model: {settings.embedding_model}")
        os.environ["TOKENIZERS_PARALLELISM"] = "false"

        try:
            from langchain_huggingface import HuggingFaceEmbeddings
            _embeddings = HuggingFaceEmbeddings(
                model_name=settings.embedding_model,
                model_kwargs={
                    "device": "cpu",
                    "low_cpu_mem_usage": False,
                },
                encode_kwargs={"normalize_embeddings": True},
            )
        except Exception as e:
            logger.warning(f"HuggingFaceEmbeddings failed: {e}. Using fallback...")
            from sentence_transformers import SentenceTransformer
            from langchain_core.embeddings import Embeddings

            class DirectEmbeddings(Embeddings):
                def __init__(self):
                    self.model = SentenceTransformer(
                        settings.embedding_model,
                        device="cpu",
                    )

                def embed_documents(self, texts):
                    return self.model.encode(
                        texts, normalize_embeddings=True
                    ).tolist()

                def embed_query(self, text):
                    return self.model.encode(
                        [text], normalize_embeddings=True
                    )[0].tolist()

            _embeddings = DirectEmbeddings()

    return _embeddings


def get_vector_store(force_reload: bool = False) -> Chroma:
    global _vector_store

    embeddings  = _get_embeddings()
    chroma_path = Path(settings.chroma_path)
    db_exists   = (chroma_path / "chroma.sqlite3").exists()

    if db_exists and not force_reload:
        logger.info("Loading existing ChromaDB...")
        _vector_store = Chroma(
            persist_directory=str(chroma_path),
            embedding_function=embeddings,
        )
    else:
        logger.info("Building ChromaDB from documents...")
        chroma_path.mkdir(parents=True, exist_ok=True)
        _vector_store = Chroma(
            persist_directory=str(chroma_path),
            embedding_function=embeddings,
        )

    new_chunks = load_new_documents(force_reload=force_reload)
    if new_chunks:
        _vector_store.add_documents(new_chunks)
        logger.info(f"Added {len(new_chunks)} new chunks to ChromaDB")

    return _vector_store


def add_uploaded_document(content: bytes, filename: str, vendor: str = "unknown") -> int:
    store  = get_vector_store()
    chunks = process_uploaded_file(content, filename, vendor)
    store.add_documents(chunks)
    logger.info(f"Uploaded: {filename} ({len(chunks)} chunks)")
    return len(chunks)


def retrieve(query: str, vendor_filter=None, doc_type_filter=None, k: int = None) -> list[Document]:
    store        = get_vector_store()
    k            = k or settings.retrieval_k
    where_filter = _build_filter(vendor_filter, doc_type_filter)
    if where_filter:
        return store.similarity_search(query, k=k, filter=where_filter)
    return store.similarity_search(query, k=k)


def retrieve_with_scores(query: str, vendor_filter=None, doc_type_filter=None, k: int = None):
    store        = get_vector_store()
    k            = k or settings.retrieval_k
    where_filter = _build_filter(vendor_filter, doc_type_filter)
    if where_filter:
        return store.similarity_search_with_relevance_scores(query, k=k, filter=where_filter)
    return store.similarity_search_with_relevance_scores(query, k=k)


def _build_filter(vendor, doc_type):
    conditions = []
    if vendor and vendor != "all":
        conditions.append({"vendor": {"$eq": vendor}})
    if doc_type and doc_type != "all":
        conditions.append({"doc_type": {"$eq": doc_type}})
    if not conditions:
        return None
    if len(conditions) == 1:
        return conditions[0]
    return {"$and": conditions}


def get_indexed_sources() -> list[dict]:
    store      = get_vector_store()
    collection = store._collection
    results    = collection.get(include=["metadatas"])
    seen       = set()
    sources    = []
    for meta in results["metadatas"]:
        key = meta.get("source", "")
        if key not in seen:
            seen.add(key)
            sources.append({
                "source":   meta.get("source", ""),
                "vendor":   meta.get("vendor", "unknown"),
                "doc_type": meta.get("doc_type", ""),
                "filename": meta.get("filename", ""),
            })
    return sorted(sources, key=lambda x: (x["vendor"], x["filename"]))
