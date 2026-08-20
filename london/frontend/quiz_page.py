import time
import streamlit as st
from src.quiz import generate_batch, evaluate_answer
from src.engine import query
from src.memory import ConversationMemory


def render_quiz_page(vendor_filter: str):
    if "qz_questions"  not in st.session_state: st.session_state.qz_questions  = []
    if "qz_current"    not in st.session_state: st.session_state.qz_current    = 0
    if "qz_answers"    not in st.session_state: st.session_state.qz_answers    = {}
    if "qz_feedbacks"  not in st.session_state: st.session_state.qz_feedbacks  = {}
    if "qz_generating" not in st.session_state: st.session_state.qz_generating = False
    if "qz_done"       not in st.session_state: st.session_state.qz_done       = False
    if "qz_start_time" not in st.session_state: st.session_state.qz_start_time = None
    if "qz_side_mem"   not in st.session_state: st.session_state.qz_side_mem   = ConversationMemory()

    questions = st.session_state.qz_questions

    if not questions and not st.session_state.qz_generating:
        st.markdown(
            '<h2 style="color:#F1F5F9;font-size:1.25rem;font-weight:700;'
            'margin-bottom:0.2rem;">Quiz Generator</h2>'
            '<p style="color:#64748B;font-size:0.85rem;margin-bottom:1.5rem;">'
            'Questions generated from your HCIP documentation. Every session is different.</p>',
            unsafe_allow_html=True,
        )
        col1, col2 = st.columns(2)
        with col1:
            topic = st.text_input("Topic", placeholder="OSPF, BGP, MSTP, VLAN, MPLS...")
        with col2:
            count = st.selectbox("Number of questions", [15, 30, 60], index=1)

        if st.button("Generate Quiz", use_container_width=True):
            if not topic:
                st.warning("Enter a topic first.")
            else:
                st.session_state.qz_topic     = topic
                st.session_state.qz_count     = count
                st.session_state.qz_generating = True
                st.rerun()

    elif st.session_state.qz_generating:
        topic = st.session_state.get("qz_topic", "OSPF")
        count = st.session_state.get("qz_count", 30)
        with st.spinner(f"Generating {count} questions on {topic}..."):
            try:
                qs = generate_batch(
                    topic=topic,
                    count=count,
                    vendor_filter=vendor_filter if vendor_filter != "all" else "huawei",
                )
            except Exception as e:
                st.error(f"Generation failed: {e}")
                st.session_state.qz_generating = False
                st.stop()

        if qs:
            st.session_state.qz_questions  = qs
            st.session_state.qz_current    = 0
            st.session_state.qz_answers    = {}
            st.session_state.qz_feedbacks  = {}
            st.session_state.qz_done       = False
            st.session_state.qz_start_time = time.time()
        else:
            st.error("No questions generated. Check your knowledge base has content on this topic.")

        st.session_state.qz_generating = False
        st.rerun()

    elif st.session_state.qz_done:
        _render_results()
    else:
        _render_question(vendor_filter)


def _render_results():
    feedbacks = st.session_state.qz_feedbacks
    questions = st.session_state.qz_questions
    correct   = sum(1 for f in feedbacks.values() if f.get("is_correct"))
    total     = len(questions)
    pct       = round(correct / total * 100) if total else 0
    elapsed   = int(time.time() - (st.session_state.qz_start_time or time.time()))
    m, s      = divmod(elapsed, 60)
    color     = "#22C55E" if pct >= 70 else "#F59E0B" if pct >= 50 else "#EF4444"

    st.markdown(
        f'<div style="text-align:center;padding:2rem 1rem;">'
        f'<div style="font-size:3rem;font-weight:700;color:{color};">{pct}%</div>'
        f'<div style="color:#94A3B8;margin-top:0.5rem;">'
        f'{correct}/{total} correct &nbsp;·&nbsp; {m}m {s}s</div></div>',
        unsafe_allow_html=True,
    )

    wrong = [(i, q) for i, q in enumerate(questions)
             if not feedbacks.get(i, {}).get("is_correct")]
    if wrong:
        st.markdown("### Review Wrong Answers")
        for i, q in wrong:
            with st.expander(f"Q{i+1}: {q['question'][:80]}..."):
                st.markdown(f"**Correct:** {q['answerKey']}")
                fb = feedbacks.get(i, {})
                if fb.get("feedback"):
                    st.markdown(
                        f'<div style="background:#0F172A;border-left:3px solid #6366F1;'
                        f'padding:0.75rem;border-radius:4px;font-size:0.88rem;'
                        f'color:#CBD5E1;line-height:1.65;">{fb["feedback"]}</div>',
                        unsafe_allow_html=True,
                    )

    col1, col2 = st.columns(2)
    with col1:
        if st.button("New Quiz", use_container_width=True):
            for k in ["qz_questions","qz_current","qz_answers","qz_feedbacks",
                      "qz_done","qz_start_time","qz_generating"]:
                if k in st.session_state:
                    del st.session_state[k]
            st.rerun()
    with col2:
        if st.button("Retry Same Topic", use_container_width=True):
            st.session_state.qz_generating = True
            st.session_state.qz_done       = False
            st.rerun()


