FROM python:3.12-alpine

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    WEBUNTIS_ICS_CONFIG=/config/config.yaml

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
    && adduser -D -u 10001 app

COPY app ./app

USER app

EXPOSE 8080

CMD ["python", "-m", "app"]
