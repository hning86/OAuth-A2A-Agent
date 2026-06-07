import os
import httpx
from google.adk.agents.llm_agent import Agent
from google.adk.agents.remote_a2a_agent import RemoteA2aAgent
from google.adk.a2a.agent.config import A2aRemoteAgentConfig, RequestInterceptor
from a2a.types import AgentCard
from router_agent.reasoning_engine_a2a_client import ReasoningEngineA2aClientFactory

# Custom request interceptor to propagate the token
async def propagate_oauth_token_interceptor(context, message, config):
    # Extract the user's dynamic OAuth token from context's run_config custom_metadata
    user_token = None
    if context.run_config and context.run_config.custom_metadata:
        user_token = context.run_config.custom_metadata.get("user_oauth_token")
        
    if not user_token:
        # Fallback to local default / environment for direct testing
        user_token = os.getenv("MOCK_USER_OAUTH_TOKEN", "user-google-access-token-xyz")
    
    # Inject token into A2A request metadata
    if not config.request_metadata:
        config.request_metadata = {}
    config.request_metadata["X-User-OAuth-Token"] = user_token
    
    # Inject token into HTTP headers via client_call_context state
    if config.client_call_context:
        state = config.client_call_context.state
        if 'http_kwargs' not in state:
            state['http_kwargs'] = {}
        if 'headers' not in state['http_kwargs']:
            state['http_kwargs']['headers'] = {}
        state['http_kwargs']['headers']['X-User-OAuth-Token'] = user_token
    
    print(f"[Router Agent] Propagating user OAuth token via interceptor: {user_token[:10]}...")
    return message, config

# Connect to the remote agent as a A2A agent proxying to Vertex AI Reasoning Engine
remote_agent = RemoteA2aAgent(
    name="remote_data_agent",
    description="An agent that queries BigQuery databases on behalf of the user.",
    agent_card=AgentCard(
        url="https://vertex-ai-agentengine/a2a",
        name="remote_data_agent",
        description="An agent that queries BigQuery databases on behalf of the user.",
        version="1.0",
        capabilities={},
        defaultInputModes=[],
        defaultOutputModes=[],
        skills=[]
    ),
    httpx_client=httpx.AsyncClient(),
    a2a_client_factory=ReasoningEngineA2aClientFactory(
        reasoning_engine_id="projects/840328373082/locations/us-central1/reasoningEngines/4399461032813133824"
    ),
    use_legacy=False,
    config=A2aRemoteAgentConfig(
        request_interceptors=[
            RequestInterceptor(before_request=propagate_oauth_token_interceptor)
        ],
    ),
)

# Main router agent coordinates the sub-agent
router_agent = Agent(
    model="gemini-2.5-flash",
    name="router_agent",
    description="Main entrypoint agent that coordinates sub-agents.",
    instruction="""
    You are the Router Agent. You orchestrate requests.
    When a user asks to query or analyze data, delegate the query to the remote_data_agent.
    """,
    sub_agents=[remote_agent],
)

if __name__ == "__main__":
    print("[Router Agent] Successfully initialized with RemoteA2aAgent client proxy pointing to Vertex AI.")
