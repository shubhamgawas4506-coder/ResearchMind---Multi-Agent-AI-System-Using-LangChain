import asyncio


class BudgetExceeded(RuntimeError):
    pass


class BudgetedLLM:

    def __init__(self, provider, max_calls=5):

        if max_calls < 1:
            raise ValueError("Invalid request budget")

        self.provider = provider
        self.max_calls = max_calls
        self.calls = 0
        self.lock = asyncio.Lock()

    @property
    def remaining(self):
        return self.max_calls - self.calls

    async def generate(self, system, prompt):

        async with self.lock:

            if self.calls >= self.max_calls:
                raise BudgetExceeded(
                    "Research LLM budget exhausted"
                )

            self.calls += 1

        return await self.provider.generate(
            system, prompt
        )
