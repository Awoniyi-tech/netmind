"""
exam_page.py

Full exam UI supporting:
- Dump PDF upload → extract real questions → exam interface
- No dump → generate questions from markdown in Huawei exam style
- Question types: single choice, multiple choice, true/false
- Immediate feedback per question with full explanation
- Progress tracking, timer, results screen
- Configurable batch size (20, 30, 60)
"""

import time
import json
from pathlib import Path
import streamlit as st

from src.dump_processor import (
    process_dump, get_batch, save_processed_dump,
    load_processed_dump,
)
from src.quiz import generate_batch, evaluate_answer
from src.config import settings


EXAM_TYPES = ["HCIP", "HCIA"]
SUBJECTS   = ["Datacom", "Data Center", "WLAN", "Security", "Routing & Switching"]
BATCH_SIZES = [20, 30, 60]

CACHE_DIR = Path("data/cache/dumps")


def _session(key, default=None):
    if key not in st.session_state:
        st.session_state[key] = default
    return st.session_state[key]


def _init():
    _session("exam_questions",    [])
    _session("exam_batch",        [])
    _session("exam_current",      0)
    _session("exam_answers",      {})
    _session("exam_feedbacks",    {})
    _session("exam_done",         False)
    _session("exam_start_time",   None)
    _session("exam_mode",         None)   # "dump" or "generate"
    _session("exam_processing",   False)
    _session("exam_batch_num",    0)
    _session("exam_batch_size",   60)
    _session("multi_selected",    [])


def _reset():
    for k in ["exam_questions","exam_batch","exam_current","exam_answers",
              "exam_feedbacks","exam_done","exam_start_time","exam_mode",
              "exam_processing","exam_batch_num","multi_selected"]:
        if k in st.session_state:
            del st.session_state[k]
    _init()


def _get_explanation(q: dict, student_answer) -> dict:
    answer_key = q.get("answerKey", "")
    if isinstance(answer_key, list):
        correct_set = set(a.strip().upper() for a in answer_key)
    else:
        correct_set = {answer_key.strip().upper()}

    if isinstance(student_answer, list):
        student_set = set(a.strip().upper() for a in student_answer)
    else:
        student_set = {str(student_answer).strip().upper()}

    is_correct = student_set == correct_set

    # If explanation already exists from dump processing, use it
    existing = q.get("explanation", "")
    if existing and len(existing) > 50:
        return {
            "is_correct":  is_correct,
            "correct_key": answer_key,
            "feedback":    existing,
            "score":       100 if is_correct else 0,
        }

    # Otherwise call evaluate_answer to generate one
    return evaluate_answer(
        question=q.get("question", ""),
        options=q.get("options", []),
        answer_key=str(answer_key),
        student_answer=str(student_answer),
        base_explanation=existing,
        topic=q.get("topic", ""),
    )


def render_exam_page(vendor_filter: str):
    _init()

    questions = st.session_state.exam_questions
    batch     = st.session_state.exam_batch

    # ── Setup screen ───────────────────────────────────────────
    if not batch and not st.session_state.exam_processing:
        _render_setup()

    # ── Processing screen ──────────────────────────────────────
    elif st.session_state.exam_processing:
        _render_processing(vendor_filter)

    # ── Results screen ─────────────────────────────────────────
    elif st.session_state.exam_done:
        _render_results()

    # ── Active exam ────────────────────────────────────────────
    else:
        _render_question(vendor_filter)


