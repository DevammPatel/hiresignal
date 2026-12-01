"""Salary model: predicts the annual USD pay range for a posting from what the posting says.

Design decisions (each one is in docs/decisions/0005-salary-model.md):
  * Target = log(salary midpoint). Pay is right-skewed; log makes errors multiplicative (10% off
    is equally bad at $80k and $400k) and stabilises variance.
  * Three quantile gradient-boosting models (p10/p50/p90) -> a point estimate AND an 80%
    prediction interval, whose empirical coverage we measure.
  * GroupKFold by company: no company appears in both train and validation. A random split
    leaks "OpenAI pays a lot" across folds and reports flattering, useless accuracy.
  * Company identity is NOT a feature, so the model generalises to companies it has never seen.
  * Baselines (global median; median by role family x seniority) are reported alongside, so the
    model has to earn its complexity.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.decomposition import TruncatedSVD
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.model_selection import GroupKFold

CAT_COLS = ["role_family", "seniority", "region", "country_code", "metro", "workplace_type"]
NUM_COLS = ["years_experience_min", "n_skills", "is_remote"]
QUANTILES = (0.1, 0.5, 0.9)
N_TOP_SKILLS = 100
N_TITLE_DIMS = 40


@dataclass
class SalaryModel:
    categories: dict[str, list] = field(default_factory=dict)
    top_skills: list[str] = field(default_factory=list)
    tfidf: TfidfVectorizer | None = None
    svd: TruncatedSVD | None = None
    models: dict[float, HistGradientBoostingRegressor] = field(default_factory=dict)
    conformal_q: float = 0.0  # log-scale widening learned by conformalized quantile regression

    # ---------------------------------------------------------------- features
    def _fit_vocab(self, df: pd.DataFrame) -> None:
        self.categories = {c: sorted(df[c].dropna().astype(str).unique().tolist()) for c in CAT_COLS}
        counts = pd.Series([s for sk in df["skills"] for s in sk]).value_counts()
        self.top_skills = counts.head(N_TOP_SKILLS).index.tolist()
        self.tfidf = TfidfVectorizer(ngram_range=(1, 2), min_df=3, max_features=8000, sublinear_tf=True)
        tf = self.tfidf.fit_transform(df["title"].fillna(""))
        self.svd = TruncatedSVD(n_components=min(N_TITLE_DIMS, tf.shape[1] - 1), random_state=0).fit(tf)

    def features(self, df: pd.DataFrame) -> pd.DataFrame:
        X = pd.DataFrame(index=df.index)
        for c in CAT_COLS:
            X[c] = pd.Categorical(df[c].astype("string"), categories=self.categories[c])
        for c in NUM_COLS:
            X[c] = pd.to_numeric(df[c], errors="coerce").astype(float)
        skill_sets = df["skills"].apply(lambda s: set(s) if s is not None else set())
        sk = pd.DataFrame({f"skill__{s}": skill_sets.apply(lambda ss, s=s: float(s in ss)) for s in self.top_skills},
                          index=df.index)
        tdims = self.svd.transform(self.tfidf.transform(df["title"].fillna("")))
        td = pd.DataFrame(tdims, index=df.index, columns=[f"title__svd{i}" for i in range(tdims.shape[1])])
        return pd.concat([X, sk, td], axis=1)

    # ---------------------------------------------------------------- fit / predict
    def fit(self, df: pd.DataFrame) -> SalaryModel:
        self._fit_vocab(df)
        X, y = self.features(df), np.log(df["salary_mid_usd"].to_numpy())
        for q in QUANTILES:
            m = HistGradientBoostingRegressor(loss="quantile", quantile=q, learning_rate=0.06, max_iter=400,
                                              max_leaf_nodes=31, min_samples_leaf=20, l2_regularization=1.0,
                                              categorical_features="from_dtype", random_state=0)
            self.models[q] = m.fit(X, y)
        return self

    def predict(self, df: pd.DataFrame) -> pd.DataFrame:
        X = self.features(df)
        preds = {f"p{int(q * 100)}": np.exp(m.predict(X)) for q, m in self.models.items()}
        out = pd.DataFrame(preds, index=df.index)
        # quantile crossing guard: enforce p10 <= p50 <= p90
        arr = np.sort(out[["p10", "p50", "p90"]].to_numpy(), axis=1)
        out[["p10", "p50", "p90"]] = arr
        if self.conformal_q:
            out["p10"] *= np.exp(-self.conformal_q)
            out["p90"] *= np.exp(self.conformal_q)
        return out


def conformal_scores(y: np.ndarray, p10: np.ndarray, p90: np.ndarray) -> np.ndarray:
    """CQR non-conformity score in log space: how far outside [p10, p90] the truth fell (<0 = inside)."""
    return np.maximum(np.log(p10) - np.log(y), np.log(y) - np.log(p90))


def conformal_quantile(scores: np.ndarray, alpha: float = 0.2) -> float:
    n = len(scores)
    level = min(1.0, np.ceil((n + 1) * (1 - alpha)) / n)
    return float(np.quantile(scores, level, method="higher"))


def conformal_check(df: pd.DataFrame, oof: pd.DataFrame, alpha: float = 0.2, seed: int = 0) -> dict:
    """Honest coverage of the calibrated interval: calibrate on half the companies, test on the other half
    (and swap). Every number here is on companies unseen by both the model and the calibration."""
    y = df["salary_mid_usd"].to_numpy()
    s = conformal_scores(y, oof["p10"].to_numpy(), oof["p90"].to_numpy())
    comps = df["company_key"].unique()
    rng = np.random.default_rng(seed)
    half = set(rng.choice(comps, size=len(comps) // 2, replace=False))
    a = df["company_key"].isin(half).to_numpy()
    cov, widths = [], []
    for cal, test in ((a, ~a), (~a, a)):
        q = conformal_quantile(s[cal], alpha)
        lo, hi = oof["p10"].to_numpy()[test] * np.exp(-q), oof["p90"].to_numpy()[test] * np.exp(q)
        cov.append(np.mean((y[test] >= lo) & (y[test] <= hi)))
        widths.append(np.median(hi - lo))
    return {"conformal_pi80_coverage": float(np.mean(cov)), "conformal_pi80_median_width_usd": float(np.mean(widths)),
            "conformal_q_full": conformal_quantile(s, alpha)}


def _metrics(y: np.ndarray, p50: np.ndarray, p10: np.ndarray | None = None, p90: np.ndarray | None = None) -> dict:
    ape = np.abs(p50 - y) / y
    ss_res = np.sum((np.log(y) - np.log(p50)) ** 2)
    ss_tot = np.sum((np.log(y) - np.log(y).mean()) ** 2)
    m = {
        "mae_usd": float(np.mean(np.abs(p50 - y))),
        "median_ape": float(np.median(ape)),
        "within_10pct": float(np.mean(ape <= 0.10)),
        "within_20pct": float(np.mean(ape <= 0.20)),
        "r2_log": float(1 - ss_res / ss_tot),
    }
    if p10 is not None:
        m["pi80_coverage"] = float(np.mean((y >= p10) & (y <= p90)))
        m["pi80_median_width_usd"] = float(np.median(p90 - p10))
    return m


def cross_validate(df: pd.DataFrame, n_splits: int = 5) -> tuple[dict, pd.DataFrame]:
    """Out-of-fold predictions with company-grouped folds; returns metrics + OOF frame."""
    y = df["salary_mid_usd"].to_numpy()
    oof = pd.DataFrame(index=df.index, columns=["p10", "p50", "p90", "base_global", "base_group"], dtype=float)
    for tr, va in GroupKFold(n_splits=n_splits).split(df, groups=df["company_key"]):
        dtr, dva = df.iloc[tr], df.iloc[va]
        model = SalaryModel().fit(dtr)
        oof.iloc[va, :3] = model.predict(dva)[["p10", "p50", "p90"]].to_numpy()
        oof.iloc[va, 3] = dtr["salary_mid_usd"].median()
        grp = dtr.groupby(["role_family", "seniority"])["salary_mid_usd"].median()
        keys = list(zip(dva["role_family"], dva["seniority"], strict=True))
        oof.iloc[va, 4] = [grp.get(k, dtr["salary_mid_usd"].median()) for k in keys]
    res = {
        "model": _metrics(y, oof.p50.to_numpy(), oof.p10.to_numpy(), oof.p90.to_numpy()),
        "baseline_global_median": _metrics(y, oof.base_global.to_numpy()),
        "baseline_family_x_seniority_median": _metrics(y, oof.base_group.to_numpy()),
    }
    da = df["is_data_ai"].to_numpy(dtype=bool)
    if da.sum() > 50:
        res["model_data_ai_subset"] = _metrics(y[da], oof.p50.to_numpy()[da], oof.p10.to_numpy()[da],
                                               oof.p90.to_numpy()[da])
    return res, oof


GROUPS = {
    "role family": ["role_family"], "seniority": ["seniority"], "years of experience": ["years_experience_min"],
    "location (region/country/metro)": ["region", "country_code", "metro"],
    "remote / workplace": ["workplace_type", "is_remote"], "skills": "skill__", "job title text": "title__",
    "skill count": ["n_skills"],
}


def grouped_permutation_importance(model: SalaryModel, df: pd.DataFrame, seed: int = 0) -> pd.DataFrame:
    """Shuffle whole feature *groups* (all 100 skill columns together, etc.) and measure how much the
    median absolute % error worsens. Per-column importance would split credit across correlated columns."""
    rng = np.random.default_rng(seed)
    X = model.features(df)
    y = df["salary_mid_usd"].to_numpy()
    m50 = model.models[0.5]
    base = np.median(np.abs(np.exp(m50.predict(X)) - y) / y)
    rows = []
    for name, cols in GROUPS.items():
        cols = [c for c in X.columns if c.startswith(cols)] if isinstance(cols, str) else cols
        deltas = []
        for _ in range(3):
            Xp = X.copy()
            perm = rng.permutation(len(Xp))
            for c in cols:
                Xp[c] = Xp[c].iloc[perm].to_numpy()
                if c in CAT_COLS:
                    Xp[c] = pd.Categorical(Xp[c], categories=model.categories[c])
            deltas.append(np.median(np.abs(np.exp(m50.predict(Xp)) - y) / y) - base)
        rows.append({"feature_group": name, "mdape_increase": float(np.mean(deltas))})
    return pd.DataFrame(rows).sort_values("mdape_increase", ascending=False)
