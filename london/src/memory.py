from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class Message:
    role: str
    content: str
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    sources: list[dict] = field(default_factory=list)
    confidence: float = 1.0
    mode: str = "learn"


class ConversationMemory:
    def __init__(self, max_turns: int = 20):
        self.messages: list[Message] = []
        self.max_turns = max_turns

    def add(
        self,
        role: str,
        content: str,
        sources: list[dict] = None,
        confidence: float = 1.0,
        mode: str = "learn",
    ):
        self.messages.append(
            Message(
                role=role,
                content=content,
                sources=sources or [],
                confidence=confidence,
                mode=mode,
            )
        )
        if len(self.messages) > self.max_turns * 2:
            self.messages = self.messages[-(self.max_turns * 2):]

    def get_history(self) -> list[dict]:
        return [
            {"role": m.role, "content": m.content}
            for m in self.messages
        ]

    def get_context_window(self, last_n: int = 6) -> str:
        recent = self.messages[-last_n:]
        lines = []
        for m in recent:
            prefix = "User" if m.role == "human" else "Assistant"
            lines.append(f"{prefix}: {m.content}")
        return "\n".join(lines)

    def clear(self):
        self.messages = []

    def to_list(self) -> list[dict]:
        return [
            {
                "role":       m.role,
                "content":    m.content,
                "timestamp":  m.timestamp,
                "sources":    m.sources,
                "confidence": m.confidence,
                "mode":       m.mode,
            }
            for m in self.messages
        ]

    def bookmark(self, index: int) -> Optional[dict]:
        if 0 <= index < len(self.messages):
            return self.messages[index].__dict__
        return None
