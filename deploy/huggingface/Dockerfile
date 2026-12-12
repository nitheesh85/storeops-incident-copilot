# The Space builds straight from the public GitHub repo, so there is one source of truth.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=7860 STOREOPS_DB=/tmp/storeops.db
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates && rm -rf /var/lib/apt/lists/*
WORKDIR /app
RUN git clone --depth 1 https://github.com/nitheesh85/storeops-incident-copilot.git . && pip install --no-cache-dir -r requirements.txt
RUN useradd -m -u 1000 app && chown -R app /app
USER app
EXPOSE 7860
CMD ["gunicorn", "storeops.app:create_app()", "--bind", "0.0.0.0:7860", "--workers", "1", "--threads", "4", "--timeout", "60"]
