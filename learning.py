"""Local instance-based classifiers. Only reviewed incoming turns are examples."""
from contextlib import closing
from typing import Literal
from fastapi import Depends, HTTPException
from pydantic import BaseModel
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from ml_model.chat_text import normalize


class Review(BaseModel):
    language: Literal["eng_Latn","hinglish","tanglish","banglish"] | None
    verdict: Literal["scam","legitimate"] | None


def install_learning(app, current_user):
    from layer4_agent.app.memory.sqlite_store import get_connection

    @app.put("/api/v1/learning/{turn_id}")
    def review(turn_id: int, labels: Review, user=Depends(current_user)):
        if user["role"] != "user":
            raise HTTPException(403, "Consumer account required")
        with closing(get_connection()) as db, db:
            result = db.execute("""UPDATE conversation_turns SET reviewed_language=?, verdict=?
              WHERE id=? AND channel='telegram' AND sender='scammer'
              AND session_id LIKE ('tg:' || (SELECT id FROM web_users WHERE username=? AND role='user') || ':%')
              AND (original_text IS NOT NULL OR ? IS NULL)""",
              (labels.language,labels.verdict,turn_id,user["username"],labels.language))
            if not result.rowcount:
                raise HTTPException(404,"No eligible incoming message")
        return labels


def examples(owner_id):
    from layer4_agent.app.memory.sqlite_store import get_connection
    if owner_id is None:
        return []
    with closing(get_connection()) as db:
        return db.execute("""SELECT original_text, message, reviewed_language, verdict
           FROM conversation_turns WHERE channel='telegram' AND sender='scammer'
           AND session_id LIKE ? AND (reviewed_language IS NOT NULL OR verdict IS NOT NULL)
           ORDER BY id DESC LIMIT 500""",(f"tg:{int(owner_id)}:%",)).fetchall()


def nearest(rows, text, field):
    # Refit from the current account's bounded set. Deletions take effect immediately.
    column = 'original_text' if field == 'reviewed_language' else 'message'
    samples = {}
    for row in rows:
        if row[field] and row[column]:
            key = ' '.join(row[column][:1000].casefold().split())
            samples.setdefault(key,set()).add(row[field])
    keys = [k for k,v in samples.items() if len(v)==1]
    query = ' '.join(text[:1000].casefold().split())
    if not keys or len(query)<4:
        return None
    if query in samples:
        return next(iter(samples[query])) if len(samples[query])==1 else None
    if len(query)<14:
        return None
    vectorizer = TfidfVectorizer(analyzer="char",ngram_range=(3,5), sublinear_tf=True)
    vectors = vectorizer.fit_transform(keys+[query])
    scores = (vectors[:-1] @ vectors[-1].T).toarray().ravel()
    threshold = .82 if field=='reviewed_language' else .90
    nearby = {next(iter(samples[key])) for key,score in zip(keys,scores) if score>=threshold}
    return next(iter(nearby)) if len(nearby)==1 else None


def reviewed_score(rows, original):
    """Rebuild from current reviews only. No shared weights or stale deleted examples."""
    labels = {}
    for row in rows:
        if not row["verdict"]:
            continue
        text = normalize((row["original_text"] or row["message"])[:1000])
        if len(text) >= 4:
            labels.setdefault(text, set()).add(row["verdict"])
    query = normalize(original[:1000])
    if len(query) < 4:
        return None
    keys = [key for key, values in labels.items() if len(values) == 1]
    y = [int("scam" in labels[key]) for key in keys]
    if len(query) < 12 or min(y.count(0), y.count(1)) < 3:
        return None

    vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5),
                                 max_features=12000, sublinear_tf=True)
    # Include query-only terms when measuring similarity so a single common
    # word in a long, unrelated message cannot look like a perfect match.
    matrix = vectorizer.fit_transform(keys + [query])
    train, test = matrix[:-1], matrix[-1:]
    similarities = (train @ test.T).toarray().ravel()
    if similarities.max() < .35:
        return None
    model = LogisticRegression(class_weight="balanced", C=5, solver="liblinear", random_state=42)
    model.fit(train, y)
    probability = model.predict_proba(test)[0, 1]
    return float(probability) if abs(probability - .5) >= .1 else None


def rescore(signal, score):
    score = round(float(score), 4)
    return {**signal, 'scam_probability': score, 'is_scam': score >= .5,
            'risk_level': 'HIGH' if score >= .8 else ('MEDIUM' if score >= .5 else 'LOW')}


def adapt(signal, rows, text, original=None):
    if not rows:
        return signal
    original = original or text
    # Conflicting reviews of the same original must never be resolved by a translation.
    key = normalize(original[:1000])
    exact = {r["verdict"] for r in rows if r["verdict"] and
             normalize((r["original_text"] or r["message"])[:1000]) == key}
    if len(key) < 4 or len(exact) > 1:
        return signal
    if exact:
        feedback = float("scam" in exact)
    else:
        verdict = nearest(rows, text, "verdict")
        feedback = float(verdict == "scam") if verdict else reviewed_score(rows, original)
    if feedback is None:
        return signal
    return rescore(signal, .6 * signal["scam_probability"] + .4 * feedback)
