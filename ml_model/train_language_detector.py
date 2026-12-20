from pathlib import Path

import pandas as pd
import joblib

from sklearn.pipeline import Pipeline
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.svm import LinearSVC
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, accuracy_score

ML_DIR = Path(__file__).resolve().parent
DATASET_PATH = ML_DIR / "datasets" / "language_detection.csv"
MODEL_PATH = ML_DIR / "models" / "language_detector.joblib"
RANDOM_STATE = 42

df = pd.read_csv(DATASET_PATH)
df = df.drop_duplicates()
df = df.dropna()

X_train, X_test, y_train, y_test = train_test_split(
    df["text"],
    df["label"],
    test_size=0.2,
    stratify=df["label"],
    random_state=RANDOM_STATE
)

pipeline = Pipeline([
    (
        "tfidf",
        TfidfVectorizer(
            analyzer="char",
            ngram_range=(2,5),
            lowercase=True
        )
    ),
    (
        "classifier",
        LinearSVC(random_state=RANDOM_STATE)
    )
])

pipeline.fit(X_train, y_train)

predictions = pipeline.predict(X_test)

print("="*60)
print("Accuracy:", accuracy_score(y_test, predictions))
print("="*60)
print(classification_report(y_test, predictions))

MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
joblib.dump(pipeline, MODEL_PATH)

print(f"Model saved to {MODEL_PATH}")