#!/usr/bin/env bash
set -euo pipefail

echo "[init-models] Training scam detector..."
python ml_model/train.py --eval --cv 5

echo "[init-models] Training language detector..."
python ml_model/train_language_detector.py

echo "[init-models] Done. Models written to ml_model/models/"
