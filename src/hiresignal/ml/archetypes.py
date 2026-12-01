"""Role archetypes: what *kinds* of data/AI jobs exist, judged by skills rather than titles.

Titles are marketing ("Member of Technical Staff", "Forward Deployed Engineer"); the skill mix is
what the job actually is. We factorise the posting x skill matrix with NMF: each component is a
weighted bundle of skills (an archetype) and each posting a mix of archetypes. NMF over LDA because
the matrix is small/binary and NMF's parts-based components are easier to name and explain.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.decomposition import NMF


def fit_archetypes(postings: pd.DataFrame, skill_names: dict[str, str], k: int = 8,
                   min_skill_count: int = 15) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    exploded = postings[["posting_key", "skills"]].explode("skills").dropna()
    counts = exploded["skills"].value_counts()
    vocab = counts[counts >= min_skill_count].index.tolist()
    keep = exploded[exploded["skills"].isin(vocab)]
    X = pd.crosstab(keep["posting_key"], keep["skills"]).clip(upper=1).astype(float)
    # IDF-style weighting so ubiquitous skills (Python) don't dominate every component.
    idf = np.log(len(X) / (1 + X.sum(axis=0)))
    Xw = X * idf
    errors = {}
    for kk in range(4, 13):
        errors[kk] = float(NMF(n_components=kk, init="nndsvda", random_state=0, max_iter=600).fit(Xw)
                           .reconstruction_err_)
    nmf = NMF(n_components=k, init="nndsvda", random_state=0, max_iter=800)
    W = nmf.fit_transform(Xw)
    H = nmf.components_
    arche = []
    for i, row in enumerate(H):
        top = np.argsort(row)[::-1][:8]
        skills = [Xw.columns[j] for j in top]
        arche.append({
            "archetype_id": i,
            "label": " + ".join(skill_names.get(s, s) for s in skills[:3]),
            "top_skills": [skill_names.get(s, s) for s in skills],
            "top_weights": [round(float(row[j] / row.max()), 3) for j in top],
        })
    arche_df = pd.DataFrame(arche)
    strength = W.max(axis=1)
    assign = pd.DataFrame({
        "posting_key": X.index,
        "archetype_id": W.argmax(axis=1),
        "archetype_strength": strength / (W.sum(axis=1) + 1e-9),
    })
    sizes = assign["archetype_id"].value_counts()
    arche_df["n_postings"] = arche_df["archetype_id"].map(sizes).fillna(0).astype(int)
    return arche_df, assign, {"k": k, "reconstruction_error_by_k": errors, "vocab_size": len(vocab),
                              "n_postings": len(X)}
