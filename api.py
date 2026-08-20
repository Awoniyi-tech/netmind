import hashlib
import json
import time
from contextlib import asynccontextmanager
from typing import Optional

import redis.asyncio as aioredis
from fastapi import FastAPI, HTTPException, Request, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
from pydantic import BaseModel, Field
from loguru import logger

from src.config import settings
from src.retrieval import get_vector_store, add_uploaded_document, get_indexed_sources
from src.engine import stream_query, query
from src.memory import ConversationMemory
from src.quiz import generate_question, evaluate_answer
from src.code_generator import generate_script, save_script
from src.export import export_chat_to_pdf


# ── In-memory session store ────────────────────────────────────
# For production with many users, replace with Redis-backed sessions
_sessions: dict[str, ConversationMemory] = {}

# ── Rate limiter state ─────────────────────────────────────────
_rate_store: dict[str, list[float]] = {}


# ── Startup / shutdown ─────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting NetMind API...")
    get_vector_store()  # preload ChromaDB on startup
    logger.info("Vector store ready.")
    yield
    logger.info("Shutting down NetMind API.")


app = FastAPI(
    title="NetMind API",
    version="1.0.0",
    description="Multi-vendor network intelligence platform API",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8501", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Redis cache (optional — falls back gracefully if Redis is down) ──
_redis: Optional[aioredis.Redis] = None

async def get_redis() -> Optional[aioredis.Redis]:
    global _redis
    if _redis is None:
        try:
            _redis = aioredis.from_url(settings.redis_url, decode_responses=True)
            await _redis.ping()
            logger.info("Redis connected.")
        except Exception:
            logger.warning("Redis unavailable. Running without cache.")
            _redis = None
    return _redis


def _cache_key(query: str, vendor: str, mode: str) -> str:
    raw = f"{query}|{vendor}|{mode}"
    return "netmind:" + hashlib.sha256(raw.encode()).hexdigest()


async def _get_cached(key: str) -> Optional[dict]:
    r = await get_redis()
    if r is None:
        return None
    try:
        val = await r.get(key)
        return json.loads(val) if val else None
    except Exception:
        return None


async def _set_cached(key: str, value: dict, ttl: int = 3600):
    r = await get_redis()
    if r is None:
        return
    try:
        await r.setex(key, ttl, json.dumps(value))
    except Exception:
        pass


# ── Rate limiter ───────────────────────────────────────────────
def _check_rate_limit(client_ip: str) -> bool:
    now = time.time()
    window = 60.0
    limit = settings.rate_limit_per_min

    timestamps = _rate_store.get(client_ip, [])
    timestamps = [t for t in timestamps if now - t < window]

    if len(timestamps) >= limit:
        return False

    timestamps.append(now)
    _rate_store[client_ip] = timestamps
    return True


def _get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _get_or_create_session(session_id: str) -> ConversationMemory:
    if session_id not in _sessions:
        _sessions[session_id] = ConversationMemory()
    return _sessions[session_id]


# ── Request / Response models ──────────────────────────────────
class QueryRequest(BaseModel):
    input:       str         = Field(..., min_length=1, max_length=2000)
    session_id:  str         = Field(..., min_length=1, max_length=64)
    mode:        str         = Field(default="learn")
    vendor:      Optional[str] = Field(default=None)
    stream:      bool        = Field(default=False)


class QueryResponse(BaseModel):
    answer:     str
    sources:    list[dict]
    confidence: float
    mode:       str
    cached:     bool = False


class QuizRequest(BaseModel):
    topic:      str
    vendor:     Optional[str] = None
    difficulty: str = "intermediate"


class EvalRequest(BaseModel):
    question:       str
    correct_answer: str
    student_answer: str
    explanation:    str


class CodeGenRequest(BaseModel):
    task:     str
    vendor:   str
    topology: str = ""
    library:  str = "netmiko"


class HealthResponse(BaseModel):
    status:   str
    db_count: int
    version:  str


# ── Routes ────────────────────────────────────────────────────

@app.get("/health", response_model=HealthResponse)
async def health():
    try:
        store = get_vector_store()
        count = store._collection.count()
        return {"status": "ok", "db_count": count, "version": "1.0.0"}
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))


