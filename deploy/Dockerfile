FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN groupadd --system recall \
 && useradd --system --gid recall --home-dir /opt/recall --shell /usr/sbin/nologin recall

WORKDIR /opt/recall/app

COPY app/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app/recall ./recall

RUN mkdir -p /var/lib/recall/uploads \
 && chown -R recall:recall /opt/recall /var/lib/recall

USER recall

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3)"

CMD ["gunicorn", "-w", "1", "--threads", "8", "-b", "0.0.0.0:8000", "--no-control-socket", "recall:create_app()"]
