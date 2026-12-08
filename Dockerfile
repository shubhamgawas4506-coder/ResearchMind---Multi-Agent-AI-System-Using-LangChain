FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    RESEARCH_LIVE_ENABLED=0 \
    PORT=10000

WORKDIR /app

RUN groupadd --system researchmind \
    && useradd --system --gid researchmind \
    --create-home researchmind

COPY requirements-api.txt .

RUN python -m pip install --upgrade pip \
    && python -m pip install -r requirements-api.txt

COPY researchmind ./researchmind
COPY web ./web

RUN mkdir -p /app/data \
    && chown -R researchmind:researchmind /app

USER researchmind

EXPOSE 10000

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s \
    CMD python -c "import os,urllib.request; from urllib.parse import urlsplit; host=urlsplit(os.getenv('RESEARCH_PUBLIC_ORIGIN','')).netloc or 'localhost'; urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:'+os.getenv('PORT','10000')+'/api/health',headers={'Host':host}),timeout=4)"

CMD ["sh", "-c", "exec python -m uvicorn researchmind.api.main:app --host 0.0.0.0 --port ${PORT:-10000} --workers 1 --no-proxy-headers"]
