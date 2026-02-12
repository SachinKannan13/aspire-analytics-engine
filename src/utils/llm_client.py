from anthropic import Anthropic
from openai import OpenAI
from typing import Optional
from src.config.settings import settings

class LLMClient:
    """Unified LLM client supporting Anthropic and OpenRouter"""

    def __init__(self):
        self.provider = settings.LLM_PROVIDER.lower()
        self.model = None
        self._client = None  # Lazy initialization

    def _get_client(self):
        """Lazy initialization of client"""
        if self._client is not None:
            return self._client

        if self.provider == "anthropic":
            if not settings.ANTHROPIC_API_KEY:
                raise ValueError("ANTHROPIC_API_KEY not set")
            self._client = Anthropic(api_key=settings.ANTHROPIC_API_KEY)
            self.model = settings.LLM_MODEL

        elif self.provider == "openrouter":
            if not settings.OPENROUTER_API_KEY:
                raise ValueError("OPENROUTER_API_KEY not set")
            self.model = settings.OPENROUTER_MODEL
            # Configure OpenAI-compatible client for OpenRouter
            self._client = OpenAI(
                api_key=settings.OPENROUTER_API_KEY,
                base_url="https://openrouter.ai/api/v1"
            )

        else:
            raise ValueError(f"Unknown provider: {self.provider}")

        return self._client

    async def generate(
        self,
        prompt: str,
        max_tokens: int = 1000,
        temperature: float = 0.3
    ) -> str:
        """Generate text completion"""

        client = self._get_client()

        if self.provider == "anthropic":
            message = client.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                temperature=temperature,
                messages=[{"role": "user", "content": prompt}]
            )
            return message.content[0].text

        elif self.provider == "openrouter":
            response = client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=max_tokens,
                temperature=temperature
            )
            return response.choices[0].message.content

    async def generate_json(
        self,
        prompt: str,
        max_tokens: int = 1000
    ) -> dict:
        """Generate JSON response"""
        import json
        import re

        response = await self.generate(
            prompt + "\n\nRespond with valid JSON only.",
            max_tokens=max_tokens,
            temperature=0.1
        )

        # 1) Direct parse
        try:
            return json.loads(response)
        except Exception:
            pass

        # 2) Parse fenced JSON blocks
        fenced_blocks = re.findall(r"```(?:json)?\s*([\s\S]*?)\s*```", response, flags=re.IGNORECASE)
        for block in fenced_blocks:
            block = block.strip()
            if not block:
                continue
            try:
                return json.loads(block)
            except Exception:
                pass

        # 3) Parse any balanced {...} candidate in the response
        candidates = []
        stack = 0
        start_idx = None
        for i, ch in enumerate(response):
            if ch == "{":
                if stack == 0:
                    start_idx = i
                stack += 1
            elif ch == "}":
                if stack > 0:
                    stack -= 1
                    if stack == 0 and start_idx is not None:
                        candidates.append(response[start_idx:i + 1])
                        start_idx = None

        for candidate in sorted(candidates, key=len, reverse=True):
            try:
                return json.loads(candidate)
            except Exception:
                continue

        # 4) One repair pass: convert raw output to strict JSON only
        repair_prompt = (
            "Convert the following text into valid JSON only.\n"
            "Return exactly one JSON object and no extra text.\n\n"
            f"TEXT:\n{response}"
        )
        repaired = await self.generate(repair_prompt, max_tokens=max_tokens, temperature=0.0)
        try:
            return json.loads(repaired)
        except Exception:
            pass

        for block in re.findall(r"```(?:json)?\s*([\s\S]*?)\s*```", repaired, flags=re.IGNORECASE):
            try:
                return json.loads(block.strip())
            except Exception:
                continue

        raise ValueError("Could not parse JSON from response")

# Global instance (lazy initialization)
llm_client = LLMClient()
