FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN groupadd --gid 10001 app && useradd --uid 10001 --gid app --no-create-home app

COPY pyproject.toml README.md LICENSE ./
COPY src/ ./src/
COPY examples/fastapi/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir ".[pydantic]" -r requirements.txt

COPY examples/fastapi/app.py ./examples/fastapi/app.py
COPY examples/fastapi/config/ ./examples/fastapi/config/
USER 10001:10001
EXPOSE 8080
HEALTHCHECK --interval=5s --timeout=3s --start-period=10s --retries=5 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=2).close()"]
# Port matches the example container and deployment manifests.
CMD ["uvicorn", "examples.fastapi.app:app", "--host", "0.0.0.0", "--port", "8080"]
