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
    dotenv_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.env')
    load_dotenv(dotenv_path)


    # 3. Setup Runner with the router agent
    print("\n--- Initializing ADK Runner with router_agent ---")
    runner = InMemoryRunner(agent=router_agent)
    runner.auto_create_session = True

    # 4. Run the query through the router agent
    print("\n--- Running user query through the agentic chain ---")
    user_query = types.Content(
        role="user",
        parts=[types.Part(text="Find the 5 most popular names in Utah")]
    )

    # Pass the user's oauth token dynamically in the run configuration
    run_config = RunConfig(custom_metadata={"user_oauth_token": user_oauth_token})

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

    print("\n=====================================================================")
    print("Execution Finished Successfully")
    print("=====================================================================")

if __name__ == "__main__":
    asyncio.run(main())
