"""
ml_model/__init__.py
--------------------
Exposes the public API of the ml_model package.
"""

from .models.scam_detector import ScamDetector
from .nlp.sentiment_analyzer import SentimentAnalyzer

def analyze_message(*args, **kwargs):
    from .predict import analyze_message as _analyze_message
    return _analyze_message(*args, **kwargs)

__all__ = ["ScamDetector", "SentimentAnalyzer", "analyze_message"]