FROM python:3.12-slim
WORKDIR /app
COPY app.py schema.py index.html ui.js ui.css logo.b64 ./
ENV OVR_HOST=0.0.0.0 OVR_PUBLIC=1 OVR_DB=/data/ovr-demo.sqlite3
RUN mkdir -p /data && base64 -d logo.b64 > logo.png && rm logo.b64
CMD ["python", "app.py"]
