"""
scam_detector.py
----------------
Binary scam / legitimate classifier.
"""

from __future__ import annotations

import io
import os
import sys
import warnings
from typing import Any

if sys.stdout.encoding and sys.stdout.encoding.lower() != 'utf-8':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

import joblib
import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix, hstack
from sklearn.ensemble import RandomForestClassifier, VotingClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    classification_report,
    confusion_matrix,
    f1_score,
    roc_auc_score,
)

from sklearn.preprocessing import StandardScaler
from sklearn.svm import LinearSVC
from sklearn.calibration import CalibratedClassifierCV

# ── Dynamic Path Setup ────────────────────────────────────────────────────────
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
ML_MODEL_DIR = os.path.abspath(os.path.join(CURRENT_DIR, ".."))
ROOT_DIR = os.path.abspath(os.path.join(ML_MODEL_DIR, ".."))

for p in (ROOT_DIR, ML_MODEL_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

try:
    from ml_model.nlp.preprocessor import FeatureExtractor
except ModuleNotFoundError:
    try:
        from ..nlp.preprocessor import FeatureExtractor
    except (ImportError, ValueError):
        from nlp.preprocessor import FeatureExtractor

from ml_model.chat_text import normalize
from decision_gate.scoring import direct_secret_request

warnings.filterwarnings("ignore")

MODEL_DIR = os.path.join(ML_MODEL_DIR, "models")
MODEL_PATH = os.path.join(MODEL_DIR, "scam_detector.joblib")


class ScamDetector:
    def __init__(self, threshold: float = 0.50):
        self.threshold = threshold
        self.tfidf = TfidfVectorizer(
            ngram_range=(1, 2),
            max_features=5_000,
            sublinear_tf=True,
            min_df=1,
        )
        self.chars = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5),
                                     sublinear_tf=True, max_features=25000)
        self.extractor = FeatureExtractor()
        self.scaler = StandardScaler()

        lr = LogisticRegression(C=3.0, max_iter=1000, class_weight="balanced", solver="liblinear", random_state=42)
        rf = RandomForestClassifier(n_estimators=200, max_depth=10, class_weight="balanced",
                                    random_state=42, n_jobs=-1)
        svm = LinearSVC(random_state=42, C=0.5, class_weight="balanced", max_iter=2000)
        svm_cal = CalibratedClassifierCV(svm, cv=3, method="sigmoid")

        self.classifier = VotingClassifier(
            estimators=[("lr", lr), ("rf", rf), ("svm", svm_cal)],
            voting="soft",
            weights=[0.45, 0.15, 0.40],
        )
        self._is_fitted = False

    def _build_features(self, texts: list[str], fit: bool = False) -> csr_matrix:
        # Preserve negations, informal spellings and code-switches lost by English lemmatization.
        words = [normalize(t) for t in texts]
        tfidf_mat = self.tfidf.fit_transform(words) if fit else self.tfidf.transform(words)
        chars = self.chars.fit_transform(words) if fit else self.chars.transform(words)
        eng_mat = self.extractor.batch_extract(texts)
        eng_mat = self.scaler.fit_transform(eng_mat) if fit else self.scaler.transform(eng_mat)

        # A learned feature distinguishes a request from a mere mention of a PIN.
        requests = np.array([[float(direct_secret_request(t))] for t in texts])
        return hstack([tfidf_mat, chars * 1.6, np.clip(eng_mat, -3, 3) * .18, requests],
                      format="csr")

    def fit(self, texts: list[str], labels: list[int]) -> "ScamDetector":
        print("[ScamDetector] Building feature matrix …")
        X = self._build_features(texts, fit=True)
        y = np.array(labels)
        print(f"[ScamDetector] Feature matrix shape: {X.shape}")
        print("[ScamDetector] Training ensemble classifier …")
        self.classifier.fit(X, y)
        self._is_fitted = True
        print("[ScamDetector] Training complete. OK")
        return self

    def evaluate(self, texts: list[str], labels: list[int]) -> dict[str, Any]:
        if not self._is_fitted:
            raise RuntimeError("Model is not fitted yet. Call fit() first.")
        X = self._build_features(texts, fit=False)
        y = np.array(labels)
        y_pred_proba = self.classifier.predict_proba(X)[:, 1]
        y_pred = (y_pred_proba >= self.threshold).astype(int)

        return {
            "classification_report": classification_report(y, y_pred, target_names=["Legitimate", "Scam"], output_dict=True),
            "confusion_matrix": confusion_matrix(y, y_pred).tolist(),
            "roc_auc": round(roc_auc_score(y, y_pred_proba), 4),
            "f1_macro": round(f1_score(y, y_pred, average="macro"), 4),
        }

    def cross_validate(self, texts: list[str], labels: list[int], cv: int = 5) -> dict[str, Any]:
        print(f"[ScamDetector] Running {cv}-fold cross-validation …")
        from ml_model.validation import splits
        scores = []
        for train, test in splits(texts, labels, cv, normalizer=normalize):
            local = ScamDetector(threshold=self.threshold)
            local.fit([texts[i] for i in train], [labels[i] for i in train])
            metrics = local.evaluate([texts[i] for i in test], [labels[i] for i in test])
            scores.append(metrics["f1_macro"])
        scores = np.array(scores)
        return {
            "mean_f1_macro": round(scores.mean(), 4),
            "std_f1_macro": round(scores.std(), 4),
            "fold_scores": scores.tolist(),
        }

    def predict(self, text: str) -> dict[str, Any]:
        if not self._is_fitted:
            raise RuntimeError("Model is not fitted yet. Call fit() first.")
        X = self._build_features([text], fit=False)
        proba = self.classifier.predict_proba(X)[0, 1]
        label = "Scam" if proba >= self.threshold else "Legitimate"
        risk = "HIGH" if proba >= 0.8 else ("MEDIUM" if proba >= 0.5 else "LOW")
        top_tokens = self._top_tfidf_tokens(normalize(text), n=5)

        return {
            "label": label,
            "confidence": round(float(proba), 4),
            "is_scam": label == "Scam",
            "risk_level": risk,
            "tfidf_top_tokens": top_tokens,
        }

    def _top_tfidf_tokens(self, normalized: str, n: int = 5) -> list[str]:
        tfidf_vec = self.tfidf.transform([normalized])
        feature_names = np.array(self.tfidf.get_feature_names_out())
        row = tfidf_vec.toarray()[0]
        top_idx = row.argsort()[-n:][::-1]
        return feature_names[top_idx[row[top_idx] > 0]].tolist()

    def save(self, path: str = MODEL_PATH) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        joblib.dump(self, path)
        print(f"[ScamDetector] Model saved -> {path}")

    @classmethod
    def load(cls, path: str = MODEL_PATH) -> "ScamDetector":
        if not os.path.exists(path):
            raise FileNotFoundError(f"No saved model at {path}")
        obj = joblib.load(path)
        print(f"[ScamDetector] Model loaded <- {path}")
        return obj