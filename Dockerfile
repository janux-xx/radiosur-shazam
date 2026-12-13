FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt
COPY radiosur_shazam.py .

RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin radiosur \
    && mkdir -p /work /publish \
    && chown -R 10001:10001 /work /publish /app

USER 10001:10001
CMD ["python", "-u", "/app/radiosur_shazam.py"]
