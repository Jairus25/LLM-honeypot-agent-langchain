"""
layer4_agent/app/llm/engine_factory.py
--------------------------------------
"""
import os
from langchain_ollama import ChatOllama

def initialize_base_model():
    """Initializes local Ollama instance running qwen3:4b-instruct."""
    llm = ChatOllama(
        model="qwen3:4b-instruct",
        temperature=0.7,
        num_predict=512,
        base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
    )
    return llm
