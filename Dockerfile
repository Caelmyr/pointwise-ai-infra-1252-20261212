FROM python:3.11-slim
WORKDIR /app
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1
COPY src /app/src
RUN mkdir -p /data
EXPOSE 24930
CMD ["python3", "-m", "stripfocus", "--db", "/data/inspection.sqlite", "serve", "--host", "0.0.0.0", "--port", "24930"]