def _render_setup():
    st.markdown(
        '<h2 style="color:#F1F5F9;font-size:1.25rem;font-weight:700;'
        'margin-bottom:0.25rem;">Exam Practice</h2>'
        '<p style="color:#64748B;font-size:0.85rem;margin-bottom:1.5rem;">'
        'Upload a dump PDF or let the system generate questions from the knowledge base.</p>',
        unsafe_allow_html=True,
    )

    tab1, tab2 = st.tabs(["Upload Dump PDF", "Generate Questions"])

    # ── Tab 1: Dump upload ─────────────────────────────────────
    with tab1:
        st.markdown(
            '<p style="color:#94A3B8;font-size:0.85rem;">Upload your Huawei exam dump PDF. '
            'The system extracts the real questions and adds detailed explanations.</p>',
            unsafe_allow_html=True,
        )

        col1, col2 = st.columns(2)
        with col1:
            exam_type = st.selectbox("Exam Type", EXAM_TYPES, key="setup_exam_type")
        with col2:
            subject = st.selectbox("Subject", SUBJECTS, key="setup_subject")

        col3, col4 = st.columns(2)
        with col3:
            batch_size = st.selectbox(
                "Questions per batch", BATCH_SIZES,
                index=BATCH_SIZES.index(60), key="setup_batch_size_dump"
            )
        with col4:
            add_explain = st.checkbox(
                "Add explanations during processing",
                value=True,
                help="Takes longer but gives richer feedback. Uncheck to start faster — explanations generated on-the-fly instead.",
                key="setup_add_explain",
            )

        uploaded = st.file_uploader(
            "Dump PDF", type=["pdf"],
            label_visibility="collapsed",
            key="setup_dump_file",
        )

        # Check for previously processed dump
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cached = list(CACHE_DIR.glob("*.json"))
        if cached:
            st.markdown(
                '<p style="color:#64748B;font-size:0.8rem;margin-top:0.5rem;">'
                f'Previously processed: {", ".join(f.stem for f in cached)}</p>',
                unsafe_allow_html=True,
            )
            use_cached = st.selectbox(
                "Load previous dump",
                ["-- select --"] + [f.stem for f in cached],
                key="setup_cached",
            )
            if use_cached != "-- select --" and st.button("Load Cached"):
                path = CACHE_DIR / f"{use_cached}.json"
                qs   = load_processed_dump(path)
                st.session_state.exam_questions  = qs
                st.session_state.exam_batch_size = batch_size
                st.session_state.exam_batch      = get_batch(qs, 0, batch_size)
                st.session_state.exam_batch_num  = 0
                st.session_state.exam_mode       = "dump"
                st.session_state.exam_start_time = time.time()
                st.rerun()

        if uploaded and st.button("Process Dump & Start", use_container_width=True):
            st.session_state.exam_processing  = True
            st.session_state.exam_mode        = "dump"
            st.session_state.exam_batch_size  = batch_size
            st.session_state["_dump_bytes"]   = uploaded.read()
            st.session_state["_dump_name"]    = uploaded.name
            st.session_state["_dump_exam"]    = exam_type
            st.session_state["_dump_subject"] = subject
            st.session_state["_add_explain"]  = add_explain
            st.rerun()

    # ── Tab 2: Generate questions ──────────────────────────────
    with tab2:
        st.markdown(
            '<p style="color:#94A3B8;font-size:0.85rem;">No dump? The system generates '
            'Huawei-style questions from the knowledge base in exam format.</p>',
            unsafe_allow_html=True,
        )

        col1, col2 = st.columns(2)
        with col1:
            gen_exam = st.selectbox("Exam Type", EXAM_TYPES, key="gen_exam_type")
        with col2:
            gen_subj = st.selectbox("Subject", SUBJECTS, key="gen_subject")

        col3, col4 = st.columns(2)
        with col3:
            gen_topic = st.text_input(
                "Topic focus (optional)",
                placeholder="OSPF, BGP, MSTP...",
                key="gen_topic",
            )
        with col4:
            gen_count = st.selectbox(
                "Number of questions", BATCH_SIZES,
                index=BATCH_SIZES.index(30), key="gen_count"
            )

        if st.button("Generate Exam", use_container_width=True, key="gen_start"):
            st.session_state.exam_processing  = True
            st.session_state.exam_mode        = "generate"
            st.session_state.exam_batch_size  = gen_count
            st.session_state["_gen_exam"]     = gen_exam
            st.session_state["_gen_subj"]     = gen_subj
            st.session_state["_gen_topic"]    = gen_topic or gen_subj
            st.session_state["_gen_count"]    = gen_count
            st.rerun()


def _render_processing(vendor_filter: str):
    mode = st.session_state.exam_mode

    if mode == "dump":
        with st.spinner("Processing dump PDF — extracting questions and adding explanations..."):
            pdf_bytes = st.session_state.get("_dump_bytes", b"")
            pdf_name  = st.session_state.get("_dump_name", "dump.pdf")
            exam_type = st.session_state.get("_dump_exam", "HCIP")
            subject   = st.session_state.get("_dump_subject", "Datacom")
            add_expl  = st.session_state.get("_add_explain", True)

            # Save PDF temporarily
            tmp_path = Path("data/cache") / pdf_name
            tmp_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path.write_bytes(pdf_bytes)

            questions = process_dump(
                pdf_path=tmp_path,
                exam_type=exam_type,
                subject=subject,
                vendor_filter=vendor_filter if vendor_filter != "all" else "huawei",
                add_explanations=add_expl,
            )

            # Cache processed dump
            cache_name = pdf_name.replace(".pdf", "")
            save_processed_dump(
                questions,
                CACHE_DIR / f"{cache_name}.json"
            )

    else:  # generate
        topic = st.session_state.get("_gen_topic", "OSPF")
        count = st.session_state.get("_gen_count", 30)
        with st.spinner(f"Generating {count} exam questions on {topic}..."):
            questions = generate_batch(
                topic=topic,
                count=count,
                vendor_filter=vendor_filter if vendor_filter != "all" else "huawei",
            )

    if questions:
        batch_size = st.session_state.exam_batch_size
        st.session_state.exam_questions  = questions
        st.session_state.exam_batch      = get_batch(questions, 0, batch_size)
        st.session_state.exam_batch_num  = 0
        st.session_state.exam_current    = 0
        st.session_state.exam_answers    = {}
        st.session_state.exam_feedbacks  = {}
        st.session_state.exam_done       = False
        st.session_state.exam_start_time = time.time()
        st.session_state.exam_processing = False
        st.rerun()
    else:
        st.error("Could not extract or generate questions. Try a different dump or topic.")
        st.session_state.exam_processing = False


