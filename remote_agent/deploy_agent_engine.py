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
        import sys
        
        # 1. Add current directory/parent directory to system path to resolve imports on cloud runtime
        current_dir = os.path.dirname(os.path.abspath(__file__))
        parent_dir = os.path.dirname(current_dir)
        if parent_dir not in sys.path:
            sys.path.append(parent_dir)
        if current_dir not in sys.path:
            sys.path.append(current_dir)
            
        # 2. Inject required environment variables before importing remote_agent
        os.environ["GOOGLE_GENAI_USE_VERTEXAI"] = "TRUE"
        os.environ["GCP_PROJECT_ID"] = self.project_id
        os.environ["GOOGLE_CLOUD_PROJECT"] = self.project_id
        os.environ["MCP_SERVER_URL"] = self.mcp_server_url
        
        # 3. Import OpenTelemetry tracing exporter for logging spans to GCP Cloud Trace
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

        # 4. Import the pre-defined agent directly from our Remote Agent service module
        from remote_agent.remote_agent import remote_data_agent
        self.agent = remote_data_agent
        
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
