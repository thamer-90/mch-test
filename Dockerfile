FROM python:3.12-slim
WORKDIR /app
COPY app.py ui.js ui.css logo.b64 ./
RUN base64 -d logo.b64 > logo.png && rm logo.b64
ENV PYTHONUNBUFFERED=1
CMD ["python", "app.py"]
