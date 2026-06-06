FROM python:3.13-slim

WORKDIR /app

# Install dependencies
RUN pip install --no-cache-dir \
    "mcp>=1.27.2" \
    "google-cloud-bigquery>=3.41.0" \
    "uvicorn>=0.49.0" \
    "anyio"

# Copy the server code
COPY mcp_server.py .

# Expose port (Cloud Run defaults to 8080)
EXPOSE 8080

# Environment variables
ENV MCP_TRANSPORT=sse
ENV HOST=0.0.0.0
ENV PORT=8080

CMD ["python", "-u", "mcp_server.py"]
