"""
sentiment_analyzer.py
---------------------
Determines the *emotional strategy* (sentiment category) a scammer is using.
"""

from __future__ import annotations

import os
import sys
from typing import Any

import spacy
from textblob import TextBlob

# ── Dynamic Import Setup ──────────────────────────────────────────────────────
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
ML_MODEL_DIR = os.path.abspath(os.path.join(CURRENT_DIR, ".."))
ROOT_DIR = os.path.abspath(os.path.join(ML_MODEL_DIR, ".."))

for p in (ROOT_DIR, ML_MODEL_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

try:
    from ml_model.nlp.preprocessor import (
        NLP,
        URGENCY_WORDS,
        GREED_WORDS,
        TRUST_WORDS,
    )
except ModuleNotFoundError:
    try:
        from .preprocessor import (
            NLP,
            URGENCY_WORDS,
            GREED_WORDS,
            TRUST_WORDS,
        )
    except (ImportError, ValueError):
        from preprocessor import (
            NLP,
            URGENCY_WORDS,
            GREED_WORDS,
            TRUST_WORDS,
        )

# ─────────────────────────────────────────────────────────────────────────────
# Sentiment categories
# ─────────────────────────────────────────────────────────────────────────────
SENTIMENTS = ["urgent", "greedy", "friendly", "neutral"]

SENTIMENT_DESCRIPTIONS = {
    "urgent":   "High-pressure / fear-driven language",
    "greedy":   "Financial lure / prize bait",
    "friendly": "False trust-building / rapport",
    "neutral":  "No strong emotional manipulation",
}


def _lexicon_scores(tokens: list[str]) -> dict[str, float]:
    lower = set(tokens)
    urgency_hits = len(lower & URGENCY_WORDS)
    greed_hits   = len(lower & GREED_WORDS)
    trust_hits   = len(lower & TRUST_WORDS)
    total        = max(urgency_hits + greed_hits + trust_hits, 1)

    return {
        "urgent":   urgency_hits / total,
        "greedy":   greed_hits   / total,
        "friendly": trust_hits   / total,
        "neutral":  0.0,
    }


def _structural_scores(doc: spacy.tokens.Doc) -> dict[str, float]:
    scores: dict[str, float] = {"urgent": 0.0, "greedy": 0.0, "friendly": 0.0, "neutral": 0.0}

    ent_labels = {ent.label_ for ent in doc.ents}
    n_sents    = max(len(list(doc.sents)), 1)

    imperative_count = 0
    short_sent_count = 0
    for sent in doc.sents:
        if len(list(sent)) <= 5:
            short_sent_count += 1
        for token in sent:
            if token.dep_ == "ROOT" and token.pos_ == "VERB":
                has_subject = any(child.dep_ in ("nsubj", "nsubjpass") for child in token.children)
                if not has_subject:
                    imperative_count += 1

    scores["urgent"] += (imperative_count / n_sents) * 0.5
    scores["urgent"] += (short_sent_count / n_sents) * 0.3

    if "MONEY" in ent_labels:
        scores["greedy"] += 0.5
    if "CARDINAL" in ent_labels:
        scores["greedy"] += 0.3
    if "PERCENT" in ent_labels:
        scores["greedy"] += 0.2

    first_person  = {"i", "we", "me", "my", "our", "us", "myself"}
    second_person = {"you", "your", "yourself", "you'd", "you'll", "you've"}
    lower_tokens  = [t.lower_ for t in doc]
    fp_count = sum(1 for t in lower_tokens if t in first_person)
    sp_count = sum(1 for t in lower_tokens if t in second_person)
    n_tok    = max(len(lower_tokens), 1)
    scores["friendly"] += min(fp_count / n_tok, 0.3)
    scores["friendly"] += min(sp_count / n_tok, 0.2)

    return scores


def _textblob_scores(text: str) -> dict[str, float]:
    blob         = TextBlob(text)
    polarity     = blob.sentiment.polarity
    subjectivity = blob.sentiment.subjectivity

    scores: dict[str, float] = {"urgent": 0.0, "greedy": 0.0, "friendly": 0.0, "neutral": 0.0}

    if polarity < -0.2:
        scores["urgent"]   = min(abs(polarity), 1.0) * 0.4
    if polarity > 0.3:
        scores["greedy"]   = min(polarity, 1.0) * 0.4
    if subjectivity > 0.5:
        scores["friendly"] = (subjectivity - 0.5) * 0.4

    return scores


class SentimentAnalyzer:
    WEIGHTS = {
        "lexicon":    0.50,
        "structural": 0.35,
        "textblob":   0.15,
    }

    def analyze(self, text: str) -> dict[str, Any]:
        doc    = NLP(text)
        tokens = [t.lower_ for t in doc if t.is_alpha]

        lex_s  = _lexicon_scores(tokens)
        str_s  = _structural_scores(doc)
        tb_s   = _textblob_scores(text)
        blob   = TextBlob(text)

        blended: dict[str, float] = {}
        for cat in SENTIMENTS:
            blended[cat] = (
                self.WEIGHTS["lexicon"]    * lex_s.get(cat, 0)
                + self.WEIGHTS["structural"] * str_s.get(cat, 0)
                + self.WEIGHTS["textblob"]   * tb_s.get(cat, 0)
            )

        max_score = max(blended.values())
        if max_score < 0.05:
            label = "neutral"
        else:
            label = max(blended, key=blended.__getitem__)

        lower_set  = set(tokens)
        urgent_kws = sorted(lower_set & URGENCY_WORDS)
        greed_kws  = sorted(lower_set & GREED_WORDS)
        trust_kws  = sorted(lower_set & TRUST_WORDS)

        return {
            "label":                 label,
            "description":           SENTIMENT_DESCRIPTIONS[label],
            "confidence":            round(blended.get(label, 0.0), 4),
            "scores":                {k: round(v, 4) for k, v in blended.items()},
            "is_scam_sentiment":     label != "neutral",
            "textblob_polarity":     round(blob.sentiment.polarity, 4),
            "textblob_subjectivity": round(blob.sentiment.subjectivity, 4),
            "urgent_keywords":       urgent_kws,
            "greed_keywords":        greed_kws,
            "trust_keywords":        trust_kws,
        }