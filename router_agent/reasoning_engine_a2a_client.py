import os
import uuid
from typing import AsyncGenerator, Dict, Any, Optional
from google.cloud import aiplatform
from vertexai.preview.reasoning_engines import ReasoningEngine
from google.cloud.aiplatform_v1beta1.types import StreamQueryReasoningEngineRequest
from vertexai.reasoning_engines._utils import yield_parsed_json
from fastapi.concurrency import run_in_threadpool
from a2a.types import Message as A2AMessage
from a2a.types import Part as A2APart
from a2a.types import TextPart as A2ATextPart
from a2a.client.client_factory import ClientFactory as A2AClientFactory
from a2a.client.client import ClientConfig as A2AClientConfig

# Global hook for simulator events
event_callback = None

class ReasoningEngineA2aClient:
    """A2A Client that tunnels messages through Vertex AI Reasoning Engine execution API."""
    def __init__(self, reasoning_engine_id: str, region: str = "us-central1"):
        self.reasoning_engine_id = reasoning_engine_id
        self.region = region
        
        # Initialize GCP project/location
        project_id = os.getenv("GOOGLE_CLOUD_PROJECT") or os.getenv("X-GCP-Project-Id")
        if not project_id:
            try:
                import google.auth
                _, project_id = google.auth.default()
            except Exception:
                pass
        if project_id:
            aiplatform.init(project=project_id, location=self.region)

    async def send_message(
        self,
        request: A2AMessage,
        request_metadata: Optional[Dict[str, Any]] = None,
        context: Optional[Any] = None
    ) -> AsyncGenerator[A2AMessage, None]:
        # 1. Reconstruct user prompt from the A2AMessage parts
        user_query = ""
        for part in request.parts:
            # Extract text from A2A TextPart
            if hasattr(part, "root") and hasattr(part.root, "text"):
                user_query += part.root.text
                
        # 2. Extract OAuth token from metadata or call context
        user_token = None
        if request_metadata:
            user_token = request_metadata.get("X-User-OAuth-Token")
        if not user_token and context and hasattr(context, "state"):
            headers = context.state.get("http_kwargs", {}).get("headers", {})
            user_token = headers.get("X-User-OAuth-Token")
        if not user_token:
            user_token = os.getenv("MOCK_USER_OAUTH_TOKEN", "user-google-access-token-xyz")
            
        # Trigger the visual simulator callback if registered
        global event_callback
        if event_callback:
            # We run it synchronously or schedule it since send_message is async
            await event_callback("interceptor_start", {"token": user_token})
            await event_callback("remote_agent_start", {"engine_id": self.reasoning_engine_id})

        # 3. Invoke Vertex AI Reasoning Engine execution client
        engine = ReasoningEngine(self.reasoning_engine_id)
        
        stream_request = StreamQueryReasoningEngineRequest(
            name=engine.resource_name,
            input={
                "message": user_query,
                "user_id": "test-user-123",
                "run_config": {
                    "custom_metadata": {
                        "user_oauth_token": user_token
                    }
                }
            },
            class_method="stream_query"
        )
        
        # Call reasoning engine via threadpool (blocking generator)
        response = await run_in_threadpool(
            engine.execution_api_client.stream_query_reasoning_engine,
            request=stream_request
        )
        
        # Iterate over response chunks and translate to A2AMessages
        for chunk in response:
            for parsed_json in yield_parsed_json(chunk):
                if parsed_json is not None:
                    content_dict = parsed_json.get("content", {})
                    text = ""
                    if content_dict and "parts" in content_dict:
                        for part in content_dict["parts"]:
                            if "text" in part:
                                text += part["text"]
                    
                    if text:
                        yield A2AMessage(
                            message_id=str(uuid.uuid4()),
                            parts=[A2APart(root=A2ATextPart(text=text))],
                            role="agent"
                        )

class ReasoningEngineA2aClientFactory(A2AClientFactory):
    """Factory to produce ReasoningEngineA2aClient subclassing A2AClientFactory."""
    def __init__(self, reasoning_engine_id: str):
        dummy_config = A2AClientConfig()
        super().__init__(config=dummy_config)
        self.reasoning_engine_id = reasoning_engine_id
        
    def create(self, agent_card: Any) -> ReasoningEngineA2aClient:
        return ReasoningEngineA2aClient(self.reasoning_engine_id)
