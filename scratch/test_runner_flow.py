import asyncio
import os
import contextvars
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.adk.models.registry import LLMRegistry
from google.genai import types
from google.adk.runners import InMemoryRunner

# 1. Define the Mock LLM that simulates agent orchestration
class MockLlm(BaseLlm):
    model: str = "gemini-2.0-flash"

    @classmethod
    def supported_models(cls) -> list[str]:
        return [r"^gemini-2\.0-flash$"]

    async def generate_content_async(self, llm_request, stream=False):
        print(f"\n--- [Mock LLM] generate_content_async called ---")
        print(f"History contains {len(llm_request.contents)} items:")
        for idx, content in enumerate(llm_request.contents):
            roles = content.role
            parts_summary = []
            for part in content.parts:
                if part.text:
                    parts_summary.append(f"text='{part.text[:30]}...'")
                elif part.function_call:
                    parts_summary.append(f"function_call='{part.function_call.name}'")
                elif part.function_response:
                    parts_summary.append(f"function_response='{part.function_response.name}'")
            print(f"  [{idx}] role={roles}, parts: {', '.join(parts_summary)}")

        # Check if we already received a function response from transfer_to_agent
        has_func_response = False
        func_response_value = None
        for content in llm_request.contents:
            if content.role == "tool" or content.role == "user":
                for part in content.parts:
                    if part.function_response and part.function_response.name == "transfer_to_agent":
                        has_func_response = True
                        func_response_value = part.function_response.response
                        break

        if not has_func_response:
            # Turn 1: instruct the runner to call transfer_to_agent(agent_name="remote_data_agent")
            print("[Mock LLM] Decision: Transferring control to remote_data_agent")
            yield LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[
                        types.Part(
                            function_call=types.FunctionCall(
                                name="transfer_to_agent",
                                args={"agent_name": "remote_data_agent"}
                            )
                        )
                    ]
                )
            )
        else:
            # Turn 2: the tool has executed and returned its result
            print(f"[Mock LLM] Decision: Presenting final answer using sub-agent results: {func_response_value}")
            result_str = str(func_response_value)
            yield LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[
                        types.Part(
                            text=f"Query Succeeded. Results:\n{result_str}"
                        )
                    ]
                )
            )

# Register the MockLlm in the global registry to intercept gemini-2.0-flash calls
import google.adk.models.registry
google.adk.models.registry._llm_registry_dict = {
    r"^gemini-2\.0-flash$": MockLlm,
    **google.adk.models.registry._llm_registry_dict
}
LLMRegistry.resolve.cache_clear()

# Import the actual router agent after registration so it resolves gemini-2.0-flash to MockLlm
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from router_agent.router_agent import router_agent

async def main():
    # Setup mock user token in environment (normally set from OAuth browser flow)
    os.environ["MOCK_USER_OAUTH_TOKEN"] = "ya29.mock-real-token-value-from-flow"
    os.environ["GCP_PROJECT_ID"] = "ninghai-ccai"

    print("Initializing Runner with router_agent...")
    runner = InMemoryRunner(agent=router_agent)
    runner.auto_create_session = True

    print("Running user query through the agentic system...")
    user_query = types.Content(
        role="user",
        parts=[types.Part(text="Find the 5 most popular names in state MA")]
    )

    async for event in runner.run_async(
        user_id="user_123",
        session_id="session_123",
        new_message=user_query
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
