"""
Run this to force a full rebuild of the ChromaDB vector database.
Use when you want to re-process all documents from scratch.
"""
import sys
sys.path.insert(0, ".")
import shutil
from pathlib import Path

def rebuild():
    chroma_path = Path("data/chroma_db")
    cache_path  = Path("data/cache/ingested_files.json")

    if chroma_path.exists():
        shutil.rmtree(chroma_path)
        print("Cleared ChromaDB.")

    if cache_path.exists():
        cache_path.unlink()
        print("Cleared file registry.")

    from src.retrieval import get_vector_store
    store = get_vector_store(force_reload=True)
    count = store._collection.count()
    print(f"Rebuild complete. {count} chunks indexed.")


if __name__ == "__main__":
    rebuild()
