FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 ATLAS_BIND=0.0.0.0 ATLAS_DATA=/data
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates espeak-ng ffmpeg \
 && rm -rf /var/lib/apt/lists/* && useradd --uid 10001 --create-home atlas && install -d -o atlas -g atlas -m 700 /data
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py feeds.json ./
COPY templates templates
COPY static static
USER atlas
EXPOSE 8787
HEALTHCHECK --interval=30s --timeout=6s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8787/login',timeout=4)"
CMD ["python","app.py"]
