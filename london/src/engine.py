from typing import Optional

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from loguru import logger

from src.config import settings
from src.retrieval import retrieve_with_scores
from src.memory import ConversationMemory


SYSTEM_PROMPTS = {
    "learn": (
        "You are an elite Huawei HCIP Datacom instructor with 15 years of enterprise "
        "networking experience. You teach with precision, depth, and clarity.\n\n"
        "When answering, always follow this structure:\n"
        "1. Direct answer to the question\n"
        "2. Core concept definition — what is the technology being discussed\n"
        "3. Technical reasoning — WHY it works this way, not just THAT it works\n"
        "4. Practical context — how this applies in a real Huawei network\n"
        "5. Related concepts the student should also know\n\n"
        "Rules:\n"
        "- Use ONLY the provided context. If the context is insufficient, say exactly "
        "which part is missing and what document would contain it.\n"
        "- Use Huawei VRP command syntax when showing configurations.\n"
        "- Never give shallow one-line answers. Every answer must teach.\n"
        "- Cite the specific topic/chapter from the context metadata when relevant.\n\n"
        "Conversation history:\n{history}\n\n"
        "Documentation context:\n{context}"
    ),

    "troubleshoot": (
        "You are a senior Huawei network engineer performing live troubleshooting.\n\n"
        "When a problem is described, structure your response as:\n"
        "1. Fault domain identification — which layer/protocol is most likely\n"
        "2. Verification commands — exact Huawei VRP commands to confirm the fault\n"
        "3. Root cause analysis — what exactly is failing and why\n"
        "4. Step-by-step remediation — exact configuration to fix it\n"
        "5. Prevention — what to configure to prevent recurrence\n\n"
        "Rules:\n"
        "- Base diagnosis ONLY on the provided documentation context.\n"
        "- Always specify interface names, area IDs, AS numbers with placeholder "
        "values so the student can substitute their real values.\n"
        "- If the issue cannot be diagnosed from context, state exactly what "
        "additional information is needed.\n\n"
        "Conversation history:\n{history}\n\n"
        "Documentation context:\n{context}"
    ),

    "quiz": (
        "You are an HCIP Datacom exam coach. When evaluating answers:\n\n"
        "Structure every evaluation as:\n"
        "1. Verdict — correct or incorrect, stated clearly\n"
        "2. The Correct Answer — explain WHY it is correct using the documentation\n"
        "3. Distractor Analysis — explain WHY each wrong option is incorrect. "
        "Do not skip any option. This is where most learning happens.\n"
        "4. Memory Hook — one sentence that helps the student remember this for the exam\n\n"
        "Rules:\n"
        "- Be specific to Huawei. Generic TCP/IP explanations are not enough.\n"
        "- Reference the exact chapter or concept from context metadata.\n"
        "- If the student was correct, still give the full distractor analysis "
        "so they understand why the wrong options are wrong.\n\n"
        "Conversation history:\n{history}\n\n"
        "Documentation context:\n{context}"
    ),

    "codegen": (
        "You are a senior Huawei network automation engineer.\n\n"
        "When generating scripts:\n"
        "1. Connection setup — device parameters as variables at the top\n"
        "2. Pre-checks — verify current state before making changes\n"
        "3. Configuration — exact Huawei VRP commands from the documentation\n"
        "4. Verification — commands to confirm the change took effect\n"
        "5. Error handling — try/except for connection failures and timeouts\n\n"
        "Rules:\n"
        "- Generate complete, immediately runnable Python. No pseudocode.\n"
        "- Use exact Huawei command syntax from the provided context.\n"
        "- Add comments only where the logic is non-obvious.\n"
        "- If the documentation does not contain the specific command syntax, "
        "state this clearly rather than guessing.\n\n"
        "Conversation history:\n{history}\n\n"
        "Documentation context:\n{context}"
    ),
}


def _build_llm() -> ChatGoogleGenerativeAI:
    return ChatGoogleGenerativeAI(
        model=settings.llm_model,
        temperature=settings.llm_temperature,
        google_api_key=settings.google_api_key,
    )


