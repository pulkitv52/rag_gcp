FROM python:3.11-slim

# Install system dependencies needed for compiling packages (if any) and curl for health check
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install dependencies (Uvicorn + FastAPI + Core Data Science & ML packages)
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir \
    fastapi \
    uvicorn \
    pydantic \
    pandas \
    numpy \
    scikit-learn \
    scipy \
    matplotlib \
    seaborn \
    openpyxl \
    pillow \
    opencv-python-headless

# Copy source code
COPY app/ ./app/

# Expose port 8080 by default (Cloud Run's default)
ENV PORT=8080
EXPOSE 8080

# Run FastAPI app using shell mode to evaluate the dynamic $PORT environment variable
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]

