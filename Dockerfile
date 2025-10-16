FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    libnss3 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 libxkbcommon0 \
    libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libgbm1 libpango-1.0-0 \
    libcairo2 libasound2 \
    libx11-6 libxext6 libxi6 libxtst6 libxrender1 libxss1 libglib2.0-0 \
    fonts-nanum \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

RUN pip install --no-cache-dir "uvicorn[standard]"

# Kaleido Chromium 다운로드
RUN kaleido_get_chrome || true

COPY . .


EXPOSE 8001

CMD ["uvicorn", "app_trader:app", "--host", "0.0.0.0", "--port", "8001", "--log-level", "info"]
