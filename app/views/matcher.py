import io
from collections import Counter

import pandas as pd
import streamlit as st
from hs_ui import DATA_FAMILIES, SENIORITY, cursor, fam, hbar

st.title("Resume matcher")
st.caption("Your resume is processed in memory for this session only and never stored. Matching runs on a "
           "local embedding model: no data leaves the server.")

up = st.file_uploader("Upload a resume (PDF or .txt)", type=["pdf", "txt"])
text = ""
if up is not None:
    if up.name.lower().endswith(".pdf"):
        from pypdf import PdfReader

        text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(up.read())).pages)
    else:
        text = up.read().decode("utf-8", errors="ignore")
text = st.text_area("…or paste it", value=text, height=180,
                    placeholder="Data Engineer with 3 years of experience in Python, SQL, Airflow, dbt, Snowflake…")

c1, c2, c3 = st.columns([2, 2, 1])
fams = c1.multiselect("Role families", DATA_FAMILIES, default=[], format_func=fam, placeholder="All data & AI")
levels = c2.multiselect("Seniority", SENIORITY, default=[], placeholder="Any level")
remote = c3.toggle("Remote only")

if st.button("Find matches", type="primary", disabled=len(text.strip()) < 40):
    from hiresignal.matching.matcher import match_resume

    with st.spinner("Embedding your resume and ranking open roles…"):
        matches, my_skills = match_resume(text, cursor(), top_k=25, role_families=fams or None,
                                          remote_only=remote, seniorities=levels or None)
    st.write("**Skills found in your resume:** " + (", ".join(my_skills) or "none recognised"))
    if not matches:
        st.info("No open roles match these filters.")
        st.stop()
    df = pd.DataFrame([m.__dict__ for m in matches])
    df["listed"] = [f"{m.n_matched} of {m.n_listed}" if m.n_listed else "none listed" for m in matches]
    df["matched_skills"] = df.matched_skills.apply(", ".join)
    df["missing_skills"] = df.missing_skills.apply(lambda s: ", ".join(s[:6]))
    st.dataframe(df[["score", "title", "company_name", "location", "salary", "skill_fit", "listed",
                     "matched_skills", "missing_skills", "url"]], hide_index=True, column_config={
        "score": st.column_config.ProgressColumn("Match", min_value=0, max_value=1, format="%.2f"),
        "title": "Role", "company_name": "Company", "location": "Location", "salary": "Pay",
        "skill_fit": st.column_config.NumberColumn(
            "Skill fit", format="percent",
            help="Overlap between your skills and the role's listed skills, counted both ways"),
        "listed": st.column_config.TextColumn("Its skills you have", help="Of the skills this posting lists"),
        "matched_skills": "You have", "missing_skills": "You're missing",
        "url": st.column_config.LinkColumn("Apply", display_text="open ↗")})
    st.caption("Match = 80% similarity of meaning (local embeddings) + 20% skill fit. Skill fit counts the overlap "
               "both ways: how many of the role's listed skills you have, and how many of your skills it uses. "
               "A role that lists only one or two skills therefore can't score a perfect fit.")

    gaps = Counter(s for m in matches for s in m.missing_skills)
    if gaps:
        g = pd.DataFrame(gaps.most_common(10), columns=["skill", "roles"])
        st.subheader("Skills that would unlock the most of these roles")
        st.altair_chart(hbar(g, "roles", "skill", value_title="Top matches that ask for it"), width="stretch")
