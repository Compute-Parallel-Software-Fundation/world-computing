FROM python:3.12-slim
WORKDIR /api
ENV PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY main.py database.py telemetry.py inference.py distribution.py private_tls.py monitoring.py alembic.ini ./
COPY migrations migrations
USER 10001
CMD ["sh","-c","alembic upgrade head && exec uvicorn main:app --host 0.0.0.0 --no-access-log"]
