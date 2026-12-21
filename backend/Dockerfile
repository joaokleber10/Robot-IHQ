# API e worker usam a mesma imagem (Python + Chromium do Playwright).
FROM mcr.microsoft.com/playwright/python:v1.66.0-noble

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TZ=America/Fortaleza LANG=pt_BR.UTF-8 LC_ALL=pt_BR.UTF-8 \
    DADOS_DIR=/dados LOGS_DIR=/dados/logs PERFIL_DIR=/dados/perfil_navegador
RUN apt-get update && apt-get install -y --no-install-recommends locales tzdata \
    && sed -i 's/# pt_BR.UTF-8/pt_BR.UTF-8/' /etc/locale.gen && locale-gen \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

# Usuário sem privilégios (a imagem do Playwright já traz o pwuser)
RUN mkdir -p /dados && chown -R pwuser:pwuser /dados
USER pwuser
VOLUME ["/dados"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health')" || exit 1
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'"]
