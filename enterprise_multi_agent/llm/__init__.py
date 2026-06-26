"""LLM provider abstraction.

Business logic depends only on the :class:`BaseLLM` interface; concrete
providers are constructed by :func:`build_llm`. Swapping providers is a config
change (``EMA_LLM_PROVIDER``), never a code change.
"""

from enterprise_multi_agent.llm.base import BaseLLM, LLMError, LLMResponse, Message, Role
from enterprise_multi_agent.llm.factory import build_llm

__all__ = ["BaseLLM", "LLMResponse", "Message", "Role", "LLMError", "build_llm"]
