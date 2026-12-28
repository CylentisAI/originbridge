FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY cepa ./cepa
COPY tools/verify_origin_receipt.py ./tools/verify_origin_receipt.py
COPY submission ./submission

RUN useradd --system --create-home reviewer && mkdir -p /app/results && chown reviewer /app/results
USER reviewer
ENV PORT=8080 PYTHONDONTWRITEBYTECODE=1 CEPA_OFFLINE_ONLY=1
EXPOSE 8080

CMD ["sh", "-c", "uvicorn cepa.web_app:app --host 0.0.0.0 --port ${PORT:-8080} --no-access-log"]
