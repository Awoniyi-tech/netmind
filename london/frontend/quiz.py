import json
import re
from typing import Optional

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser

from src.config import settings
from src.retrieval import retrieve


BATCH_PROMPT = """
You are an elite Huawei HCIP Datacom exam question generator AND senior instructor.

Generate exactly {count} exam questions from the context below.
Model your questions on real Huawei competition exam style:
- "Which of the following is WRONG/INCORRECT?" style questions
- Scenario-based questions with specific topology details
- Questions that combine two related concepts
- Questions where 3 options look correct but only 1 is precisely right
- Questions testing edge cases and exception behaviors

Context from documentation:
{context}

Topic: {topic}

For each question explanation, follow this exact structure:
- Why the correct answer is right (technical reasoning from the context)
- Why option X is wrong (specific technical reason for each wrong option)
- A memory hook — one sentence to remember this for the exam

Rules:
- Every question must be directly answerable from the context
- Wrong options must be plausible misconceptions — not obviously wrong
- Use exact Huawei VRP terminology and command syntax
- Vary question difficulty across the batch
- Never repeat the same concept twice

Return a JSON array only. No extra text. No markdown fences. Just the array.
Format:
[
  {{
    "id": 1,
    "type": "single",
    "topic": "exact topic name from context",
    "question": "question text",
    "options": ["A. ...", "B. ...", "C. ...", "D. ..."],
    "answerKey": "A",
    "explanation": "1. Correct: [why A is right]. 2. Wrong options: [A is wrong because...] [B is wrong because...] [C is wrong because...]. 3. Memory hook: [one sentence]",
    "source_hint": "chapter or section this came from"
  }}
]
"""

EVALUATE_PROMPT = """
You are an elite Huawei HCIP Datacom exam coach evaluating a student's answer.

Question: {question}
All options:
{options}
Correct answer: {answer_key}
Student selected: {student_answer}
Base explanation: {base_explanation}

Additional documentation context:
{context}

Structure your evaluation EXACTLY like this:

**Verdict:** [CORRECT / INCORRECT]

**The Correct Answer ({answer_key}):**
[Explain precisely why this answer is correct. Use technical reasoning from the documentation. Reference Huawei-specific behavior, not generic networking theory.]

**Distractor Analysis:**
[For EVERY option that is NOT the correct answer, explain exactly why it is wrong. Be specific. "A is wrong because..." — this is where the real learning happens. If a wrong option contains a true statement, explain why it still doesn't answer the question.]

**Memory Hook:**
[One sentence that helps the student lock in the correct answer for exam day.]

**Related Concept:**
[One related thing from the documentation the student should also know about this topic.]
"""


def generate_batch(
    topic: str,
    count: int = 30,
    vendor_filter: Optional[str] = "huawei",
) -> list[dict]:
    docs = retrieve(topic, vendor_filter=vendor_filter, k=10)
    if not docs:
        return []

    context = "\n\n---\n\n".join(d.page_content for d in docs)
    sources = list({d.metadata.get("source", "") for d in docs})

    llm = ChatGoogleGenerativeAI(
        model=settings.llm_model,
        temperature=0.7,
        google_api_key=settings.google_api_key,
    )

    prompt = ChatPromptTemplate.from_messages([("human", BATCH_PROMPT)])
    chain  = prompt | llm | StrOutputParser()

    all_questions = []
    batch_size    = 15
    batches       = (count + batch_size - 1) // batch_size

    for i in range(batches):
        remaining = min(batch_size, count - len(all_questions))
        try:
            raw   = chain.invoke({
                "count":   remaining,
                "topic":   topic,
                "context": context,
            })
            clean = re.sub(r"```json|```", "", raw).strip()
            batch = json.loads(clean)
            for q in batch:
                q["id"]      = len(all_questions) + q.get("id", 1)
                q["sources"] = sources
            all_questions.extend(batch)
        except (json.JSONDecodeError, Exception):
            continue

        if len(all_questions) >= count:
            break

    return all_questions[:count]


def evaluate_answer(
    question: str,
    options: list[str],
    answer_key: str,
    student_answer: str,
    base_explanation: str,
    topic: str = "",
) -> dict:
    is_correct = student_answer.strip().upper() == answer_key.strip().upper()

    docs    = retrieve(topic or question[:80], vendor_filter="huawei", k=6)
    context = "\n\n".join(d.page_content for d in docs) if docs else ""

    llm = ChatGoogleGenerativeAI(
        model=settings.llm_model,
        temperature=0.1,
        google_api_key=settings.google_api_key,
    )

    prompt = ChatPromptTemplate.from_messages([("human", EVALUATE_PROMPT)])
    chain  = prompt | llm | StrOutputParser()

    feedback = chain.invoke({
        "question":         question,
        "options":          "\n".join(options),
        "answer_key":       answer_key,
        "student_answer":   student_answer,
        "context":          context,
        "base_explanation": base_explanation,
    })

    return {
        "is_correct":  is_correct,
        "correct_key": answer_key,
        "feedback":    feedback,
        "score":       100 if is_correct else 0,
    }
