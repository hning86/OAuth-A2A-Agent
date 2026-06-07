import asyncio
import os
from google.genai import types
from google.adk.runners import InMemoryRunner
from google.adk.agents.run_config import RunConfig
import google.auth
import google.auth.transport.requests

# Import the actual router agent
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from router_agent.router_agent import router_agent

def get_real_token():
    credentials, project = google.auth.default()
    auth_request = google.auth.transport.requests.Request()
    credentials.refresh(auth_request)
    return credentials.token

async def main():
    # Set GCP project and force Vertex AI mode in env
    os.environ["GOOGLE_CLOUD_PROJECT"] = "ninghai-ccai"
    os.environ["GOOGLE_GENAI_USE_VERTEXAI"] = "true"
    
    print("Obtaining real OAuth token...")
    token = get_real_token()
    
    # Configure RunConfig with token propagated in custom_metadata
    run_config = RunConfig(
        custom_metadata={
            "user_oauth_token": token
        }
    )

    print("Initializing Runner with router_agent...")
    runner = InMemoryRunner(agent=router_agent)
    runner.auto_create_session = True

    print("Running user query through the agentic system...")
    user_query = types.Content(
        role="user",
        parts=[types.Part(text="Find the 3 most popular names in Wisconsin.")]
    )

    async for event in runner.run_async(
        user_id="user_123",
        session_id="session_123",
        new_message=user_query,
        run_config=run_config
    ):
        print(f"[Runner Event] Author: {event.author}")
        if event.content and event.content.parts:
            for p in event.content.parts:
                if p.text:
                    print(f"  Text: {p.text}")
                if p.function_call:
                    print(f"  Function Call: {p.function_call.name}(args={p.function_call.args})")
                if p.function_response:
                    print(f"  Function Response: {p.function_response.name} -> {p.function_response.response}")

if __name__ == "__main__":
    asyncio.run(main())
