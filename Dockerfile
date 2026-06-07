# Use official lightweight Python image supporting 3.13
FROM python:3.13-slim

# Set working directory inside container
WORKDIR /app

# Install system dependencies if any
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Copy packaging configuration files
COPY pyproject.toml /app/
COPY README.md /app/

# Install dependencies in-place
RUN pip install --no-cache-dir .

# Copy source folders
COPY router_agent/ /app/router_agent/
COPY web_app/ /app/web_app/
COPY client_app/client_secrets.json /app/client_app/client_secrets.json

# Expose port 8080 (Cloud Run port)
EXPOSE 8080

# Run FastAPI app with Uvicorn
CMD ["uvicorn", "web_app.main:app", "--host", "0.0.0.0", "--port", "8080"]
