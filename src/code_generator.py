import re
from pathlib import Path
from datetime import datetime
from typing import Optional

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser

from src.config import settings
from src.retrieval import retrieve


CODEGEN_PROMPT = """
You are a network automation engineer. Generate a complete, production-ready Python script.

Task: {task}
Vendor: {vendor}
Library: {library}
Topology context: {topology}

Documentation context:
{context}

Requirements:
- Use {library} for device interaction
- Device connection parameters must be variables at the top
- Include try/except for connection errors and timeouts
- Use exact {vendor} command syntax from the documentation
- Script must be immediately runnable after filling in device credentials
- Minimal inline comments — only where logic is non-obvious

Return only the Python code. No explanation before or after.
"""


def generate_script(
    task: str,
    vendor: str,
    topology: str = "",
    library: str = "netmiko",
) -> dict:
    docs = retrieve(task, vendor_filter=vendor if vendor != "all" else None, k=5)

    context = "\n\n".join(d.page_content for d in docs) if docs else "No documentation found."
    sources = list({d.metadata.get("source", "") for d in docs})

    llm = ChatGoogleGenerativeAI(
        model=settings.llm_model,
        temperature=0.05,
        google_api_key=settings.google_api_key,
    )

    prompt = ChatPromptTemplate.from_messages([
        ("human", CODEGEN_PROMPT)
    ])

    chain = prompt | llm | StrOutputParser()

    raw = chain.invoke({
        "task":     task,
        "vendor":   vendor,
        "library":  library,
        "topology": topology or "Not specified",
        "context":  context,
    })

    code = _clean_code(raw)

    return {
        "code":    code,
        "sources": sources,
        "vendor":  vendor,
        "library": library,
        "task":    task,
    }


def save_script(code: str, task: str) -> Path:
    exports_dir = Path(settings.exports_dir)
    exports_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = re.sub(r"[^a-z0-9]+", "_", task.lower())[:40]
    filename = f"{timestamp}_{slug}.py"

    path = exports_dir / filename
    path.write_text(code)
    return path


def _clean_code(raw: str) -> str:
    raw = re.sub(r"```python|```py|```", "", raw)
    return raw.strip()
