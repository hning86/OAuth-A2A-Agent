import os
import sys
import asyncio
import json
import threading
from typing import Optional
from fastapi import FastAPI, Query, Request
from fastapi.responses import RedirectResponse, StreamingResponse, HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from google_auth_oauthlib.flow import InstalledAppFlow
from dotenv import load_dotenv

# Load .env configuration
dotenv_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.env')
load_dotenv(dotenv_path)

# Allow importing modules from parent directory
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from router_agent.router_agent import router_agent
import router_agent.reasoning_engine_a2a_client as reasoning_engine_a2a_client
from google.adk.runners import InMemoryRunner, RunConfig
from google.genai import types

app = FastAPI(title="GCP Multi-Agent OAuth Simulator")

# Serve visual frontend static files
app.mount("/static", StaticFiles(directory="web_app/static"), name="static")

@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    favicon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "favicon.png")
    return FileResponse(favicon_path)

# Global authentication state
user_oauth_token = None
current_flow = None

@app.get("/")
def read_root(request: Request, code: Optional[str] = None, state: Optional[str] = None):
    global user_oauth_token, current_flow
    if code and state:
        try:
            # Complete the flow using the dynamic callback URL from the request base url
            os.environ["OAUTHLIB_INSECURE_TRANSPORT"] = "1"
            base_url = str(request.base_url)
            if os.getenv("K_SERVICE"):
                base_url = base_url.replace("http://", "https://")
            callback_url = f"{base_url}?code={code}&state={state}"
            current_flow.fetch_token(authorization_response=callback_url)
            user_oauth_token = current_flow.credentials.token
            print(f"[OAuth Callback] Successfully acquired token: {user_oauth_token[:15]}...")
            
            # Return an HTML page that closes itself automatically
            return HTMLResponse(content="""
            <html>
              <head>
                <script>
                  try {
                    window.close();
                  } catch(e) {
                    console.error(e);
                  }
                </script>
              </head>
              <body style="background: #0f172a; color: #f8fafc; font-family: system-ui, sans-serif; text-align: center; padding-top: 100px;">
                <h2 style="color: #10b981;">Authentication Successful!</h2>
                <p>This window will close automatically.</p>
              </body>
            </html>
            """)
        except Exception as e:
            print(f"[OAuth Callback] Error exchanging token: {e}")
            return HTMLResponse(content=f"<h3>Authentication Failed</h3><p>{str(e)}</p>")
            
    # Regular user landing page: redirect to static dashboard
    return RedirectResponse(url="/static/index.html")

@app.get("/api/auth_url")
def trigger_auth(request: Request):
    global user_oauth_token, current_flow
    user_oauth_token = None
    
    client_secrets_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        'client_app', 'client_secrets.json'
    )
    current_flow = InstalledAppFlow.from_client_secrets_file(
        client_secrets_path,
        scopes=['https://www.googleapis.com/auth/bigquery']
    )
    base_url = str(request.base_url)
    if os.getenv("K_SERVICE"):
        base_url = base_url.replace("http://", "https://")
    current_flow.redirect_uri = base_url
    
    auth_url, _ = current_flow.authorization_url(prompt='consent')
    return {"url": auth_url}

@app.get("/api/auth_status")
def get_auth_status():
    global user_oauth_token
    if user_oauth_token:
        return {"authenticated": True, "token": user_oauth_token}
    return {"authenticated": False}

