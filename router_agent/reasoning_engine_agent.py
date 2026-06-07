import os
import logging
from typing import Any, AsyncGenerator
from google.adk.agents.base_agent import BaseAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events.event import Event
from google.genai import types as genai_types
from google.cloud import aiplatform

logger = logging.getLogger("google_adk." + __name__)

class ReasoningEngineAgent(BaseAgent):
    """Agent that forwards queries to a deployed Vertex AI Reasoning Engine."""
    
    reasoning_engine_id: str
    region: str = "us-central1"
    
    def model_post_init(self, __context: Any) -> None:
        super().model_post_init(__context)
        # Initialize aiplatform with project/region
        project_id = os.getenv("GOOGLE_CLOUD_PROJECT") or os.getenv("X-GCP-Project-Id")
        if not project_id:
            # Try to get active default credentials project
            try:
                import google.auth
                _, project_id = google.auth.default()
            except Exception:
                pass
        if project_id:
            aiplatform.init(project=project_id, location=self.region)
            
    async def _run_async_impl(
        self, ctx: InvocationContext
    ) -> AsyncGenerator[Event, None]:
        # 1. Extract the latest user query from the session events
        user_query = ""
        for event in reversed(ctx.session.events):
            if event.author == "user" and event.content and event.content.parts:
                for part in event.content.parts:
                    if part.text:
                        user_query = part.text
                        break
                if user_query:
                    break
                    
        if not user_query:
            logger.warning("No user query found in session context.")
            yield Event(
                author=self.name,
                content=genai_types.Content(),
                invocation_id=ctx.invocation_id,
                branch=ctx.branch,
            )
            return

        # 2. Extract user OAuth token from parent context run_config custom_metadata
        user_token = None
        if ctx.run_config and ctx.run_config.custom_metadata:
            user_token = ctx.run_config.custom_metadata.get("user_oauth_token")
            
        if not user_token:
            user_token = os.getenv("MOCK_USER_OAUTH_TOKEN", "user-google-access-token-xyz")
            
        logger.info(f"[ReasoningEngineAgent] Querying remote Reasoning Engine {self.reasoning_engine_id}...")
        
        # 3. Call the execution API client
        from vertexai.preview.reasoning_engines import ReasoningEngine
        from google.cloud.aiplatform_v1beta1.types import StreamQueryReasoningEngineRequest
        from vertexai.reasoning_engines._utils import yield_parsed_json
        from fastapi.concurrency import run_in_threadpool
        
        engine = ReasoningEngine(self.reasoning_engine_id)
        
        request = StreamQueryReasoningEngineRequest(
            name=engine.resource_name,
            input={
                "message": user_query,
                "user_id": ctx.session.user_id,
                "run_config": {
                    "custom_metadata": {
                        "user_oauth_token": user_token
                    }
                }
            },
            class_method="stream_query"
        )
        
        try:
            # stream_query_reasoning_engine is blocking, so run it in threadpool or iterate
            response = await run_in_threadpool(
                engine.execution_api_client.stream_query_reasoning_engine,
                request=request
            )
            
            # Since the response iterator yields chunks, we need to iterate over it.
            for chunk in response:
                for parsed_json in yield_parsed_json(chunk):
                    if parsed_json is not None:
                        # Extract the model content
                        content_dict = parsed_json.get("content", {})
                        text = ""
                        if content_dict and "parts" in content_dict:
                            for part in content_dict["parts"]:
                                if "text" in part:
                                    text += part["text"]
                        
                        if text:
                            yield Event(
                                author=self.name,
                                content=genai_types.Content(
                                    role="model",
                                    parts=[genai_types.Part(text=text)]
                                ),
                                invocation_id=ctx.invocation_id,
                                branch=ctx.branch,
                            )
        except Exception as e:
            logger.error(f"ReasoningEngine call failed: {e}")
            yield Event(
                author=self.name,
                content=genai_types.Content(
                    role="model",
                    parts=[genai_types.Part(text=f"Reasoning Engine call failed: {e}")]
                ),
                invocation_id=ctx.invocation_id,
                branch=ctx.branch,
            )
