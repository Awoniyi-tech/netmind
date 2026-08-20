import sys
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()

from src.retrieval import get_vector_store, get_indexed_sources

try:
    print("Checking settings...")
    from src.config import settings
    print(f"Chroma Path: {settings.chroma_path}")
    print(f"Markdown Dir: {settings.markdown_dir}")

    store = get_vector_store()
    print("Vector store loaded.")
    count = store._collection.count()
    print(f"Number of chunks in collection: {count}")

    print("Querying collection for metadata keys...")
    results = store._collection.get(include=["metadatas"])
    print(f"Number of metadata objects: {len(results.get('metadatas', []))}")
    if results.get('metadatas'):
        print("First metadata object sample:")
        print(results['metadatas'][0])

    print("\nCalling get_indexed_sources()...")
    sources = get_indexed_sources()
    print(f"get_indexed_sources() returned {len(sources)} sources:")
    for src in sources:
        print(src)

except Exception as e:
    import traceback
    traceback.print_exc()
