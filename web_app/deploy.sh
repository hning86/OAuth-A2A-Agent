#!/bin/bash
# Shell script to deploy the Web Client to Google Cloud Run

# Fetch the active GCP project ID
PROJECT_ID=$(gcloud config get-value project 2>/dev/null)
REGION="us-central1"
SERVICE_NAME="adk-oauth-web-client"
IMAGE_TAG="us-central1-docker.pkg.dev/$PROJECT_ID/cloud-run-source-deploy/$SERVICE_NAME:latest"

if [ -z "$PROJECT_ID" ]; then
    echo "Error: No active GCP project configured in gcloud CLI."
    echo "Please set your project using: gcloud config set project [YOUR_PROJECT_ID]"
    exit 1
fi

echo "================================================================="
echo " Deploying Web Client to Google Cloud Run"
echo "================================================================="
echo "Project ID:   $PROJECT_ID"
echo "Region:       $REGION"
echo "Service Name: $SERVICE_NAME"
echo "Image Tag:    $IMAGE_TAG"
echo "================================================================="
echo

# 1. Build the container image using Google Cloud Build
echo "Step 1: Building container image in GCP..."
gcloud builds submit --tag "$IMAGE_TAG" --project="$PROJECT_ID" .

if [ $? -ne 0 ]; then
    echo "Error: Cloud Build failed."
    exit 1
fi

# 2. Deploy the container to Google Cloud Run
echo "Step 2: Deploying container to Cloud Run..."
gcloud run deploy "$SERVICE_NAME" \
    --image="$IMAGE_TAG" \
    --platform=managed \
    --region="$REGION" \
    --allow-unauthenticated \
    --set-env-vars="GOOGLE_GENAI_USE_VERTEXAI=TRUE,GOOGLE_CLOUD_PROJECT=$PROJECT_ID,GOOGLE_CLOUD_LOCATION=$REGION,GOOGLE_API_USE_CLIENT_CERTIFICATE=false" \
    --project="$PROJECT_ID"

echo
echo "================================================================="
echo " Deployment Complete!"
echo "================================================================="
