from pathlib import Path

import pandas as pd
import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.svm import LinearSVC
from sklearn.metrics import classification_report, accuracy_score, f1_score
from sklearn.pipeline import make_pipeline
if __package__:
    from .validation import splits
else:
    from validation import splits

ML_DIR = Path(__file__).resolve().parent
DATASET_PATH = ML_DIR / "datasets" / "language_detection.csv"
MODEL_PATH = ML_DIR / "models" / "language_detector.joblib"


def classifier():
    return make_pipeline(TfidfVectorizer(analyzer="char", ngram_range=(2,5), sublinear_tf=True),
                         LinearSVC(random_state=42))


def main():
    raw = pd.read_csv(DATASET_PATH).dropna(subset=['text','label'])
    raw['text'] = raw.text.str.strip().str.lower().str.replace(r'\s+', ' ', regex=True)
    df = raw[raw.text != ''].drop_duplicates(['text','label']).sort_values('text')
    if df.text.duplicated().any():
        raise ValueError("Resolve conflicting language labels before fitting")
    print(f"Language detector: {len(raw)} rows, {len(df)} unique examples")
    x, y = df.text.to_numpy(), df.label.to_numpy()
    pred = y.copy()
    for i, (train, test) in enumerate(splits(x, y, 5), 1):
        model = classifier().fit(x[train], y[train])
        pred[test] = model.predict(x[test])
        print(f"Fold {i} train accuracy {model.score(x[train],y[train]):.3f}, "
              f"validation accuracy {accuracy_score(y[test],pred[test]):.3f}, n={len(test)}")
    print("Out-of-fold metrics across unique messages")
    print(classification_report(y, pred, digits=4, zero_division=0))
    print("Grouped macro F1", round(f1_score(y,pred,average='macro'),4))
    final = classifier().fit(x,y)
    probe = pd.read_csv(ML_DIR / 'datasets' / 'language_probe.csv')
    if set(probe.text.str.lower()) & set(x):
        raise ValueError("Probe text appears in training")
    print(f"Separate hand-written smoke test ({len(probe)} messages, not a production estimate)")
    print(classification_report(probe.label,final.predict(probe.text),digits=4,zero_division=0))
    MODEL_PATH.parent.mkdir(parents=True,exist_ok=True)
    joblib.dump(final,MODEL_PATH)
    print("Full-data language model saved to", MODEL_PATH)


if __name__ == '__main__':
    main()
