FROM python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OVR_HOST=0.0.0.0 OVR_PUBLIC=1 OVR_DB=/data/ovr.sqlite3
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && groupadd -g 10001 ovr && useradd -M -u 10001 -g ovr ovr && install -d -o ovr -g ovr -m 700 /data
COPY *.py index.html ui.js ui.css logo.b64 ./
RUN base64 -d logo.b64 > logo.png && rm logo.b64
USER 10001:10001
VOLUME ["/data"]
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import http.client,os; c=http.client.HTTPConnection('127.0.0.1',int(os.getenv('PORT',os.getenv('OVR_PORT','8765'))),timeout=3); c.request('GET','/healthz'); raise SystemExit(c.getresponse().status!=200)"
CMD ["python","app.py"]