@app.post("/query", response_model=QueryResponse)
async def query_endpoint(req: QueryRequest, request: Request):
    ip = _get_client_ip(request)
    if not _check_rate_limit(ip):
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded. Max {settings.rate_limit_per_min} requests/minute."
        )

    if req.mode not in ("learn", "troubleshoot", "quiz", "codegen"):
        raise HTTPException(status_code=400, detail=f"Invalid mode: {req.mode}")

    # Check cache for non-streaming requests
    if not req.stream:
        cache_key = _cache_key(req.input, req.vendor or "all", req.mode)
        cached = await _get_cached(cache_key)
        if cached:
            cached["cached"] = True
            logger.debug(f"Cache hit: {req.input[:40]}...")
            return cached

    memory = _get_or_create_session(req.session_id)

    if req.stream:
        async def event_stream():
            for chunk in stream_query(
                user_input=req.input,
                memory=memory,
                mode=req.mode,
                vendor_filter=req.vendor,
            ):
                yield f"data: {json.dumps({'chunk': chunk})}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    result = query(
        user_input=req.input,
        memory=memory,
        mode=req.mode,
        vendor_filter=req.vendor,
    )
    result["cached"] = False

    await _set_cached(cache_key, result)
    return result


@app.post("/quiz/generate")
async def quiz_generate(req: QuizRequest, request: Request):
    ip = _get_client_ip(request)
    if not _check_rate_limit(ip):
        raise HTTPException(status_code=429, detail="Rate limit exceeded.")

    result = generate_question(
        topic=req.topic,
        vendor_filter=req.vendor,
        difficulty=req.difficulty,
    )
    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])
    return result


@app.post("/quiz/evaluate")
async def quiz_evaluate(req: EvalRequest):
    return evaluate_answer(
        question=req.question,
        correct_answer=req.correct_answer,
        student_answer=req.student_answer,
        explanation=req.explanation,
    )


@app.post("/codegen")
async def codegen(req: CodeGenRequest, request: Request):
    ip = _get_client_ip(request)
    if not _check_rate_limit(ip):
        raise HTTPException(status_code=429, detail="Rate limit exceeded.")

    result = generate_script(
        task=req.task,
        vendor=req.vendor,
        topology=req.topology,
        library=req.library,
    )
    path = save_script(result["code"], result["task"])
    result["filename"] = path.name
    return result


@app.post("/documents/upload")
async def upload_document(
    request: Request,
    file:   UploadFile = File(...),
    vendor: str        = Form(default="unknown"),
):
    ip = _get_client_ip(request)
    if not _check_rate_limit(ip):
        raise HTTPException(status_code=429, detail="Rate limit exceeded.")

    max_bytes = settings.max_upload_mb * 1024 * 1024
    content = await file.read()

    if len(content) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Max {settings.max_upload_mb}MB."
        )

    allowed = {".md", ".pdf", ".txt"}
    suffix = "." + file.filename.rsplit(".", 1)[-1].lower()
    if suffix not in allowed:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported file type. Allowed: {', '.join(allowed)}"
        )

    n_chunks = add_uploaded_document(content, file.filename, vendor=vendor)
    return {"filename": file.filename, "chunks_added": n_chunks, "vendor": vendor}


@app.get("/documents")
async def list_documents():
    return get_indexed_sources()


@app.delete("/sessions/{session_id}")
async def clear_session(session_id: str):
    if session_id in _sessions:
        del _sessions[session_id]
    return {"cleared": True}


@app.post("/export/pdf/{session_id}")
async def export_pdf(session_id: str):
    memory = _sessions.get(session_id)
    if not memory or not memory.messages:
        raise HTTPException(status_code=404, detail="Session not found or empty.")

    path = export_chat_to_pdf(memory.to_list())
    return FileResponse(
        path=str(path),
        filename=path.name,
        media_type="application/pdf",
    )


@app.get("/cache/stats")
async def cache_stats():
    r = await get_redis()
    if r is None:
        return {"redis": "unavailable", "cached_keys": 0}
    try:
        keys = await r.keys("netmind:*")
        return {"redis": "connected", "cached_keys": len(keys)}
    except Exception as e:
        return {"redis": "error", "detail": str(e)}


@app.delete("/cache/clear")
async def clear_cache():
    r = await get_redis()
    if r is None:
        return {"cleared": 0}
    try:
        keys = await r.keys("netmind:*")
        if keys:
            await r.delete(*keys)
        return {"cleared": len(keys)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
