"""Local instance-based classifiers. Only reviewed incoming turns are examples."""
from contextlib import closing
from typing import Literal
from fastapi import Depends, HTTPException
from pydantic import BaseModel
from sklearn.feature_extraction.text import TfidfVectorizer
from layer4_agent.app.memory.sqlite_store import get_connection


class Review(BaseModel):
    language: Literal["eng_Latn","hinglish","tanglish","banglish"] | None
    verdict: Literal["scam","legitimate"] | None


def install_learning(app, current_user):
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
            key = ' '.join(row[column].casefold().split())
            samples.setdefault(key,set()).add(row[field])
    keys = [k for k,v in samples.items() if len(v)==1]
    query = ' '.join(text.casefold().split())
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


def adapt(signal, rows, text):
    verdict = nearest(rows,text,"verdict")
    if verdict is None:
        return signal
    # Bound the effect of one example. Keep the underlying model score as evidence.
    score = round(.6 * signal['scam_probability'] + .4 * int(verdict=='scam'),4)
    return {**signal,'scam_probability':score, 'is_scam':score>=.5,
            'risk_level':'HIGH' if score>=.8 else ('MEDIUM' if score>=.5 else 'LOW')}
