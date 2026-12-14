"""A stand-in for Claude so agent tests run offline, instantly and for free."""


class FakeLLM:
    """Replaces llm.ask. `answers` maps a schema name to the object to return (or a function that returns it).
    Every call is recorded so a test can check the prompt, the system prompt and the model that was used."""

    def __init__(self, answers: dict):
        self.answers = answers
        self.calls: list[dict] = []

    async def __call__(self, prompt, schema, system="", model=None, **kwargs):
        self.calls.append({"schema": schema.__name__, "prompt": prompt, "system": system, "model": model, **kwargs})
        answer = self.answers[schema.__name__]
        return answer() if callable(answer) else answer

    def count(self, schema_name: str) -> int:
        return sum(1 for c in self.calls if c["schema"] == schema_name)
