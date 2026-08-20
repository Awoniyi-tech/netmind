import time
import streamlit as st
from src.quiz import generate_batch, evaluate_answer
from src.engine import query
from src.memory import ConversationMemory


def render_quiz_page(vendor_filter: str):
    # ── Session state for quiz ────────────────────────────────
    if "quiz_questions"    not in st.session_state: st.session_state.quiz_questions    = []
    if "quiz_current"      not in st.session_state: st.session_state.quiz_current      = 0
    if "quiz_answers"      not in st.session_state: st.session_state.quiz_answers      = {}
    if "quiz_feedbacks"    not in st.session_state: st.session_state.quiz_feedbacks    = {}
    if "quiz_generating"   not in st.session_state: st.session_state.quiz_generating   = False
    if "quiz_done"         not in st.session_state: st.session_state.quiz_done         = False
    if "quiz_start_time"   not in st.session_state: st.session_state.quiz_start_time   = None
    if "side_memory"       not in st.session_state: st.session_state.side_memory       = ConversationMemory()

    questions = st.session_state.quiz_questions

    # ── Setup screen ──────────────────────────────────────────
    if not questions and not st.session_state.quiz_generating:
        st.markdown(
            '<div style="max-width:500px;margin:0 auto;padding-top:2rem;">'
            '<h2 style="color:#F1F5F9;font-size:1.3rem;font-weight:700;margin-bottom:0.3rem;">Quiz Generator</h2>'
            '<p style="color:#64748B;font-size:0.85rem;margin-bottom:1.5rem;">'
            'Questions generated from your HCIP documentation. Every session is different.</p>'
            '</div>',
            unsafe_allow_html=True,
        )

        col1, col2 = st.columns(2)
        with col1:
            topic = st.text_input(
                "Topic",
                placeholder="OSPF, BGP, MPLS, MSTP...",
                label_visibility="visible",
            )
        with col2:
            count = st.selectbox("Questions", [15, 30, 60], index=1)

        if st.button("Generate Quiz", use_container_width=True):
            if not topic:
                st.warning("Enter a topic first.")
            else:
                st.session_state.quiz_generating = True
                st.session_state.quiz_topic      = topic
                st.session_state.quiz_count      = count
                st.rerun()

    # ── Generating screen ─────────────────────────────────────
    elif st.session_state.quiz_generating:
        topic = st.session_state.get("quiz_topic", "OSPF")
        count = st.session_state.get("quiz_count", 30)

        with st.spinner(f"Generating {count} questions on {topic} from your documentation..."):
            questions = generate_batch(
                topic=topic,
                count=count,
                vendor_filter=vendor_filter if vendor_filter != "all" else "huawei",
            )

        if questions:
            st.session_state.quiz_questions  = questions
            st.session_state.quiz_current    = 0
            st.session_state.quiz_answers    = {}
            st.session_state.quiz_feedbacks  = {}
            st.session_state.quiz_done       = False
            st.session_state.quiz_start_time = time.time()
            st.session_state.quiz_generating = False
            st.rerun()
        else:
            st.error("Could not generate questions. Check your knowledge base has content on this topic.")
            st.session_state.quiz_generating = False

    # ── Results screen ────────────────────────────────────────
    elif st.session_state.quiz_done:
        answers   = st.session_state.quiz_answers
        feedbacks = st.session_state.quiz_feedbacks
        correct   = sum(1 for f in feedbacks.values() if f.get("is_correct"))
        total     = len(questions)
        pct       = round(correct / total * 100) if total else 0
        elapsed   = int(time.time() - (st.session_state.quiz_start_time or time.time()))
        mins, sec = divmod(elapsed, 60)

        color = "#22C55E" if pct >= 70 else "#F59E0B" if pct >= 50 else "#EF4444"

        st.markdown(
            f'<div style="text-align:center;padding:2rem 1rem;">'
            f'<div style="font-size:3rem;font-weight:700;color:{color};">{pct}%</div>'
            f'<div style="color:#94A3B8;margin-top:0.5rem;">{correct} / {total} correct &nbsp;·&nbsp; {mins}m {sec}s</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

        # Wrong answers review
        wrong = [(i, q) for i, q in enumerate(questions) if not feedbacks.get(i, {}).get("is_correct")]
        if wrong:
            st.markdown("### Review Wrong Answers")
            for i, q in wrong:
                with st.expander(f"Q{i+1}: {q['question'][:80]}..."):
                    st.markdown(f"**Your answer:** {answers.get(i, 'Not answered')}")
                    st.markdown(f"**Correct:** {q['answerKey']}")
                    fb = feedbacks.get(i, {})
                    if fb.get("feedback"):
                        st.markdown(
                            f'<div style="background:#0F172A;border-left:3px solid #6366F1;'
                            f'padding:0.75rem;border-radius:4px;font-size:0.88rem;color:#CBD5E1;">'
                            f'{fb["feedback"]}</div>',
                            unsafe_allow_html=True,
                        )

        col1, col2 = st.columns(2)
        with col1:
            if st.button("New Quiz", use_container_width=True):
                st.session_state.quiz_questions  = []
                st.session_state.quiz_generating = False
                st.session_state.quiz_done       = False
                st.rerun()
        with col2:
            if st.button("Retry Same Topic", use_container_width=True):
                st.session_state.quiz_generating = True
                st.session_state.quiz_done       = False
                st.rerun()

    # ── Active quiz screen ────────────────────────────────────
    else:
        idx       = st.session_state.quiz_current
        q         = questions[idx]
        answers   = st.session_state.quiz_answers
        feedbacks = st.session_state.quiz_feedbacks
        answered  = idx in answers

        # Progress dots
        total     = len(questions)
        correct_c = sum(1 for f in feedbacks.values() if f.get("is_correct"))
        wrong_c   = sum(1 for f in feedbacks.values() if not f.get("is_correct"))

        # Header row
        col_a, col_b, col_c = st.columns([3, 1, 1])
        with col_a:
            elapsed = int(time.time() - (st.session_state.quiz_start_time or time.time()))
            m, s    = divmod(elapsed, 60)
            st.markdown(
                f'<span style="font-size:0.75rem;color:#64748B;font-family:monospace;">'
                f'{m:02d}:{s:02d} &nbsp;·&nbsp; Q{idx+1}/{total}</span>',
                unsafe_allow_html=True,
            )
        with col_b:
            st.markdown(
                f'<span style="color:#22C55E;font-weight:700;">✓ {correct_c}</span>',
                unsafe_allow_html=True,
            )
        with col_c:
            st.markdown(
                f'<span style="color:#EF4444;font-weight:700;">✗ {wrong_c}</span>',
                unsafe_allow_html=True,
            )

        # Progress bar
        progress_pct = (idx + 1) / total
        st.progress(progress_pct)

        # Topic tag + question
        st.markdown(
            f'<div style="margin:1rem 0 0.3rem;font-size:0.7rem;letter-spacing:0.1em;'
            f'text-transform:uppercase;color:#64748B;">{q.get("topic","")}</div>'
            f'<div style="font-size:0.97rem;line-height:1.7;color:#E2E8F0;'
            f'background:#1E293B;border:1px solid #334155;border-radius:10px;'
            f'padding:1.1rem;margin-bottom:1rem;">{q["question"]}</div>',
            unsafe_allow_html=True,
        )

        # Options
        fb = feedbacks.get(idx, {})
        correct_key = q.get("answerKey", "")

        for opt in q.get("options", []):
            letter = opt[0] if opt else ""
            selected = answers.get(idx) == letter

            if answered:
                if letter == correct_key:
                    style = "border:1.5px solid #22C55E;background:#052e16;color:#6EE7B7;"
                    icon  = "✓"
                elif selected:
                    style = "border:1.5px solid #EF4444;background:#2d0a0a;color:#FCA5A5;"
                    icon  = "✗"
                else:
                    style = "border:1px solid #1E293B;background:#0F172A;color:#475569;"
                    icon  = ""
                st.markdown(
                    f'<div style="{style}border-radius:8px;padding:0.7rem 1rem;'
                    f'margin:0.3rem 0;font-size:0.9rem;display:flex;gap:0.5rem;">'
                    f'<span style="font-weight:700;min-width:20px;">{letter}</span>'
                    f'<span>{opt[3:]}</span>'
                    f'<span style="margin-left:auto;">{icon}</span>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
            else:
                if st.button(
                    opt,
                    key=f"opt_{idx}_{letter}",
                    use_container_width=True,
                ):
                    st.session_state.quiz_answers[idx] = letter
                    with st.spinner("Checking..."):
                        result = evaluate_answer(
                            question=q["question"],
                            options=q.get("options", []),
                            answer_key=correct_key,
                            student_answer=letter,
                            base_explanation=q.get("explanation", ""),
                            topic=q.get("topic", ""),
                        )
                    st.session_state.quiz_feedbacks[idx] = result
                    st.rerun()

        # Feedback after answering
        if answered and fb:
            color   = "#22C55E" if fb.get("is_correct") else "#EF4444"
            label   = "Correct" if fb.get("is_correct") else "Incorrect"
            st.markdown(
                f'<div style="color:{color};font-weight:700;margin:0.8rem 0 0.4rem;">{label}</div>',
                unsafe_allow_html=True,
            )
            if fb.get("feedback"):
                st.markdown(
                    f'<div style="background:#0F172A;border-left:3px solid #6366F1;'
                    f'padding:0.85rem 1rem;border-radius:4px;font-size:0.88rem;'
                    f'color:#CBD5E1;line-height:1.65;margin-bottom:1rem;">'
                    f'{fb["feedback"]}</div>',
                    unsafe_allow_html=True,
                )

        # Navigation
        col1, col2, col3 = st.columns([1, 2, 1])
        with col1:
            if idx > 0 and st.button("← Prev"):
                st.session_state.quiz_current -= 1
                st.rerun()
        with col2:
            if answered:
                if idx < total - 1:
                    if st.button("Next Question →", use_container_width=True):
                        st.session_state.quiz_current += 1
                        st.rerun()
                else:
                    if st.button("Finish Quiz", use_container_width=True):
                        st.session_state.quiz_done = True
                        st.rerun()
        with col3:
            remaining = total - len(answers)
            st.markdown(
                f'<div style="text-align:right;font-size:0.75rem;color:#64748B;padding-top:0.5rem;">'
                f'{remaining} left</div>',
                unsafe_allow_html=True,
            )

        # Side assistant panel
        if answered:
            st.divider()
            st.markdown(
                '<div style="font-size:0.75rem;text-transform:uppercase;letter-spacing:0.08em;'
                'color:#64748B;margin-bottom:0.5rem;">Ask about this topic</div>',
                unsafe_allow_html=True,
            )
            side_input = st.text_input(
                "side_q",
                placeholder=f"Ask anything about {q.get('topic', 'this topic')}...",
                label_visibility="collapsed",
                key=f"side_input_{idx}",
            )
            if side_input:
                with st.spinner(""):
                    result = query(
                        user_input=side_input,
                        memory=st.session_state.side_memory,
                        mode="learn",
                        vendor_filter="huawei",
                    )
                st.markdown(
                    f'<div style="background:#0F172A;border:1px solid #334155;'
                    f'border-radius:8px;padding:0.85rem;font-size:0.88rem;'
                    f'color:#CBD5E1;line-height:1.65;">'
                    f'{result["answer"]}</div>',
                    unsafe_allow_html=True,
                )
