import os
import google.auth
import google.auth.transport.requests
import vertexai
from google.cloud.aiplatform_v1beta1.types import StreamQueryReasoningEngineRequest
from google.cloud import aiplatform
from vertexai.preview.reasoning_engines import ReasoningEngine
from vertexai.reasoning_engines._utils import yield_parsed_json

def get_real_token():
    credentials, project = google.auth.default()
    auth_request = google.auth.transport.requests.Request()
    credentials.refresh(auth_request)
    return credentials.token

def main():
    os.environ["GOOGLE_CLOUD_PROJECT"] = "ninghai-ccai"
    os.environ["GOOGLE_GENAI_USE_VERTEXAI"] = "true"
    vertexai.init(project='ninghai-ccai', location='us-central1')
    
    # Use the newly deployed Router Reasoning Engine ID
    engine = ReasoningEngine('projects/840328373082/locations/us-central1/reasoningEngines/7137649606254395392')
    
    # Get a real user OAuth token
    token = get_real_token()
    
    print(f"Propagating OAuth Token: {token[:15]}...")
    print("Sending query to deployed Router Agent...")
    
    # Request using the streaming query endpoint
    stream_request = StreamQueryReasoningEngineRequest(
        name=engine.resource_name,
        input={
            "message": "Find the 3 most popular names in Wisconsin",
            "user_id": "user_123",
            "run_config": {
                "custom_metadata": {
                    "user_oauth_token": token
                }
            }
        },
        class_method="stream_query"
    )
    
    response = engine.execution_api_client.stream_query_reasoning_engine(request=stream_request)
    
    print("\n--- Deployed Router Agent Event Stream Response ---")
    for chunk in response:
        for parsed_json in yield_parsed_json(chunk):
            if parsed_json is not None:
                content_dict = parsed_json.get("content", {})
                if content_dict and "parts" in content_dict:
                    for part in content_dict["parts"]:
                        if "text" in part:
                            print(part["text"], end="")
    print()

if __name__ == "__main__":
    main()