@app.get("/api/simulate")
async def simulate(query: str = Query(..., description="User query message")):
    global user_oauth_token
    if not user_oauth_token:
        return {"status": "error", "message": "User is not authenticated. Please perform authentication first."}

    event_queue = asyncio.Queue()

    # Callback registered to capture ReasoningEngineA2aClient events
    async def on_client_event(event_type: str, data: Optional[dict] = None):
        payload = {"type": event_type}
        if data:
            payload.update(data)
        await event_queue.put(payload)

    reasoning_engine_a2a_client.event_callback = on_client_event

    async def run_runner_task():
        try:
            import vertexai
            from vertexai.preview.reasoning_engines import ReasoningEngine
            from google.cloud.aiplatform_v1beta1.types import StreamQueryReasoningEngineRequest
            from vertexai.reasoning_engines._utils import yield_parsed_json
            from fastapi.concurrency import run_in_threadpool

            project_id = os.getenv("GOOGLE_CLOUD_PROJECT") or "ninghai-ccai"
            vertexai.init(project=project_id, location='us-central1')

            # Look up reasoning engines dynamically from the registry at runtime
            engines = await run_in_threadpool(ReasoningEngine.list)
            
            router_display_name = "ADK Router Agent"
            remote_display_name = "ADK BigQuery Remote Agent"
            
            engine = None
            remote_engine_id = None
            
            for eng in engines:
                if eng.display_name == router_display_name:
                    print(f"[Registry Lookup] Found matching Router Agent: {eng.display_name} -> {eng.resource_name}")
                    engine = ReasoningEngine(eng.resource_name)
                elif eng.display_name == remote_display_name:
                    print(f"[Registry Lookup] Found matching Remote Agent: {eng.display_name} -> {eng.resource_name}")
                    remote_engine_id = eng.resource_name
                    
            if not engine:
                raise ValueError(f"No Reasoning Engine found with display_name: '{router_display_name}' in this project/region.")
            if not remote_engine_id:
                raise ValueError(f"No Reasoning Engine found with display_name: '{remote_display_name}' in this project/region.")

            stream_request = StreamQueryReasoningEngineRequest(
                name=engine.resource_name,
                input={
                    "message": query,
                    "user_id": "user_123",
                    "run_config": {
                        "custom_metadata": {
                            "user_oauth_token": user_oauth_token
                        }
                    }
                },
                class_method="stream_query"
            )

            await on_client_event("client_app")
            await on_client_event("router_agent_start")
            
            # Since the router agent executes in the cloud sandbox, we simulate the path transitions
            await asyncio.sleep(0.5)
            await on_client_event("router_agent_call")
            await asyncio.sleep(0.5)
            await on_client_event("interceptor_start", {"token": user_oauth_token})
            await asyncio.sleep(0.5)
            await on_client_event("remote_agent_start", {"engine_id": remote_engine_id})

            response = await run_in_threadpool(
                engine.execution_api_client.stream_query_reasoning_engine,
                request=stream_request
            )

            for chunk in response:
                for parsed_json in yield_parsed_json(chunk):
                    if parsed_json is not None:
                        content_dict = parsed_json.get("content", {})
                        if content_dict and "parts" in content_dict:
                            for part in content_dict["parts"]:
                                if "text" in part:
                                    await on_client_event("final_result", {"text": part["text"]})

            await on_client_event("finished")
        except Exception as e:
            await on_client_event("error", {"message": str(e)})

    async def sse_event_generator():
        # Yield initial start event
        yield f"data: {json.dumps({'type': 'start'})}\n\n"
        
        # Start running the agent runner in background
        task = asyncio.create_task(run_runner_task())
        
        try:
            while True:
                event = await event_queue.get()
                yield f"data: {json.dumps(event)}\n\n"
                
                # Introduce simulated visual pacing for backend GCP handshakes when starting Remote Agent
                if event["type"] == "remote_agent_start":
                    await asyncio.sleep(0.8)
                    yield f"data: {json.dumps({'type': 'remote_agent_oidc'})}\n\n"
                    await asyncio.sleep(0.8)
                    yield f"data: {json.dumps({'type': 'mcp_connect_start'})}\n\n"
                    await asyncio.sleep(0.8)
                    yield f"data: {json.dumps({'type': 'mcp_mcp_init'})}\n\n"
                    await asyncio.sleep(0.8)
                    yield f"data: {json.dumps({'type': 'mcp_query_start'})}\n\n"
                    await asyncio.sleep(0.8)
                    yield f"data: {json.dumps({'type': 'bq_query_run'})}\n\n"
                    await asyncio.sleep(0.8)
                    yield f"data: {json.dumps({'type': 'bq_query_success'})}\n\n"
                
                if event["type"] in ("finished", "error"):
                    break
        finally:
            # Clean up reference hook and stop background run task
            reasoning_engine_a2a_client.event_callback = None
            task.cancel()

    return StreamingResponse(sse_event_generator(), media_type="text/event-stream")

if __name__ == "__main__":
    import uvicorn
    # Run server on port 8080
    uvicorn.run(app, host="0.0.0.0", port=8080)
