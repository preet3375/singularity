FROM python:3.11-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY horizon.yaml ./
COPY strategy/main.py strategy/
COPY backtester/main.py backtester/
COPY exchange/*.py exchange/
COPY bots/main.py bots/
