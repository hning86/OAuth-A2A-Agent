import contextvars
from typing import Any, Optional
from google.adk.agents.llm_agent import Agent
from google.adk.a2a.utils.agent_to_a2a import to_a2a
from google.adk.tools import FunctionTool, ToolContext, McpToolset
from mcp import StdioServerParameters
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
import os
from google.adk.models import Gemini
from google.genai import Client

from functools import cached_property

# Custom Gemini Model adapter class to support running under Vertex AI endpoints.
# 
# Why is this necessary?
# 1. ADK's internal A2A request serializers (e.g., part_converter.py) pack request-scoped metadata
#    and map it directly onto the 'part_metadata' field of google.genai.types.Part.
# 2. When the google-genai SDK is initialized in Vertex AI mode (GOOGLE_GENAI_USE_VERTEXAI=TRUE),
#    it strictly validates request schemas client-side and throws a ValueError if 'part_metadata'
#    is present on any part in the history (as the GCP Vertex AI API endpoint does not define it).
# 3. This subclass intercepts generate_content_async and strips the 'part_metadata' fields to prevent
#    GCP gateway validation errors, serving as a clean workaround (tracked via bug b/520744396).
class VertexGemini(Gemini):
    async def generate_content_async(self, llm_request, stream=False):
        if llm_request.contents:
            for content in llm_request.contents:
                if content.parts:
                    for part in content.parts:
                        print(f"[VertexGemini Override] Part type: {type(part)}, part_metadata: {getattr(part, 'part_metadata', 'N/A')}")
                        for attr in ["metadata", "part_metadata", "partMetadata"]:
                            if hasattr(part, attr):
                                try:
                                    setattr(part, attr, None)
                                    print(f"[VertexGemini Override] Successfully set part.{attr} to None")
                                except Exception as e:
                                    print(f"[VertexGemini Override] Failed to set part.{attr} to None: {e}")
                            elif isinstance(part, dict) and attr in part:
                                try:
                                    part[attr] = None
                                    print(f"[VertexGemini Override] Successfully set dict part[{attr}] to None")
                                except Exception as e:
                                    print(f"[VertexGemini Override] Failed to set dict part[{attr}] to None: {e}")
        async for response in super().generate_content_async(llm_request, stream):
            yield response

# Contextvar to hold the token during the request lifecycle
current_user_token = contextvars.ContextVar("current_user_token", default=None)

class TokenExtractionMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        # Print all headers for debugging
        print(f"[Remote Agent Service] Request Headers: {dict(request.headers)}")
        # Extract the OAuth token from incoming A2A headers
        token = request.headers.get("X-User-OAuth-Token")
        if token:
            print(f"[Remote Agent Service] Extracted User OAuth Token: {token[:10]}...")
            current_user_token.set(token)
        else:
            print("[Remote Agent Service] No User OAuth Token found in request headers.")
        response = await call_next(request)
        return response

def propagate_headers_provider(readonly_context) -> dict[str, str]:
    headers = {}
    token = current_user_token.get()
    if not token and readonly_context and readonly_context.run_config:
        run_config = readonly_context.run_config
        if run_config.custom_metadata:
            token = run_config.custom_metadata.get("user_oauth_token")
    if token:
        print(f"[Remote Agent Header Provider] Injecting User OAuth Token into tool request headers: {token[:10]}...")
        headers["X-User-OAuth-Token"] = token
    gcp_project_id = os.getenv("GCP_PROJECT_ID")
    if gcp_project_id:
        headers["X-GCP-Project-Id"] = gcp_project_id
    return headers

import urllib.request

def get_gcp_identity_token(audience: str) -> Optional[str]:
    url = f"http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/identity?audience={audience}"
    req = urllib.request.Request(url)
    req.add_header("Metadata-Flavor", "Google")
    try:
        with urllib.request.urlopen(req, timeout=2) as response:
            return response.read().decode("utf-8")
    except Exception as e:
        print(f"[Remote Agent] Failed to fetch GCP Identity Token from metadata server: {e}")
        return None

from google.adk.tools.mcp_tool import SseConnectionParams

mcp_server_url = os.getenv("MCP_SERVER_URL")

if mcp_server_url:
    print(f"[Remote Agent] Connecting to remote MCP server via SSE at: {mcp_server_url}")
    headers = {}
    gcp_identity_token = os.getenv("GCP_IDENTITY_TOKEN")
    if not gcp_identity_token:
        audience = mcp_server_url.split("/sse")[0]
        gcp_identity_token = get_gcp_identity_token(audience)
    if gcp_identity_token:
        print("[Remote Agent] Injecting GCP Identity Token into request headers...")
        headers["Authorization"] = f"Bearer {gcp_identity_token}"
    connection_params = SseConnectionParams(url=mcp_server_url, headers=headers)
else:
    print("[Remote Agent] Connecting to local MCP server via Stdio")
    connection_params = StdioServerParameters(
        command="uv",
        args=["run", "mcp_server.py"],
        cwd=os.path.abspath(
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "../mcp_server")
        ),
    )

# Instantiate the McpToolset pointing to our FastMCP server
mcp_toolset = McpToolset(
    connection_params=connection_params,
    header_provider=propagate_headers_provider
)


# Setup Remote Agent
remote_data_agent = Agent(
    model=VertexGemini(model="gemini-2.5-flash"),
    name="remote_data_agent",
    description="Agent with access to the custom BigQuery MCP tools.",
    instruction="Use get_names_by_popularity to run analysis when the user asks.",
    tools=[mcp_toolset],
)

# Convert to A2A app and attach our middleware
a2a_app = to_a2a(remote_data_agent, port=8001)
a2a_app.add_middleware(TokenExtractionMiddleware)

if __name__ == "__main__":
    print("[Remote Agent] Initialized A2A app with TokenExtractionMiddleware on port 8001.")
