#!/bin/bash
# Exit immediately if a command exits with a non-zero status
set -e

# Configuration
SERVICE_NAME="mcp-bigquery-server"
REGION="us-central1"

# Move to the script's directory to ensure we only build the mcp_server folder files
cd "$(dirname "$0")"

# Verify gcloud is installed
if ! command -v gcloud &> /dev/null; then
    echo "Error: gcloud CLI is not installed. Please install it first: https://cloud.google.com/sdk/docs/install"
    exit 1
fi

# Fetch the active GCP project ID
PROJECT_ID=$(gcloud config get-value project 2>/dev/null)

if [ -z "$PROJECT_ID" ]; then
    echo "Error: No active GCP project configured in gcloud CLI."
    echo "Please set your project using: gcloud config set project [YOUR_PROJECT_ID]"
    exit 1
fi

echo "================================================================="
echo " Deploying FastMCP BigQuery Server to GCP Cloud Run"
echo "================================================================="
echo "Project ID:   $PROJECT_ID"
echo "Service Name: $SERVICE_NAME"
echo "Region:       $REGION"
echo "================================================================="
echo

# Deploy using Cloud Build and Cloud Run source deploy
gcloud run deploy "$SERVICE_NAME" \
    --source . \
    --region "$REGION" \
    --platform managed \
    --allow-unauthenticated \
    --set-env-vars="MCP_TRANSPORT=sse,HOST=0.0.0.0"

echo
echo "================================================================="
echo " Deployment Successful!"
echo "================================================================="
