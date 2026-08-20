import hashlib
import json
import re
from pathlib import Path
from typing import Optional

from langchain_community.document_loaders import TextLoader
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter
from langchain_core.documents import Document
from loguru import logger

from src.config import settings, SUPPORTED_VENDORS, DOC_TYPES


REGISTRY_PATH = Path(settings.cache_dir) / "ingested_files.json"

# Headers to split on — matches your HCIP document structure
MARKDOWN_HEADERS = [
    ("#",   "chapter"),
    ("##",  "section"),
    ("###", "subsection"),
]


def _load_registry() -> dict:
    if REGISTRY_PATH.exists():
        return json.loads(REGISTRY_PATH.read_text())
    return {}


def _save_registry(registry: dict):
    REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    REGISTRY_PATH.write_text(json.dumps(registry, indent=2))


def _file_hash(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def _detect_vendor(path: Path) -> str:
    for vendor in SUPPORTED_VENDORS:
        if vendor in path.parts:
            return vendor
    return "unknown"


def _detect_doc_type(path: Path) -> str:
    name = path.stem.lower()
    if any(k in name for k in ["hcip", "hcia", "hcie", "ccna", "ccnp"]):
        return "certification"
    if any(k in name for k in ["manual", "datasheet", "guide", "spec"]):
        return "device_manual"
    if "rfc" in name:
        return "rfc"
    return "certification"


def _split_by_headers(text: str, metadata: dict) -> list[Document]:
    """
    Split markdown by headers first (keeps chapters intact),
    then apply a size limit only if a section is extremely long.
    Every chunk gets the chapter/section name as metadata so the
    LLM always knows what topic it is reading about.
    """
    header_splitter = MarkdownHeaderTextSplitter(
        headers_to_split_on=MARKDOWN_HEADERS,
        strip_headers=False,
    )

    header_chunks = header_splitter.split_text(text)

    # Secondary splitter only for sections that are too long
    secondary = RecursiveCharacterTextSplitter(
        chunk_size=3000,
        chunk_overlap=300,
        separators=["\n\n", "\n", ". ", " "],
    )

    result = []
    for chunk in header_chunks:
        content = chunk.page_content.strip()
        if not content:
            continue

        # Build enriched metadata — chapter context on every chunk
        chunk_meta = {**metadata}
        chunk_meta.update(chunk.metadata)

        # Add the chapter/section name to the content itself
        # This "grounds" the LLM — it always sees what topic it's in
        chapter   = chunk.metadata.get("chapter", "")
        section   = chunk.metadata.get("section", "")
        topic_tag = chapter or section
        if topic_tag:
            chunk_meta["topic"] = topic_tag
            enriched_content = f"[Topic: {topic_tag}]\n\n{content}"
        else:
            enriched_content = content

        if len(enriched_content) <= 3000:
            result.append(Document(
                page_content=enriched_content,
                metadata=chunk_meta,
            ))
        else:
            # Split large sections but keep topic tag on each piece
            sub_chunks = secondary.create_documents(
                [enriched_content], metadatas=[chunk_meta]
            )
            result.extend(sub_chunks)

    return result


def load_new_documents(force_reload: bool = False) -> list[Document]:
    registry      = {} if force_reload else _load_registry()
    markdown_root = Path(settings.markdown_dir)
    all_chunks: list[Document] = []
    new_files = 0

    for md_file in sorted(markdown_root.rglob("*.md")):
        file_hash = _file_hash(md_file)
        rel_path  = str(md_file.relative_to(markdown_root))

        if rel_path in registry and registry[rel_path] == file_hash:
            logger.debug(f"Skipping (unchanged): {rel_path}")
            continue

        try:
            text = md_file.read_text(encoding="utf-8")
        except Exception as e:
            logger.warning(f"Failed to read {md_file.name}: {e}")
            continue

        vendor   = _detect_vendor(md_file)
        doc_type = _detect_doc_type(md_file)

        base_meta = {
            "source":    rel_path,
            "filename":  md_file.name,
            "vendor":    vendor,
            "doc_type":  doc_type,
            "file_hash": file_hash,
        }

        chunks = _split_by_headers(text, base_meta)
        all_chunks.extend(chunks)
        registry[rel_path] = file_hash
        new_files += 1
        logger.info(f"Ingested: {rel_path} ({len(chunks)} chunks)")

    _save_registry(registry)

    if new_files == 0:
        logger.info("No new documents found.")
    else:
        logger.info(f"Total: {new_files} new files — {len(all_chunks)} chunks")

    return all_chunks


def process_uploaded_file(
    content: bytes,
    filename: str,
    vendor: str = "unknown",
    doc_type: str = "user_upload",
) -> list[Document]:
    upload_dir = Path(settings.markdown_dir) / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    dest   = upload_dir / filename
    dest.write_bytes(content)
    suffix = Path(filename).suffix.lower()

    if suffix == ".pdf":
        text     = _extract_pdf_text(dest)
        md_path  = dest.with_suffix(".md")
        md_path.write_text(text)
        dest     = md_path
    elif suffix not in (".md", ".txt"):
        raise ValueError(f"Unsupported file type: {suffix}")

    text = dest.read_text(encoding="utf-8")
    base_meta = {
        "source":    f"uploads/{dest.name}",
        "filename":  dest.name,
        "vendor":    vendor,
        "doc_type":  doc_type,
        "file_hash": _file_hash(dest),
    }

    return _split_by_headers(text, base_meta)


def _extract_pdf_text(pdf_path: Path) -> str:
    try:
        import fitz
        doc   = fitz.open(str(pdf_path))
        pages = [page.get_text() for page in doc]
        doc.close()
        return "\n\n".join(pages)
    except ImportError:
        raise RuntimeError("PyMuPDF not installed. Run: pip install pymupdf")
