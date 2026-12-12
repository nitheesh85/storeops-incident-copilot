FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=7860 STOREOPS_DB=/tmp/storeops.db
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd -m -u 1000 app && chown -R app /app
USER app
EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:7860/health')" || exit 1
# One worker: the demo keeps its data in one SQLite file. Threads give concurrency.
CMD ["gunicorn", "storeops.app:create_app()", "--bind", "0.0.0.0:7860", "--workers", "1", "--threads", "4", "--timeout", "60"]
