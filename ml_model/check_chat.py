"""Run with python -m ml_model.check_chat after training the models."""
from pathlib import Path
import pandas as pd
from sklearn.metrics import classification_report
from ml_model.chat_text import normalize
from ml_model.data.sample_dataset import build_dataset
from ml_model.models.scam_detector import ScamDetector


def main():
    probe = pd.read_csv(Path(__file__).parent / "datasets" / "chat_probe.csv")
    if set(map(normalize, probe.text)) & set(map(normalize, build_dataset().text)):
        raise ValueError("Chat probe overlaps the built-in training examples")
    detector = ScamDetector.load()
    scores = detector.classifier.predict_proba(detector._build_features(probe.text.tolist()))[:, 1]
    probe["score"] = scores.round(4)
    probe["prediction"] = (scores >= detector.threshold).astype(int)
    print("Development examples only. The reply policy uses separate thresholds.")
    for style, rows in probe.groupby("style"):
        print(style, (rows.label == rows.prediction).sum(), "correct out of", len(rows))
    print(classification_report(probe.label, probe.prediction, target_names=["Legitimate", "Scam"]))
    print("Misclassifications", probe[probe.label != probe.prediction].to_string(index=False))


if __name__ == "__main__":
    main()
