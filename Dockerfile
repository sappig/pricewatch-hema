FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl && rm -rf /var/lib/apt/lists/* \
    && groupadd -g 100 hema && useradd -u 1000 -g 100 -d /app -M -s /usr/sbin/nologin hema

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
RUN mkdir -p /data && chown -R 1000:100 /app /data
RUN chmod -R 775 /data
USER hema
EXPOSE 3554
HEALTHCHECK --interval=60s --timeout=5s --start-period=15s --retries=3 CMD curl -fsS http://127.0.0.1:3554/health || exit 1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "3554", "--proxy-headers"]