def _render_results():
    answers   = st.session_state.exam_answers
    feedbacks = st.session_state.exam_feedbacks
    batch     = st.session_state.exam_batch
    all_qs    = st.session_state.exam_questions
    batch_num = st.session_state.exam_batch_num
    batch_size= st.session_state.exam_batch_size

    correct = sum(1 for f in feedbacks.values() if f.get("is_correct"))
    total   = len(batch)
    pct     = round(correct / total * 100) if total else 0
    elapsed = int(time.time() - (st.session_state.exam_start_time or time.time()))
    m, s    = divmod(elapsed, 60)

    color = "#22C55E" if pct >= 70 else "#F59E0B" if pct >= 50 else "#EF4444"
    grade = "Pass" if pct >= 70 else "Borderline" if pct >= 60 else "Fail"

    st.markdown(
        f'<div style="text-align:center;padding:1.5rem 1rem;">'
        f'<div style="font-size:3rem;font-weight:700;color:{color};">{pct}%</div>'
        f'<div style="color:#94A3B8;margin-top:0.4rem;">'
        f'{correct}/{total} correct &nbsp;·&nbsp; {m}m {s}s &nbsp;·&nbsp; '
        f'<span style="color:{color};">{grade}</span></div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    # Wrong answers review
    wrong = [
        (i, q) for i, q in enumerate(batch)
        if not feedbacks.get(i, {}).get("is_correct")
    ]
    if wrong:
        st.markdown("### Review Wrong Answers")
        for i, q in wrong:
            answer_key = q.get("answerKey", "")
            if isinstance(answer_key, list):
                answer_key = ", ".join(answer_key)
            with st.expander(f"Q{i+1} [{q.get('topic','')}] {q['question'][:70]}..."):
                user_ans = answers.get(i, "Not answered")
                if isinstance(user_ans, list):
                    user_ans = ", ".join(user_ans)
                st.markdown(
                    f'<div style="font-size:0.88rem;color:#EF4444;margin-bottom:0.5rem;">'
                    f'Your answer: {user_ans} &nbsp;·&nbsp; Correct: {answer_key}</div>',
                    unsafe_allow_html=True,
                )
                fb = feedbacks.get(i, {})
                if fb.get("feedback"):
                    st.markdown(
                        f'<div style="background:#0F172A;border-left:3px solid #6366F1;'
                        f'padding:0.75rem;border-radius:4px;font-size:0.85rem;'
                        f'color:#CBD5E1;line-height:1.7;">{fb["feedback"]}</div>',
                        unsafe_allow_html=True,
                    )

    # Navigation buttons
    st.divider()
    has_more = (batch_num + 1) * batch_size < len(all_qs)
    col1, col2, col3 = st.columns(3)

    with col1:
        if st.button("Retry This Batch", use_container_width=True):
            st.session_state.exam_current   = 0
            st.session_state.exam_answers   = {}
            st.session_state.exam_feedbacks = {}
            st.session_state.exam_done      = False
            st.session_state.exam_start_time= time.time()
            st.rerun()

    with col2:
        if has_more and st.button("Next Batch →", use_container_width=True):
            next_batch_num = batch_num + 1
            next_batch     = get_batch(all_qs, next_batch_num, batch_size)
            st.session_state.exam_batch     = next_batch
            st.session_state.exam_batch_num = next_batch_num
            st.session_state.exam_current   = 0
            st.session_state.exam_answers   = {}
            st.session_state.exam_feedbacks = {}
            st.session_state.exam_done      = False
            st.session_state.exam_start_time= time.time()
            st.rerun()

    with col3:
        if st.button("New Exam", use_container_width=True):
            _reset()
            st.rerun()

    if has_more:
        remaining = len(all_qs) - (batch_num + 1) * batch_size
        st.caption(f"{remaining} more questions available in next batch.")


def _render_question(vendor_filter: str):
    batch     = st.session_state.exam_batch
    idx       = st.session_state.exam_current
    answers   = st.session_state.exam_answers
    feedbacks = st.session_state.exam_feedbacks
    total     = len(batch)

    if idx >= total:
        st.session_state.exam_done = True
        st.rerun()
        return

    q        = batch[idx]
    answered = idx in answers
    q_type   = q.get("type", "single")
    options  = q.get("options", [])

    answer_key = q.get("answerKey", "")
    if isinstance(answer_key, list):
        correct_set = set(a.strip().upper() for a in answer_key)
    else:
        correct_set = {answer_key.strip().upper()}

    # ── Header ─────────────────────────────────────────────────
    correct_c = sum(1 for f in feedbacks.values() if f.get("is_correct"))
    wrong_c   = len(feedbacks) - correct_c
    elapsed   = int(time.time() - (st.session_state.exam_start_time or time.time()))
    m, s      = divmod(elapsed, 60)

    col_a, col_b, col_c, col_d = st.columns([3, 1, 1, 1])
    with col_a:
        st.markdown(
            f'<span style="font-size:0.75rem;color:#64748B;font-family:monospace;">'
            f'Q{idx+1}/{total} &nbsp;·&nbsp; {m:02d}:{s:02d} &nbsp;·&nbsp; '
            f'{q.get("exam_type","HCIP")} {q.get("subject","Datacom")}</span>',
            unsafe_allow_html=True,
        )
    with col_b:
        type_label = {"single": "Single", "multiple": "Multiple", "truefalse": "T/F"}.get(q_type, "")
        st.markdown(
            f'<span style="font-size:0.7rem;background:#1E293B;border:1px solid #334155;'
            f'padding:2px 8px;border-radius:12px;color:#94A3B8;">{type_label}</span>',
            unsafe_allow_html=True,
        )
    with col_c:
        st.markdown(f'<span style="color:#22C55E;font-weight:700;">✓ {correct_c}</span>', unsafe_allow_html=True)
    with col_d:
        st.markdown(f'<span style="color:#EF4444;font-weight:700;">✗ {wrong_c}</span>', unsafe_allow_html=True)

    st.progress((idx + 1) / total)

    # ── Topic + question ───────────────────────────────────────
    st.markdown(
        f'<div style="font-size:0.7rem;letter-spacing:0.1em;text-transform:uppercase;'
        f'color:#64748B;margin:0.8rem 0 0.3rem;">{q.get("topic","")}</div>'
        f'<div style="font-size:0.95rem;line-height:1.75;color:#E2E8F0;'
        f'background:#1E293B;border:1px solid #334155;border-radius:10px;'
        f'padding:1rem 1.1rem;margin-bottom:1rem;">{q["question"]}</div>',
        unsafe_allow_html=True,
    )

    # ── Multiple choice instruction ────────────────────────────
    if q_type == "multiple":
        st.markdown(
            '<p style="font-size:0.78rem;color:#F59E0B;margin-bottom:0.5rem;">'
            '⚠ Multiple correct answers — select all that apply, then click Submit.</p>',
            unsafe_allow_html=True,
        )

    fb = feedbacks.get(idx, {})

    # ── Options ────────────────────────────────────────────────
    if q_type == "truefalse":
        _render_truefalse(idx, q, answered, correct_set, fb)
    elif q_type == "multiple":
        _render_multiple(idx, q, answered, correct_set, fb, options)
    else:
        _render_single(idx, q, answered, correct_set, fb, options)

    # ── Explanation ────────────────────────────────────────────
    if answered and fb.get("feedback"):
        is_correct = fb.get("is_correct", False)
        color  = "#22C55E" if is_correct else "#EF4444"
        label  = "Correct" if is_correct else "Incorrect"
        st.markdown(
            f'<div style="color:{color};font-weight:700;margin:0.8rem 0 0.4rem;">{label}</div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            f'<div style="background:#0F172A;border-left:3px solid #6366F1;'
            f'padding:0.9rem 1rem;border-radius:4px;font-size:0.88rem;'
            f'color:#CBD5E1;line-height:1.75;margin-bottom:1rem;">'
            f'{fb["feedback"]}</div>',
            unsafe_allow_html=True,
        )

    # ── Navigation ─────────────────────────────────────────────
    col1, col2, col3 = st.columns([1, 2, 1])
    with col1:
        if idx > 0 and st.button("← Prev"):
            st.session_state.exam_current -= 1
            st.session_state.multi_selected = []
            st.rerun()
    with col2:
        if answered:
            if idx < total - 1:
                if st.button("Next Question →", use_container_width=True):
                    st.session_state.exam_current   += 1
                    st.session_state.multi_selected  = []
                    st.rerun()
            else:
                if st.button("Finish Exam", use_container_width=True):
                    st.session_state.exam_done = True
                    st.rerun()
    with col3:
        remaining = total - len(answers)
        st.markdown(
            f'<div style="text-align:right;font-size:0.75rem;color:#64748B;padding-top:0.5rem;">'
            f'{remaining} left</div>',
            unsafe_allow_html=True,
        )


def _submit_answer(idx, q, student_answer):
    with st.spinner("Checking..."):
        result = _get_explanation(q, student_answer)
    st.session_state.exam_answers[idx]   = student_answer
    st.session_state.exam_feedbacks[idx] = result
    st.rerun()


def _render_single(idx, q, answered, correct_set, fb, options):
    for opt in options:
        letter = opt[0].upper() if opt else ""
        _render_option_button(idx, q, opt, letter, answered, correct_set, fb, "single")


def _render_truefalse(idx, q, answered, correct_set, fb):
    for opt in ["True", "False"]:
        letter = opt
        _render_option_button(idx, q, opt, opt.upper(), answered, correct_set, fb, "truefalse")


def _render_multiple(idx, q, answered, correct_set, fb, options):
    if not answered:
        selected = st.session_state.get("multi_selected", [])
        for opt in options:
            letter = opt[0].upper() if opt else ""
            checked = letter in selected
            if st.checkbox(opt, value=checked, key=f"mc_{idx}_{letter}"):
                if letter not in selected:
                    selected.append(letter)
            else:
                if letter in selected:
                    selected.remove(letter)
        st.session_state.multi_selected = selected

        if st.button("Submit Answer", use_container_width=True, key=f"submit_mc_{idx}"):
            if selected:
                _submit_answer(idx, q, selected)
    else:
        # Show colored results
        ans_set = set()
        raw_ans = st.session_state.exam_answers.get(idx, [])
        if isinstance(raw_ans, list):
            ans_set = set(a.upper() for a in raw_ans)
        else:
            ans_set = {raw_ans.upper()}

        for opt in options:
            letter = opt[0].upper() if opt else ""
            is_in_correct  = letter in correct_set
            is_in_student  = letter in ans_set

            if is_in_correct:
                style = "border:1.5px solid #22C55E;background:#052e16;color:#6EE7B7;"
                icon  = "✓"
            elif is_in_student and not is_in_correct:
                style = "border:1.5px solid #EF4444;background:#2d0a0a;color:#FCA5A5;"
                icon  = "✗"
            else:
                style = "border:1px solid #1E293B;background:#0F172A;color:#475569;"
                icon  = ""

            st.markdown(
                f'<div style="{style}border-radius:8px;padding:0.65rem 1rem;'
                f'margin:0.3rem 0;font-size:0.9rem;">'
                f'<span style="font-weight:700;min-width:20px;display:inline-block;">{letter}</span>'
                f' {opt[3:] if len(opt) > 3 else opt} '
                f'<span style="float:right;">{icon}</span></div>',
                unsafe_allow_html=True,
            )


def _render_option_button(idx, q, opt, letter, answered, correct_set, fb, q_type):
    if answered:
        student_raw = st.session_state.exam_answers.get(idx, "")
        if isinstance(student_raw, list):
            student_set = set(a.upper() for a in student_raw)
        else:
            student_set = {str(student_raw).upper()}

        is_correct_opt = letter in correct_set
        is_student_opt = letter in student_set

        if is_correct_opt:
            style = "border:1.5px solid #22C55E;background:#052e16;color:#6EE7B7;"
            icon  = "✓"
        elif is_student_opt and not is_correct_opt:
            style = "border:1.5px solid #EF4444;background:#2d0a0a;color:#FCA5A5;"
            icon  = "✗"
        else:
            style = "border:1px solid #1E293B;background:#0F172A;color:#475569;"
            icon  = ""

        display = opt[3:] if len(opt) > 3 and opt[1] == "." else opt
        st.markdown(
            f'<div style="{style}border-radius:8px;padding:0.65rem 1rem;'
            f'margin:0.3rem 0;font-size:0.9rem;">'
            f'<span style="font-weight:700;min-width:24px;display:inline-block;">{letter}</span>'
            f' {display}'
            f'<span style="float:right;">{icon}</span></div>',
            unsafe_allow_html=True,
        )
    else:
        if st.button(opt, key=f"opt_{idx}_{letter}_{q_type}", use_container_width=True):
            _submit_answer(idx, q, letter)
