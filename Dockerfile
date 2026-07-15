FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY ai_service ./ai_service
COPY alert_reader ./alert_reader
COPY training ./training
COPY demo ./demo

RUN useradd --create-home --uid 10001 wazuh-ai
USER wazuh-ai

EXPOSE 8000
CMD ["uvicorn", "ai_service.main:app", "--host", "0.0.0.0", "--port", "8000"]
