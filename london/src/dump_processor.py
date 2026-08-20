"""
dump_processor.py

Extracts questions from a Huawei exam dump PDF.
Handles: single choice, multiple choice, true/false.
Uses Gemini to parse the PDF text into structured questions,
then grounds each explanation using the HCIP markdown document.
"""

import json
import re
from pathlib import Path
from typing import Optional

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser

from src.config import settings
from src.retrieval import retrieve


PARSE_PROMPT = """
You are extracting exam questions from a Huawei certification dump.

Raw dump text:
{text}

Extract EXACTLY the questions in this text. Do not generate new questions.
Preserve the original question text and options exactly as written.
Determine the question type: single (one correct answer), multiple (multiple correct answers), truefalse.

Return a JSON array only. No extra text. No markdown fences.
[
  {{
    "id": 1,
    "type": "single",
    "topic": "detected topic e.g. OSPF/BGP/MPLS/VLAN",
    "question": "exact question text",
    "options": ["A. ...", "B. ...", "C. ...", "D. ..."],
    "answerKey": "A",
    "explanation": ""
  }}
]

For multiple choice, answerKey is a list: ["A", "C"]
For truefalse, options are ["True", "False"] and answerKey is "True" or "False"
If you cannot find the answer in the text, set answerKey to null.
"""

EXPLAIN_PROMPT = """
You are an elite Huawei HCIP/HCIA exam coach.

Question: {question}
Options:
{options}
Correct answer: {answer_key}
Question type: {q_type}

Documentation context from official Huawei materials:
{context}

Write a structured explanation following this EXACT format:

**Correct Answer: {answer_key}**

**Why this is correct:**
[Precise technical explanation of why the correct answer is right. 
Reference Huawei VRP behavior, RFC standards, or protocol specifics.
Use the documentation context above to ground your explanation.]

**Why other options are wrong:**
[For EVERY wrong option, explain exactly why it is incorrect.
Be specific — "B is wrong because..." not just "B is incorrect".
This is the most important learning moment.]

**Memory Hook:**
[One sentence that locks in the correct answer for exam day.]

**Related Huawei Concept:**
[One additional thing from the documentation the student should know.]
"""


def _extract_text_from_pdf(pdf_path: Path) -> str:
    try:
        import fitz
        doc   = fitz.open(str(pdf_path))
        pages = [page.get_text() for page in doc]
        doc.close()
        return "\n".join(pages)
    except ImportError:
        raise RuntimeError("PyMuPDF not installed. Run: pip install pymupdf")


def _parse_questions_from_text(
    text: str,
    llm: ChatGoogleGenerativeAI,
    batch_size: int = 3000,
) -> list[dict]:
    # Split text into overlapping chunks to avoid missing questions
    # that span page boundaries
    chunks    = []
    words     = text.split()
    step      = batch_size // 6  # roughly 500 words per chunk
    for i in range(0, len(words), step):
        chunk = " ".join(words[i:i + step + 50])  # 50 word overlap
        chunks.append(chunk)

    prompt = ChatPromptTemplate.from_messages([("human", PARSE_PROMPT)])
    chain  = prompt | llm | StrOutputParser()

    all_questions = []
    seen_ids      = set()

    for chunk in chunks:
        if len(chunk.strip()) < 100:
            continue
        try:
            raw   = chain.invoke({"text": chunk})
            clean = re.sub(r"```json|```", "", raw).strip()
            batch = json.loads(clean)
            for q in batch:
                # Deduplicate by question text
                key = q.get("question", "")[:80]
                if key and key not in seen_ids:
                    seen_ids.add(key)
                    all_questions.append(q)
        except (json.JSONDecodeError, Exception):
            continue

    # Re-number questions
    for i, q in enumerate(all_questions):
        q["id"] = i + 1

    return all_questions


def _add_explanation(
    question: dict,
    llm: ChatGoogleGenerativeAI,
    vendor_filter: str = "huawei",
) -> dict:
    topic   = question.get("topic", question.get("question", "")[:50])
    docs    = retrieve(topic, vendor_filter=vendor_filter, k=6)
    context = "\n\n".join(d.page_content for d in docs) if docs else ""

    options     = question.get("options", [])
    answer_key  = question.get("answerKey", "")
    if isinstance(answer_key, list):
        answer_key = ", ".join(answer_key)

    prompt = ChatPromptTemplate.from_messages([("human", EXPLAIN_PROMPT)])
    chain  = prompt | llm | StrOutputParser()

    try:
        explanation = chain.invoke({
            "question":   question.get("question", ""),
            "options":    "\n".join(options),
            "answer_key": answer_key,
            "q_type":     question.get("type", "single"),
            "context":    context if context else "No specific documentation found. Use expert networking knowledge.",
        })
        question["explanation"] = explanation
    except Exception:
        question["explanation"] = f"The correct answer is {answer_key}."

    return question


def process_dump(
    pdf_path: Path,
    exam_type: str = "HCIP",
    subject: str = "Datacom",
    vendor_filter: str = "huawei",
    add_explanations: bool = True,
) -> list[dict]:
    """
    Main function: extract questions from dump PDF + add explanations.

    Returns list of question dicts ready for the exam UI.
    """
    llm = ChatGoogleGenerativeAI(
        model=settings.llm_model,
        temperature=0.1,
        google_api_key=settings.google_api_key,
    )

    print(f"Extracting text from {pdf_path.name}...")
    text = _extract_text_from_pdf(pdf_path)

    print(f"Parsing questions from dump...")
    questions = _parse_questions_from_text(text, llm)
    print(f"Found {len(questions)} questions")

    if add_explanations:
        print("Adding explanations (this takes a few minutes)...")
        for i, q in enumerate(questions):
            questions[i] = _add_explanation(q, llm, vendor_filter)
            if (i + 1) % 10 == 0:
                print(f"  Explained {i+1}/{len(questions)}")

    # Tag with exam metadata
    for q in questions:
        q["exam_type"] = exam_type
        q["subject"]   = subject

    return questions


def get_batch(
    questions: list[dict],
    batch_num: int,
    batch_size: int = 60,
) -> list[dict]:
    start = batch_num * batch_size
    end   = start + batch_size
    return questions[start:end]


def save_processed_dump(questions: list[dict], output_path: Path):
    output_path.write_text(json.dumps(questions, indent=2))


def load_processed_dump(path: Path) -> list[dict]:
    return json.loads(path.read_text())
