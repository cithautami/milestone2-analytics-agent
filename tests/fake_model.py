"""Model chat palsu bernaskah untuk menguji loop agent tanpa provider LLM."""

from __future__ import annotations

from itertools import count
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

_ids = count(1)


def tool_call(name: str, **args: Any) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"call_{next(_ids)}"}])


def final(answer: str, outcome: str) -> AIMessage:
    return tool_call("AgentReply", answer=answer, outcome=outcome)


class ScriptedChatModel(BaseChatModel):
    """Mengembalikan AIMessage sesuai urutan naskah, lalu merekam input."""

    script: list[AIMessage]
    seen: list[list[Any]] = []

    @property
    def _llm_type(self) -> str:
        return "scripted-test"

    def bind_tools(self, tools, **kwargs):  # noqa: D401 - sesuai antarmuka
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        self.seen.append(list(messages))
        if not self.script:
            msg = final("Naskah habis.", "clarify")
        else:
            msg = self.script.pop(0)
        return ChatResult(generations=[ChatGeneration(message=msg)])
