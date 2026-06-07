#!/bin/bash
# Shell script to deploy remote_agent to Vertex AI Agent Engine (Reasoning Engine)

# Fetch the active GCP project ID
PROJECT_ID=$(gcloud config get-value project 2>/dev/null)
REGION="us-central1"
DISPLAY_NAME="ADK BigQuery Remote Agent"

if [ -z "$PROJECT_ID" ]; then
    echo "Error: No active GCP project configured in gcloud CLI."
    echo "Please set your project using: gcloud config set project [YOUR_PROJECT_ID]"
    exit 1
fi

echo "================================================================="
echo " Deploying Remote Agent to Vertex AI Agent Engine"
echo "================================================================="
echo "Project ID:   $PROJECT_ID"
echo "Region:       $REGION"
echo "Display Name: $DISPLAY_NAME"
echo "================================================================="
echo

# Deploy using the ADK CLI tool
# --otel_to_cloud enables OpenTelemetry tracing automatically
uv run adk deploy agent_engine \
    --project="$PROJECT_ID" \
    --region="$REGION" \
    --display_name="$DISPLAY_NAME" \
    --agent_engine_id="4399461032813133824" \
    --otel_to_cloud \
    remote_agent

echo
echo "================================================================="
echo " Deployment Command Setup Complete"
echo "================================================================="
