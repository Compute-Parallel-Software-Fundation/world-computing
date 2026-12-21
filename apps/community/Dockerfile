FROM python:3.13-slim-bookworm
WORKDIR /srv/ocn
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OCN_SMTP_PORT=587
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.txt
COPY main.py community.py schema.sql ./
COPY portal/ portal/
COPY members/ members/
USER 10001:10001
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=10s --start-period=20s --retries=3 \
  CMD python -c "from urllib.request import Request,urlopen; urlopen(Request('http://127.0.0.1:8080/ready',headers={'Host':'open.compute.org'}),timeout=8).close()"
CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080", "--proxy-headers", "--no-access-log"]