def _render_question(vendor_filter: str):
    questions = st.session_state.qz_questions
    idx       = st.session_state.qz_current
    answers   = st.session_state.qz_answers
    feedbacks = st.session_state.qz_feedbacks
    total     = len(questions)

    if idx >= total:
        st.session_state.qz_done = True
        st.rerun()
        return

    q           = questions[idx]
    answered    = idx in answers
    correct_key = q.get("answerKey", "")
    correct_c   = sum(1 for f in feedbacks.values() if f.get("is_correct"))
    wrong_c     = len(feedbacks) - correct_c
    elapsed     = int(time.time() - (st.session_state.qz_start_time or time.time()))
    m, s        = divmod(elapsed, 60)

    col_a, col_b, col_c = st.columns([4, 1, 1])
    with col_a:
        st.markdown(
            f'<span style="font-size:0.75rem;color:#64748B;font-family:monospace;">'
            f'Q{idx+1}/{total} &nbsp;·&nbsp; {m:02d}:{s:02d}</span>',
            unsafe_allow_html=True,
        )
    with col_b:
        st.markdown(f'<span style="color:#22C55E;font-weight:700;">✓ {correct_c}</span>', unsafe_allow_html=True)
    with col_c:
        st.markdown(f'<span style="color:#EF4444;font-weight:700;">✗ {wrong_c}</span>', unsafe_allow_html=True)

    st.progress((idx + 1) / total)

    st.markdown(
        f'<div style="font-size:0.7rem;letter-spacing:0.1em;text-transform:uppercase;'
        f'color:#64748B;margin:0.8rem 0 0.3rem;">{q.get("topic","")}</div>'
        f'<div style="font-size:0.95rem;line-height:1.75;color:#E2E8F0;'
        f'background:#1E293B;border:1px solid #334155;border-radius:10px;'
        f'padding:1rem 1.1rem;margin-bottom:1rem;">{q["question"]}</div>',
        unsafe_allow_html=True,
    )

    fb = feedbacks.get(idx, {})
    for opt in q.get("options", []):
        letter = opt[0].upper() if opt else ""
        if answered:
            if letter == correct_key:
                style, icon = "border:1.5px solid #22C55E;background:#052e16;color:#6EE7B7;", "✓"
            elif answers.get(idx) == letter:
                style, icon = "border:1.5px solid #EF4444;background:#2d0a0a;color:#FCA5A5;", "✗"
            else:
                style, icon = "border:1px solid #1E293B;background:#0F172A;color:#475569;", ""
            st.markdown(
                f'<div style="{style}border-radius:8px;padding:0.65rem 1rem;'
                f'margin:0.3rem 0;font-size:0.9rem;">'
                f'<span style="font-weight:700;min-width:24px;display:inline-block;">{letter}</span>'
                f' {opt[3:] if len(opt) > 3 else opt}'
                f'<span style="float:right;">{icon}</span></div>',
                unsafe_allow_html=True,
            )
        else:
            if st.button(opt, key=f"qz_opt_{idx}_{letter}", use_container_width=True):
                with st.spinner("Checking..."):
                    result = evaluate_answer(
                        question=q["question"],
                        options=q.get("options", []),
                        answer_key=correct_key,
                        student_answer=letter,
                        base_explanation=q.get("explanation", ""),
                        topic=q.get("topic", ""),
                    )
                st.session_state.qz_answers[idx]   = letter
                st.session_state.qz_feedbacks[idx] = result
                st.rerun()

    if answered and fb.get("feedback"):
        color = "#22C55E" if fb.get("is_correct") else "#EF4444"
        label = "Correct" if fb.get("is_correct") else "Incorrect"
        st.markdown(
            f'<div style="color:{color};font-weight:700;margin:0.8rem 0 0.4rem;">{label}</div>'
            f'<div style="background:#0F172A;border-left:3px solid #6366F1;'
            f'padding:0.85rem 1rem;border-radius:4px;font-size:0.88rem;'
            f'color:#CBD5E1;line-height:1.65;margin-bottom:1rem;">'
            f'{fb["feedback"]}</div>',
            unsafe_allow_html=True,
        )

    col1, col2, col3 = st.columns([1, 2, 1])
    with col1:
        if idx > 0 and st.button("← Prev"):
            st.session_state.qz_current -= 1
            st.rerun()
    with col2:
        if answered:
            if idx < total - 1:
                if st.button("Next →", use_container_width=True):
                    st.session_state.qz_current += 1
                    st.rerun()
            else:
                if st.button("Finish Quiz", use_container_width=True):
                    st.session_state.qz_done = True
                    st.rerun()
    with col3:
        st.markdown(
            f'<div style="text-align:right;font-size:0.75rem;color:#64748B;'
            f'padding-top:0.5rem;">{total - len(answers)} left</div>',
            unsafe_allow_html=True,
        )

    if answered:
        st.divider()
        st.markdown(
            '<div style="font-size:0.75rem;text-transform:uppercase;letter-spacing:0.08em;'
            'color:#64748B;margin-bottom:0.5rem;">Ask about this topic</div>',
            unsafe_allow_html=True,
        )
        side_input = st.text_input(
            "side_q", placeholder=f"Ask anything about {q.get('topic','this topic')}...",
            label_visibility="collapsed", key=f"qz_side_{idx}",
        )
        if side_input:
            with st.spinner(""):
                result = query(
                    user_input=side_input,
                    memory=st.session_state.qz_side_mem,
                    mode="learn",
                    vendor_filter="huawei",
                )
            st.markdown(
                f'<div style="background:#0F172A;border:1px solid #334155;'
                f'border-radius:8px;padding:0.85rem;font-size:0.88rem;'
                f'color:#CBD5E1;line-height:1.65;">{result["answer"]}</div>',
                unsafe_allow_html=True,
            )
