import os
import sys
from typing import Annotated, TypedDict

import mlflow
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from mcp import Client, StdioServerParameters
from pydantic import BaseModel

from jobs import prompts
from jobs.extract import MODEL

MCP_SERVER = StdioServerParameters(command=sys.executable, args=["-m", "jobs.mcp_server"])
MAX_RETRIES = 2

PLAN_PROMPT = prompts.load("plan")

CHECK_PROMPT = prompts.load("check")

ANSWER_PROMPT = prompts.load("answer")


class State(TypedDict):
    """The data that moves through the graph."""

    messages: Annotated[list, add_messages]
    sufficient: bool
    retries: int
    answer: str


class Verdict(BaseModel):
    """The outcome of the check node."""

    sufficient: bool
    missing: str


def enable_tracing() -> None:
    """Send a trace of every agent run to MLflow."""
    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db"))
    mlflow.set_experiment("job-market-agent")
    mlflow.langchain.autolog()


async def ask(question: str, use_check: bool = True) -> State:
    """Answer one question with the tools of the MCP server."""
    async with Client(MCP_SERVER) as client:
        tools = (await client.list_tools()).tools
        graph = build_graph(client, tools, use_check)
        return await graph.ainvoke(
            {"messages": [HumanMessage(question)], "sufficient": False, "retries": 0, "answer": ""}
        )


def build_graph(client: Client, tools: list, use_check: bool = True):
    """Build the graph: plan, call tools, check, answer."""
    llm = ChatOpenAI(model=MODEL)
    planner = llm.bind_tools([as_openai_tool(tool) for tool in tools])
    checker = llm.with_structured_output(Verdict)

    async def plan(state: State) -> dict:
        response = await planner.ainvoke([SystemMessage(PLAN_PROMPT), *state["messages"]])
        return {"messages": [response]}

    async def call_tools(state: State) -> dict:
        results = []
        for call in state["messages"][-1].tool_calls:
            result = await client.call_tool(call["name"], call["args"])
            text = "\n".join(block.text for block in result.content)
            results.append(ToolMessage(content=text, tool_call_id=call["id"]))
        return {"messages": results}

    async def check(state: State) -> dict:
        verdict = await checker.ainvoke([SystemMessage(CHECK_PROMPT), *state["messages"]])
        if verdict.sufficient:
            return {"sufficient": True}
        feedback = HumanMessage(f"The results are not enough yet. Missing: {verdict.missing}")
        return {"sufficient": False, "retries": state["retries"] + 1, "messages": [feedback]}

    async def answer(state: State) -> dict:
        response = await llm.ainvoke([SystemMessage(ANSWER_PROMPT), *state["messages"]])
        return {"answer": response.text}

    def after_plan(state: State) -> str:
        return "call_tools" if state["messages"][-1].tool_calls else "answer"

    def after_check(state: State) -> str:
        if state["sufficient"] or state["retries"] > MAX_RETRIES:
            return "answer"
        return "plan"

    graph = StateGraph(State)
    graph.add_node("plan", plan)
    graph.add_node("call_tools", call_tools)
    graph.add_node("check", check)
    graph.add_node("answer", answer)
    graph.add_edge(START, "plan")
    graph.add_conditional_edges("plan", after_plan, ["call_tools", "answer"])
    graph.add_edge("call_tools", "check" if use_check else "answer")
    graph.add_conditional_edges("check", after_check, ["plan", "answer"])
    graph.add_edge("answer", END)
    return graph.compile()


def as_openai_tool(tool) -> dict:
    """Describe an MCP tool in the format the model expects."""
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.input_schema,
        },
    }


def tool_calls(state: State) -> list[dict]:
    """List the tool calls of a run, each with its arguments and result."""
    results = {m.tool_call_id: m.content for m in state["messages"] if m.type == "tool"}
    return [
        {"tool": call["name"], "arguments": call["args"], "result": results.get(call["id"])}
        for message in state["messages"]
        if message.type == "ai"
        for call in message.tool_calls
    ]
