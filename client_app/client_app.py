import asyncio
import os
import sys
import contextvars
from google.oauth2.credentials import Credentials
from google.genai import types
from google.adk.runners import InMemoryRunner, RunConfig

# Allow importing router_agent from sibling directory
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from router_agent.router_agent import router_agent

# OAuth Browser flow helper
def get_oauth_token_via_browser():
    """Triggers the browser OAuth flow."""
    client_secrets_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'client_secrets.json')
    
    if not os.path.exists(client_secrets_path):
        raise FileNotFoundError(
            f"Please download your client_secrets.json file from the GCP Console "
            f"and place it at: {os.path.abspath(client_secrets_path)}"
        )
        
    from google_auth_oauthlib.flow import InstalledAppFlow
    print("\n--- [OAuth] Initiating Browser Consent Flow ---")
    print(f"Reading secrets from: {os.path.abspath(client_secrets_path)}")
    flow = InstalledAppFlow.from_client_secrets_file(
        client_secrets_path,
        scopes=['https://www.googleapis.com/auth/bigquery']
    )
    credentials = flow.run_local_server(
        host='localhost',
        bind_addr='127.0.0.1',
        port=8080,
        authorization_prompt_message="[OAuth Flow] Please authorize here: {url}",
        success_message="Authorization completed. You can close this browser tab.",
        prompt='consent'
    )
    return credentials.token

async def main():
    print("=====================================================================")
    print("Starting Multi-Agent End-to-End OAuth Token Propagation Simulation")
    print("=====================================================================")
    
    # 1. Fetch dynamic user token via interactive OAuth Consent screen
    try:
        user_oauth_token = get_oauth_token_via_browser()
        print(f"[OAuth] Successfully acquired access token: {user_oauth_token[:15]}...")
    except Exception as e:
        import traceback
        print(f"[OAuth] Failed to acquire token: {e}")
        traceback.print_exc()
        return

    # 2. Load environment variables from .env file
    from dotenv import load_dotenv
    load_dotenv()


    # 3. Setup client pointing to the deployed router reasoning engine ID
    import vertexai
    from vertexai.preview.reasoning_engines import ReasoningEngine
    from google.cloud.aiplatform_v1beta1.types import StreamQueryReasoningEngineRequest
    from vertexai.reasoning_engines._utils import yield_parsed_json
    from fastapi.concurrency import run_in_threadpool

    project_id = os.getenv("GOOGLE_CLOUD_PROJECT") or "ninghai-ccai"
    vertexai.init(project=project_id, location='us-central1')

    print("\n--- Connecting to deployed Router Agent on Vertex AI (Dynamically Resolved) ---")
    display_name = "ADK Router Agent"
    engines = ReasoningEngine.list()
    engine = None
    for eng in engines:
        if eng.display_name == display_name:
            print(f"[Registry Lookup] Found matching engine: {eng.display_name} -> {eng.resource_name}")
            engine = ReasoningEngine(eng.resource_name)
            break
            
    if not engine:
        raise ValueError(f"No Reasoning Engine found with display_name: '{display_name}' in this project/region.")

    # 4. Run the query through the router agent
    print("\n--- Running user query through the agentic chain ---")
    query_text = "Find the 5 most popular names in Utah"
    
    stream_request = StreamQueryReasoningEngineRequest(
        name=engine.resource_name,
        input={
            "message": query_text,
            "user_id": "user_123",
            "run_config": {
                "custom_metadata": {
                    "user_oauth_token": user_oauth_token
                }
            }
        },
        class_method="stream_query"
    )

    response = await run_in_threadpool(
        engine.execution_api_client.stream_query_reasoning_engine,
        request=stream_request
    )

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

    print("\n=====================================================================")
    print("Execution Finished Successfully")
    print("=====================================================================")

if __name__ == "__main__":
    asyncio.run(main())
