"""
Planner node for the enterprise RAG LangGraph workflow.

This node is the entry point for deciding how to handle a user's latest
message.  It examines the conversation together with the latest message:

* Conversational requests are answered directly by the responder using memory.
* Technical requests are converted into a focused search query and sent to the
  document retriever.

The returned fields update AgentState.  In particular, ``current_query`` is
also used by the graph's routing function to choose either the retriever or
the responder as the next node.
"""

from app.agents.state import AgentState
from app.gateway import get_langchain_llm
import logfire

# Create one Portkey-backed LangChain model for this node.  Portkey provides
# fallback, caching, and retry behavior behind the normal .invoke() interface.
llm = get_langchain_llm(feature="planner")


def planner_node(state: AgentState):
    """
    Decide whether the latest message needs document retrieval.

    Args:
        state: The shared LangGraph state for the active conversation.
            It contains the message history, the current plan, and other fields
            maintained by the agent workflow.

    Returns:
        A state update containing:

        * ``current_query``: ``CONVERSATIONAL`` or a refined search query.
        * ``status``: A short human-readable description for UI/logging.
        * ``plan``: High-level execution steps to display to the user.

    The latest message is deliberately separated from earlier messages.  This
    lets the prompt retain conversation context while clearly identifying what
    the user is asking for now.
    """
    # Build a readable conversation history from every message except the latest
    # one.  State message dictionaries use "role" and "content" keys.
    history = ""
    for msg in state["messages"][:-1]:
        role = "User" if msg["role"] == "user" else "Assistant"
        history += f"{role}: {msg['content']}\n"
    
    # The latest message is the part of the conversation the planner must
    # classify.  Use an empty string as a defensive fallback for empty states.
    user_message = state["messages"][-1]["content"] if state["messages"] else ""
    
    # Ask the LLM to make exactly one routing decision: return the special
    # CONVERSATIONAL label for memory-based answers, or return a search query
    # for technical questions that require fresh documentation.
    prompt = f"""
    You are an intelligent Assistant Planner. 
    Analyze the conversation history and the latest user message.
    
    CONVERSATION HISTORY:
    {history}
    
    LATEST MESSAGE:
    "{user_message}"
    
    Task:
    1. If the latest message is a greeting (hi, hello) or a question that can be answered using ONLY the conversation history above (e.g., "what is my name"), respond with 'CONVERSATIONAL'.
    2. If it is a technical question about Kubernetes, Intel, or Networking that requires fresh documentation, output a refined search query.
    
    Output ONLY 'CONVERSATIONAL' or the search query.
    """
    
    # A Logfire span groups the model call and its decision in traces, making
    # it easier to inspect the planner step during debugging or evaluation.
    with logfire.span("🧠 Planner Decision"):
        decision = llm.invoke(prompt).content.strip()
        logfire.info(f"Intent identified: {decision}")
    
    # The responder handles this branch directly without retrieving documents.
    # A state update is used instead of mutating state so LangGraph can track
    # each node's change and preserve workflow/checkpoint semantics.
    if decision == "CONVERSATIONAL":
        return {
            "current_query": "CONVERSATIONAL",
            "status": "Handling conversationally (using memory)...",
            "plan": ["Intent: Conversational/Memory", "Retrieval: Skipped"]
        }
    
    # If the LLM did not return the special label, treat its response as a
    # refined technical search query.  The retriever and responder downstream
    # can then use this value as the document-search topic.
    return {
        "current_query": decision,
        "status": f"Technical research needed. Searching for: {decision}",
        "plan": ["Intent: Technical", f"Search Term: {decision}"]
    }
