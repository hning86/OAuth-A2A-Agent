import os
import vertexai
from vertexai.preview.reasoning_engines import ReasoningEngine
from google.cloud.aiplatform_v1beta1.types import StreamQueryReasoningEngineRequest
from vertexai.reasoning_engines._utils import yield_parsed_json
import google.auth
import google.auth.transport.requests

def get_real_token():
    credentials, project = google.auth.default()
    auth_request = google.auth.transport.requests.Request()
    credentials.refresh(auth_request)
    return credentials.token

def main():
    vertexai.init(project='ninghai-ccai', location='us-central1')
    
    # Use the newly deployed reasoning engine ID
    engine = ReasoningEngine('projects/840328373082/locations/us-central1/reasoningEngines/4399461032813133824')
    
    # Get a real OAuth token from the active developer credentials
    token = get_real_token()
    
    request = StreamQueryReasoningEngineRequest(
        name=engine.resource_name,
        input={
            "message": "who are you?",
            "user_id": "test-user-123",
            "run_config": {
                "custom_metadata": {
                    "user_oauth_token": token
                }
            }
        },
        class_method="stream_query"
    )

    print("Querying reasoning engine execution client with real token...")
    response = engine.execution_api_client.stream_query_reasoning_engine(request=request)
    for chunk in response:
        for parsed_json in yield_parsed_json(chunk):
            if parsed_json is not None:
                print("CHUNK:", parsed_json)

if __name__ == "__main__":
    main()
