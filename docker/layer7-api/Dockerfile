FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PYTHONPATH=/app
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends build-essential libgomp1 && rm -rf /var/lib/apt/lists/*
COPY docker/local-requirements.txt .
RUN python -m pip install --upgrade pip && python -m pip install --index-url https://download.pytorch.org/whl/cpu torch && python -m pip install -r local-requirements.txt && python -m spacy download en_core_web_sm
COPY . .
CMD ["python", "docker/local_start.py"]
