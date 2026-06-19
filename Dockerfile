FROM python:3.13-slim

# System deps: ffmpeg + curl for yt-dlp + git for tracklistify install
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    curl \
    git \
    && rm -rf /var/lib/apt/lists/*

# yt-dlp binary
RUN curl -sSL https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp \
    -o /usr/local/bin/yt-dlp && chmod a+rx /usr/local/bin/yt-dlp

WORKDIR /app

# Python dependencies first (better layer caching)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# tracklistify from GitHub
RUN pip install --no-cache-dir "git+https://github.com/betmoar/tracklistify.git"

# App source
COPY app/ ./app/
COPY static/ ./static/
COPY run.py .

# Persistent directories (mounted as volumes)
RUN mkdir -p data downloads

EXPOSE 8000

CMD ["python", "run.py"]