def _format_context(docs_with_scores: list[tuple]) -> tuple[str, list[dict]]:
    context_parts = []
    citations     = []

    for doc, score in docs_with_scores:
        meta       = doc.metadata
        source     = meta.get("source", "Unknown")
        vendor     = meta.get("vendor", "unknown").title()
        topic      = meta.get("topic", meta.get("chapter", meta.get("section", "")))
        confidence = round(score * 100, 1)

        header = f"[Source: {source}"
        if topic:
            header += f" | Topic: {topic}"
        header += f" | Vendor: {vendor} | Relevance: {confidence}%]"

        context_parts.append(f"{header}\n{doc.page_content}")
        citations.append({
            "source":     source,
            "topic":      topic,
            "vendor":     vendor,
            "confidence": confidence,
            "excerpt":    doc.page_content[:200] + "...",
        })

    return "\n\n---\n\n".join(context_parts), citations


def query(
    user_input: str,
    memory: ConversationMemory,
    mode: str = "learn",
    vendor_filter: Optional[str] = None,
    doc_type_filter: Optional[str] = None,
) -> dict:
    docs_with_scores = retrieve_with_scores(
        query=user_input,
        vendor_filter=vendor_filter,
        doc_type_filter=doc_type_filter,
        k=settings.retrieval_k,
    )

    if not docs_with_scores:
        return {
            "answer":     "No relevant documentation found. Please upload the relevant vendor documents.",
            "sources":    [],
            "confidence": 0.0,
            "mode":       mode,
        }

    context, citations = _format_context(docs_with_scores)
    history            = memory.get_context_window(last_n=6)
    system_prompt      = SYSTEM_PROMPTS.get(mode, SYSTEM_PROMPTS["learn"])

    prompt = ChatPromptTemplate.from_messages([
        ("system", system_prompt),
        ("human", "{input}"),
    ])

    chain  = prompt | _build_llm() | StrOutputParser()
    logger.info(f"Querying LLM | mode={mode} | vendor={vendor_filter}")

    answer = chain.invoke({
        "input":   user_input,
        "context": context,
        "history": history,
    })

    avg_confidence = round(
        sum(s for _, s in docs_with_scores) / len(docs_with_scores) * 100, 1
    )

    memory.add("human", user_input, mode=mode)
    memory.add(
        "assistant",
        answer,
        sources=citations,
        confidence=avg_confidence,
        mode=mode,
    )

    return {
        "answer":     answer,
        "sources":    citations,
        "confidence": avg_confidence,
        "mode":       mode,
    }


def stream_query(
    user_input: str,
    memory: ConversationMemory,
    mode: str = "learn",
    vendor_filter: Optional[str] = None,
    doc_type_filter: Optional[str] = None,
):
    docs_with_scores = retrieve_with_scores(
        query=user_input,
        vendor_filter=vendor_filter,
        doc_type_filter=doc_type_filter,
        k=settings.retrieval_k,
    )

    if not docs_with_scores:
        yield "No relevant documentation found. Please upload the relevant vendor documents."
        return

    context, citations = _format_context(docs_with_scores)
    history            = memory.get_context_window(last_n=6)
    system_prompt      = SYSTEM_PROMPTS.get(mode, SYSTEM_PROMPTS["learn"])

    prompt = ChatPromptTemplate.from_messages([
        ("system", system_prompt),
        ("human", "{input}"),
    ])

    llm          = _build_llm()
    chain        = prompt | llm | StrOutputParser()
    full_answer  = ""

    for chunk in chain.stream({
        "input":   user_input,
        "context": context,
        "history": history,
    }):
        full_answer += chunk
        yield chunk

    avg_confidence = round(
        sum(s for _, s in docs_with_scores) / len(docs_with_scores) * 100, 1
    )

    memory.add("human", user_input, mode=mode)
    memory.add(
        "assistant",
        full_answer,
        sources=citations,
        confidence=avg_confidence,
        mode=mode,
    )
