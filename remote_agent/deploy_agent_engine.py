import os
import sys
import asyncio
from typing import Any
from google.cloud import aiplatform

# Define GCP Configurations (Staged using your local configs)
PROJECT_ID = os.getenv("GCP_PROJECT_ID", "ninghai-ccai")
LOCATION = os.getenv("GCP_LOCATION", "us-central1")
STAGING_BUCKET = os.getenv("STAGING_BUCKET", f"gs://{PROJECT_ID}-reasoning-engine-staging")

class ADKReasoningEngineAgent:
    """Wrapper class for ADK Remote Data Agent to run on Vertex AI Agent/Reasoning Engine.
    
    This class is packaged and serialized using cloudpickle. Heavy imports are deferred
    to set_up and query methods to ensure runtime safety in the GCP environment.
    """
    
    def __init__(self, project_id: str, mcp_server_url: str):
        self.project_id = project_id
        self.mcp_server_url = mcp_server_url
        
    def set_up(self):
        """Initializes the model client, MCP Toolset, and ADK Agent on the cloud instance."""
        import os
        from google.adk.agents.llm_agent import Agent
        from google.adk.tools import McpToolset
        from google.adk.tools.mcp_tool import SseConnectionParams
        from google.adk.models import Gemini
        from google.genai import Client
        from functools import cached_property
        
        # 1. Initialize OpenTelemetry tracing to export telemetry to GCP Cloud Trace
        try:
            from opentelemetry import trace
            from opentelemetry.sdk.trace import TracerProvider
            from opentelemetry.sdk.trace.export import BatchSpanProcessor
            from opentelemetry.exporter.google_cloud import GoogleCloudStructuredLogSpanExporter
            
            if not isinstance(trace.get_tracer_provider(), TracerProvider):
                provider = TracerProvider()
                processor = BatchSpanProcessor(GoogleCloudStructuredLogSpanExporter())
                provider.add_span_processor(processor)
                trace.set_tracer_provider(provider)
                print("[Telemetry] OpenTelemetry Google Cloud Trace exporter successfully initialized.")
        except Exception as e:
            print(f"[Telemetry] OpenTelemetry initialization warning: {e}")

        # 2. Custom model subclass wrapper to strip part_metadata (b/520744396)
        class VertexGemini(Gemini):
            @cached_property
            def api_client(self) -> Client:
                # Force the Google GenAI SDK to use Vertex AI API backend
                project = os.getenv("GCP_PROJECT_ID") or os.getenv("GOOGLE_CLOUD_PROJECT")
                location = os.getenv("GCP_LOCATION", "us-central1")
                return Client(vertexai=True, project=project, location=location)

            async def generate_content_async(self, llm_request, stream=False):
                if llm_request.contents:
                    for content in llm_request.contents:
                        if content.parts:
                            for part in content.parts:
                                for attr in ["metadata", "part_metadata", "partMetadata"]:
                                    if hasattr(part, attr):
                                        try:
                                            setattr(part, attr, None)
                                        except Exception:
                                            pass
                                    elif isinstance(part, dict) and attr in part:
                                        try:
                                            part[attr] = None
                                        except Exception:
                                            pass
                async for response in super().generate_content_async(llm_request, stream):
                    yield response

        # 2. Setup connection params pointing to the Cloud Run FastMCP server
        # Inside Reasoning Engine, GCP Service Identity is used to authenticate to the container.
        connection_params = SseConnectionParams(
            url=self.mcp_server_url,
            headers={} 
        )
        
        # 3. Dynamic header provider to propagate the oauth token during query execution
        def propagate_headers_provider(readonly_context) -> dict[str, str]:
            headers = {}
            token = os.getenv("X_USER_OAUTH_TOKEN")
            if token:
                headers["X-User-OAuth-Token"] = token
            headers["X-GCP-Project-Id"] = self.project_id
            return headers

        mcp_toolset = McpToolset(
            connection_params=connection_params,
            header_provider=propagate_headers_provider
        )
        
        # 4. Instantiate our target ADK Agent
        self.agent = Agent(
            model=VertexGemini(model="gemini-2.5-flash"),
            name="remote_data_agent",
            description="Agent with access to the custom BigQuery MCP tools.",
            instruction="Use get_popular_names to run analysis when the user asks.",
            tools=[mcp_toolset]
        )
        
    def query(self, message: str, user_oauth_token: str = None) -> dict[str, Any]:
        """Runs the query execution through ADK's InMemoryRunner.
        
        Args:
            message: The user query string (e.g. 'Find the 5 most popular names in state MA')
            user_oauth_token: The end-user's dynamic Google OAuth access token
        """
        import os
        import asyncio
        from google.adk.runners import InMemoryRunner
        
        # Propagate the oauth token dynamically to the execution thread-context
        if user_oauth_token:
            os.environ["X_USER_OAUTH_TOKEN"] = user_oauth_token
            
        runner = InMemoryRunner(agent=self.agent)
        runner.auto_create_session = True
        
        async def run_agent():
            output_text = ""
            async for event in runner.run_async(
                user_id="user_123",
                session_id="session_123",
                new_message=message
            ):
                if event.content and event.content.parts:
                    for p in event.content.parts:
                        if p.text:
                            output_text += p.text
            return output_text
            
        result_text = asyncio.run(run_agent())
        return {"response": result_text}

def deploy():
    print(f"Initializing Vertex AI platform (Project: {PROJECT_ID}, Location: {LOCATION})...")
    aiplatform.init(
        project=PROJECT_ID,
        location=LOCATION,
        staging_bucket=STAGING_BUCKET
    )

    print("Deploying Remote ADK Agent to Vertex AI Agent Engine (Reasoning Engine)...")
    mcp_url = "https://mcp-bigquery-server-840328373082.us-central1.run.app/sse"
    
    reasoning_engine = aiplatform.ReasoningEngine.create(
        local_model=ADKReasoningEngineAgent(
            project_id=PROJECT_ID,
            mcp_server_url=mcp_url
        ),
        requirements=[
            "google-genai",
            "google-adk[a2a]",
            "google-cloud-bigquery",
            "opentelemetry-api",
            "opentelemetry-sdk",
            "opentelemetry-exporter-google-cloud"
        ],
        display_name="ADK BigQuery Remote Agent"
    )
    print("=================================================================")
    print(" Deployment Successful!")
    print(f"Resource Name: {reasoning_engine.resource_name}")
    print("=================================================================")

if __name__ == "__main__":
    print("=================================================================")
    print(" Vertex AI Agent Engine (Reasoning Engine) Deploy Config")
    print("=================================================================")
    print(f"Target Project: {PROJECT_ID}")
    print(f"Location:       {LOCATION}")
    print(f"Staging Bucket: {STAGING_BUCKET}")
    print("=================================================================")
    print("\nTo deploy this agent, execute this script with the --run flag:")
    print("  python remote_agent/deploy_agent_engine.py --run\n")
    
    if len(sys.argv) > 1 and sys.argv[1] == "--run":
        deploy()
