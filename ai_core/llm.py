from __future__ import annotations

import asyncio
from typing import List, Dict, Optional
from ai_core.settings import Settings

SYSTEM_PROMPT = (
    "Você é o KANDAZOR AI X. Responda de forma clara, objetiva e propositiva. "
    "Dê dicas práticas quando fizer sentido. Seja educado e conciso."
)

class LLMClient:
    """
    Cliente de LLM com fallback “didático” quando a IA não está habilitada.
    Usa Chat Completions do SDK OpenAI v1.x.
    """
    def __init__(self, settings: Settings):
        self._key: Optional[str] = settings.openai_api_key
        self._model: str = settings.openai_model
        self.enabled: bool = settings.llm_enabled
        self._client = None  # instanciado lazy

    def _ensure_client(self):
        """Instancia o cliente OpenAI sob demanda (lazy import)."""
        if self._client is not None:
            return
        if not self.enabled:
            return
        try:
            from openai import OpenAI  # type: ignore
        except Exception:
            # mantém desabilitado e explica ao usuário
            self.enabled = False
            return
        self._client = OpenAI(api_key=self._key)

    @staticmethod
    def _trim_history(history: List[Dict[str, str]], max_msgs: int = 20) -> List[Dict[str, str]]:
        """Mantém só as últimas N mensagens do histórico (sem o system)."""
        if max_msgs < 1:
            max_msgs = 1
        return history[-max_msgs:]

    async def chat(self, history: List[Dict[str, str]], user_text: str) -> str:
        """
        history: lista de mensagens no formato [{"role":"system|user|assistant","content":"..."}]
        """
        if not self.enabled:
            return (
                "💡 *Dica*: para respostas estilo GPT, configure OPENAI_API_KEY em config/.env.\n\n"
                f"Você disse: _{user_text}_\n\n"
                "Enquanto isso, posso: sugerir passos, organizar ideias, criar rascunhos e tutoriais. "
                "Diga o que você quer fazer e eu vou guiando!"
            )

        self._ensure_client()
        if self._client is None:
            return "⚠️ Biblioteca `openai` não instalada ou indisponível. Rode: `pip install -U openai`."

        # Monta mensagens (garante system no topo e histórico enxuto)
        trimmed = self._trim_history(history, max_msgs=20)
        messages: List[Dict[str, str]] = [{"role": "system", "content": SYSTEM_PROMPT}]
        messages.extend(trimmed)
        messages.append({"role": "user", "content": user_text})

        # Chamada síncrona → roda em thread para não travar o loop do Telegram
        def _call():
            return self._client.chat.completions.create(
                model=self._model,
                messages=messages,
                temperature=0.6,
                max_tokens=700,
            )

        try:
            resp = await asyncio.to_thread(_call)
            txt = (resp.choices[0].message.content or "").strip()
            return txt or "…"
        except Exception as e:
            # Erros comuns aqui: modelo inválido, quota excedida, rede, etc.
            return f"⚠️ LLM indisponível: {type(e).__name__}: {e}"
