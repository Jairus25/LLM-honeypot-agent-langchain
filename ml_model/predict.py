"""
predict.py
----------
Unified inference interface for the Honey-Pot scam detection system.

Combines:
  1. ScamDetector     — is this message a scam?
  2. SentimentAnalyzer — what manipulation strategy is being used?

Usage (CLI)
-----------
  python predict.py "Congratulations! You've won $1,000,000!"
  python predict.py --file messages.txt
  python predict.py --interactive
"""

from __future__ import annotations

import argparse
import os
import sys

# Ensure both package-level and direct folder execution work reliably
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PARENT_DIR = os.path.abspath(os.path.join(CURRENT_DIR, ".."))
for path in (PARENT_DIR, CURRENT_DIR):
    if path not in sys.path:
        sys.path.insert(0, path)

try:
    from ml_model.nlp.sentiment_analyzer import SentimentAnalyzer
except ModuleNotFoundError:
    from nlp.sentiment_analyzer import SentimentAnalyzer


# ─────────────────────────────────────────────────────────────────────────────
# Load models
# ─────────────────────────────────────────────────────────────────────────────

def _load_detector():
    """Lazy-load ScamDetector to avoid circular imports during package init."""
    try:
        from ml_model.models.scam_detector import ScamDetector
    except ModuleNotFoundError:
        from models.scam_detector import ScamDetector

    model_path = os.path.join(CURRENT_DIR, "models", "scam_detector.joblib")
    if not os.path.exists(model_path):
        raise FileNotFoundError(
            f"Trained model not found at: {model_path}\n"
            "Run: python train.py --eval to train and save the model first."
        )
    return ScamDetector.load(model_path)


_detector = None
_analyzer = SentimentAnalyzer()


def _get_detector():
    global _detector
    if _detector is None:
        _detector = _load_detector()
    return _detector


# ─────────────────────────────────────────────────────────────────────────────
# Core inference
# ─────────────────────────────────────────────────────────────────────────────

RISK_ICONS = {"HIGH": "🔴", "MEDIUM": "🟠", "LOW": "🟢"}
VERDICT_ICONS = {"Scam": "⚠️  SCAM", "Legitimate": "✅  LEGITIMATE"}


def analyze_message(text: str) -> dict:
    """
    Run full scam + sentiment analysis on a message.
    """
    detector = _get_detector()
    det_result = detector.predict(text)
    sent_result = _analyzer.analyze(text)

    return {
        "text":                  text,
        # Detection
        "label":                 det_result.get("label", "Legitimate"),
        "is_scam":               det_result.get("is_scam", False),
        "confidence":            det_result.get("confidence", 0.0),
        "risk_level":            det_result.get("risk_level", "LOW"),
        "tfidf_top_tokens":      det_result.get("tfidf_top_tokens", []),
        # Sentiment
        "sentiment_label":       sent_result.get("label", "neutral"),
        "sentiment_description": sent_result.get("description", ""),
        "sentiment_scores":      sent_result.get("scores", {}),
        "is_scam_sentiment":     sent_result.get("is_scam_sentiment", False),
        "textblob_polarity":     sent_result.get("textblob_polarity", 0.0),
        "textblob_subjectivity": sent_result.get("textblob_subjectivity", 0.0),
        "urgent_keywords":       sent_result.get("urgent_keywords", []),
        "greed_keywords":        sent_result.get("greed_keywords", []),
        "trust_keywords":        sent_result.get("trust_keywords", []),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Pretty-print
# ─────────────────────────────────────────────────────────────────────────────

def pretty_print(result: dict) -> None:
    width = 62
    border = "═" * width
    print(f"\n╔{border}╗")
    print(f"║{'  SCAM DETECTION & SENTIMENT REPORT':^{width}}║")
    print(f"╠{border}╣")

    icon = RISK_ICONS.get(result["risk_level"], "")
    verdict = VERDICT_ICONS.get(result["label"], result["label"])
    risk = result["risk_level"]

    def row(label: str, value: str) -> None:
        line = f"  {label:<20} {value}"
        print(f"║{line:<{width}}║")

    row("Verdict", f"{icon}  {verdict}  [{risk} RISK]")
    row("Confidence", f"{result['confidence']:.4f}")
    row("Sentiment", result["sentiment_label"].upper())
    row("Description", result["sentiment_description"])

    if result["tfidf_top_tokens"]:
        row("Top tokens", ", ".join(result["tfidf_top_tokens"]))

    kws: list[str] = []
    kws += [f"[U] {k}" for k in result["urgent_keywords"][:3]]
    kws += [f"[G] {k}" for k in result["greed_keywords"][:3]]
    kws += [f"[T] {k}" for k in result["trust_keywords"][:3]]
    if kws:
        row("Keywords", "  ".join(kws))

    row("Polarity", f"{result['textblob_polarity']:+.3f} | Subjectivity: {result['textblob_subjectivity']:.3f}")
    print(f"╚{border}╝")


# ─────────────────────────────────────────────────────────────────────────────
# CLI Entry point
# ─────────────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Analyse a message for scam and emotional manipulation"
    )
    parser.add_argument("message", nargs="?", help="Message text to analyse")
    parser.add_argument("--file", type=str, help="Path to text file with one message per line")
    parser.add_argument("--interactive", action="store_true", help="Interactive mode (type messages)")
    args = parser.parse_args()

    # Validate that at least one mode is selected
    if not args.message and not args.file and not args.interactive:
        parser.print_help()
        sys.exit(1)

    if args.message:
        result = analyze_message(args.message)
        pretty_print(result)

    elif args.file:
        if not os.path.exists(args.file):
            print(f"Error: File not found -> {args.file}", file=sys.stderr)
            sys.exit(1)

        with open(args.file, encoding="utf-8") as f:
            lines = [l.strip() for l in f if l.strip()]

        for line in lines:
            result = analyze_message(line)
            pretty_print(result)

    elif args.interactive:
        print("=" * 60)
        print("  Scam Detector — Interactive Mode")
        print("  Type a message and press Enter. Type 'quit' to exit.")
        print("=" * 60)
        while True:
            try:
                text = input("\n> ").strip()
            except (KeyboardInterrupt, EOFError):
                break
            if text.lower() in ("quit", "exit", "q"):
                break
            if not text:
                continue
            result = analyze_message(text)
            pretty_print(result)


if __name__ == "__main__":
    main()