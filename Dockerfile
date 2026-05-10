# ══════════════════════════════════════════════════════════════════════════════
# Stage 1 — builder: install Python deps into a virtual environment
# ══════════════════════════════════════════════════════════════════════════════
FROM python:3.11-slim AS builder

# System deps needed to compile native extensions
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libssl-dev \
    libffi-dev \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build

# Copy only requirements first to leverage Docker layer cache
COPY requirements.txt .

# Create an isolated venv and install all Python dependencies
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

RUN pip install --upgrade pip==24.0 && \
    pip install --no-cache-dir -r requirements.txt

# ══════════════════════════════════════════════════════════════════════════════
# Stage 2 — production: lean runtime image
# ══════════════════════════════════════════════════════════════════════════════
FROM python:3.11-slim AS production

# Install Tesseract OCR + runtime system libraries
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-eng \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender-dev \
    libgomp1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy the pre-built venv from builder stage
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Create a non-root user for security
RUN groupadd --gid 1001 appgroup && \
    useradd --uid 1001 --gid appgroup --shell /bin/bash --create-home appuser

WORKDIR /app

# Copy application source code
COPY --chown=appuser:appgroup . .

# Switch to non-root user
USER appuser

# Expose the application port
EXPOSE 8000

# Default command (overridden by docker-compose per service)
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4", "--loop", "uvloop"]

# ══════════════════════════════════════════════════════════════════════════════
# Stage 3 — development: adds hot-reload and dev tools
# ══════════════════════════════════════════════════════════════════════════════
FROM production AS development

USER root

RUN pip install --no-cache-dir \
    watchfiles==0.21.0 \
    ipython==8.24.0

USER appuser

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
