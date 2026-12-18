import pandas as pd
import joblib

from sklearn.pipeline import Pipeline
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.svm import LinearSVC
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, accuracy_score

df = pd.read_csv("ml_model/datasets/language_detection.csv")
df = df.drop_duplicates()
df = df.dropna()

X_train, X_test, y_train, y_test = train_test_split(
    df["text"],
    df["label"],
    test_size=0.2,
    stratify=df["label"],
    random_state=42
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
        LinearSVC()
    )
])

pipeline.fit(X_train, y_train)

predictions = pipeline.predict(X_test)

print("="*60)
print("Accuracy:", accuracy_score(y_test, predictions))
print("="*60)
print(classification_report(y_test, predictions))

joblib.dump(
    pipeline,
    "ml_model/models/language_detector.joblib"
)

print("Model saved.")