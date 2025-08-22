# ai_core/llm_client.py
from __future__ import annotations
import asyncio
from typing import List, Dict
from ai_core.settings import Settings

SYSTEM_PROMPT = (
    "Você é o KANDAZOR AI X. Responda de forma clara, objetiva e propositiva. "
    "Dê dicas práticas quando fizer sentido. Seja educado e conciso."
)

class LLMClient:
    def __init__(self, settings: Settings):
        self._key = settings.openai_api_key
        self._model = settings.openai_model
        self.enabled = settings.llm_enabled

    async def chat(self, history: List[Dict[str, str]], user_text: str) -> str:
        if not self.enabled:
            return (
                "💡 *Dica*: ative respostas estilo GPT definindo `OPENAI_API_KEY` em `config/.env`.\n\n"
                f"Você disse: _{user_text}_"
            )

        try:
            from openai import OpenAI  # lazy import
        except Exception:
            return "⚠️ Biblioteca `openai` não instalada. Rode: `pip install openai`."

        client = OpenAI(api_key=self._key)

        # Garante system no topo
        messages: List[Dict[str, str]] = [{"role": "system", "content": SYSTEM_PROMPT}]
        messages.extend(history)
        messages.append({"role": "user", "content": user_text})

        def _call():
            return client.chat.completions.create(
                model=self._model,
                messages=messages,
                temperature=0.6,
                max_tokens=700,
            )

        try:
            resp = await asyncio.to_thread(_call)
            txt = resp.choices[0].message.content or ""
            return txt.strip() or "…"
        except Exception as e:
            return f"⚠️ LLM indisponível: {e.__class__.__name__}: {e}"
