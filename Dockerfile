FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY cepa ./cepa
COPY tools/verify_origin_receipt.py tools/evidence_worker.py tools/channel_voice.py tools/channel_model.mjs ./tools/
COPY tools/study_access.py tools/prepare_database.py ./tools/
COPY tools/discovery/collect.py tools/discovery/reader.py tools/discovery/net.py tools/discovery/identities.py ./tools/discovery/
COPY tools/discovery/east.py tools/discovery/east_markets.py tools/discovery/east_profiles.py tools/discovery/east_registers.py ./tools/discovery/
COPY tools/discovery/gulf.py tools/discovery/gulf_products.py tools/discovery/gulf_variants.py tools/discovery/west.py ./tools/discovery/
COPY tools/discovery/west_profiles.py tools/discovery/west_terms.py tools/discovery/west_factories.py tools/discovery/precision.py tools/discovery/fittings.py ./tools/discovery/
COPY tools/discovery/providers.py tools/discovery/packs.py tools/discovery/emirates.py ./tools/discovery/
COPY submission ./submission

RUN python -m pip check \
    && python -m compileall -q cepa tools \
    && useradd --system --create-home reviewer \
    && install -d -m 0700 -o reviewer /app/results
USER reviewer
ENV PORT=8080 PYTHONDONTWRITEBYTECODE=1 CEPA_OFFLINE_ONLY=1 ORIGINBRIDGE_ALLOW_EXTERNAL_INTAKE=0 ORIGINBRIDGE_DEMO=0
EXPOSE 8080

CMD ["sh", "-c", "uvicorn cepa.web_app:app --host 0.0.0.0 --port ${PORT:-8080} --no-access-log"]
