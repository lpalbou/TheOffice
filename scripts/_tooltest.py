"""Quick probe of AbstractCore native tool calling against the LM Studio endpoint."""
import os, json
os.environ.setdefault("ABSTRACTCORE_CONFIG_DIR", os.path.join(os.path.dirname(__file__), ".abstractcore-config"))
from abstractcore import create_llm, tool

llm = create_llm("lmstudio", model="qwen/qwen3.8-27b", base_url="http://192.168.1.7:1234/v1")

@tool(name="calculator", description="Evaluate a math expression")
def calculator(expression: str) -> str:
    """Evaluate a math expression like '2+2*10'."""
    return f"result={expression}"

@tool(name="current_time", description="Current date and time")
def current_time() -> str:
    """Return the current date and time."""
    return "2026-11-08 14:58:00"

r = llm.generate(
    "What is 6*7? Use the calculator tool.",
    system_prompt="You are a helpful assistant. Use tools when they help.",
    tools=[calculator, current_time],
    thinking=False,
)
print("content:", repr(r.content))
print("tool_calls:", json.dumps(r.tool_calls, indent=2, default=str))
print("finish_reason:", r.finish_reason)
