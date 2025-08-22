# ai_core/settings.py
from __future__ import annotations

import os
import re
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional

from dotenv import load_dotenv

# -----------------------------------------------------------------------------
# LOG
# -----------------------------------------------------------------------------
log = logging.getLogger("kandazor.settings")

# -----------------------------------------------------------------------------
# MODELO DE CONFIG
# -----------------------------------------------------------------------------
@dataclass(frozen=True)
class Settings:
    # Telegram
    telegram_bot_token: str
    admin_chat_id: int | None

    # LLM
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    llm_enabled: bool = False

    # META (diagnóstico)
    env_files_loaded: tuple[Path, ...] = ()

    # ----------------------------- helpers -----------------------------------
    def masked(self) -> "Settings":
        """Versão com segredos mascarados (para logs/print)."""
        def _mask(s: Optional[str], show: int = 6) -> Optional[str]:
            if not s:
                return s
            if len(s) <= show + 4:
                return "*" * len(s)
            return s[:show] + "…" + "*" * (len(s) - show - 1)
        return Settings(
            telegram_bot_token=_mask(self.telegram_bot_token, 8) or "",
            admin_chat_id=self.admin_chat_id,
            openai_api_key=_mask(self.openai_api_key, 4) if self.openai_api_key else None,
            openai_model=self.openai_model,
            llm_enabled=self.llm_enabled,
            env_files_loaded=self.env_files_loaded,
        )

    def diagnostics(self) -> str:
        envs = "\n".join(f"  - {p}" for p in self.env_files_loaded) or "  (nenhum .env carregado)"
        m = self.masked()
        return (
            "⚙️  KANDAZOR AI X – Diagnóstico de Settings\n"
            f"- TELEGRAM_BOT_TOKEN: {m.telegram_bot_token}\n"
            f"- ADMIN_CHAT_ID     : {m.admin_chat_id}\n"
            f"- OPENAI_API_KEY    : {m.openai_api_key}\n"
            f"- OPENAI_MODEL      : {m.openai_model}\n"
            f"- LLM_ENABLED       : {m.llm_enabled}\n"
            "- .env carregados   :\n" + envs
        )

# -----------------------------------------------------------------------------
# BUSCA E CARGA DE .env
# -----------------------------------------------------------------------------
_ENV_CACHE: Settings | None = None

# Ordem de prioridade (último vence): local > padrão, raiz > cwd
_ENV_CANDIDATES_ORDERED: tuple[str, ...] = (
    "config/.env.local",
    "config/.env",
    ".env.local",
    ".env",
)

_PROJECT_ROOT_MARKERS = {"pyproject.toml", "requirements.txt", ".git", "README.md"}

def _discover_project_root(start: Path) -> Path:
    """Sobe diretórios até achar um 'root' plausível do projeto."""
    cur = start
    while True:
        if any((cur / m).exists() for m in _PROJECT_ROOT_MARKERS) and (cur / "config").exists():
            return cur
        if cur.parent == cur:
            # chegou na raiz do disco
            return start
        cur = cur.parent

def _iter_candidate_paths() -> list[Path]:
    here = Path(__file__).resolve()
    root = _discover_project_root(here.parent)
    cwd = Path.cwd()

    def expand(base: Path) -> Iterable[Path]:
        for rel in _ENV_CANDIDATES_ORDERED:
            yield (base / rel)

    # Prioridade: root(local, padrão) -> cwd(local, padrão)
    seen: set[Path] = set()
    paths: list[Path] = []
    for p in [*expand(root), *expand(cwd)]:
        if p not in seen and p.is_file():
            seen.add(p)
            paths.append(p)
    return paths

def _load_env_chain() -> tuple[Path, ...]:
    """
    Carrega múltiplos .env na ordem de prioridade.
    O último chamado com override=True sobrescreve valores anteriores.
    Retorna a lista na ordem em que foram aplicados.
    """
    loaded: list[Path] = []
    candidates = _iter_candidate_paths()
    if not candidates:
        # Sem .env – segue apenas variáveis do SO
        log.info("Nenhum .env encontrado; usando apenas variáveis de ambiente do sistema.")
        return tuple()

    # Carrega na ordem listada, com override=True para que os últimos vençam
    for p in candidates:
        load_dotenv(dotenv_path=p, override=True, encoding="utf-8")
        loaded.append(p)
    log.info("Arquivos .env carregados (último vence): %s", " > ".join(str(p) for p in loaded))
    return tuple(loaded)

# -----------------------------------------------------------------------------
# VALIDADORES E PARSERS
# -----------------------------------------------------------------------------
_RE_TG_TOKEN = re.compile(r"^\d{6,12}:[A-Za-z0-9_-]{30,}$")  # formato BotFather típico
_RE_OPENAI = re.compile(r"^sk-[A-Za-z0-9]{20,}$")            # formato comum de chave OpenAI

def _require(var: str, value: Optional[str]) -> str:
    v = (value or "").strip()
    if not v:
        raise RuntimeError(
            f"{var} ausente/inválido. Defina em config/.env. "
            f"Ex.: {var}=1234567890:ABCdef_... (sem aspas)"
        )
    return v

def _validate_telegram_token(tok: str) -> str:
    t = _require("TELEGRAM_BOT_TOKEN", tok)
    if "..." in t or not _RE_TG_TOKEN.match(t) or len(t) < 40 or ":" not in t:
        raise RuntimeError(
            "TELEGRAM_BOT_TOKEN inválido (curto/placeholder). "
            "Copie o token completo do @BotFather, sem aspas e sem '...'."
        )
    return t

def _parse_admin(val: Optional[str]) -> int | None:
    v = (val or "").strip()
    if not v:
        return None
    try:
        return int(v)
    except ValueError:
        log.warning("ADMIN_CHAT_ID='%s' inválido; ignorando.", v)
        return None

def _validate_openai_key(k: Optional[str]) -> Optional[str]:
    if not k:
        return None
    v = k.strip()
    # Aceita chaves novas e de sessão (se desejar, relaxe a regex)
    if not (v.startswith("sk-") or v.startswith("sess-")):
        log.warning("OPENAI_API_KEY não parece no formato esperado (sk-…/sess-…); seguindo mesmo assim.")
    return v

# -----------------------------------------------------------------------------
# API PÚBLICA
# -----------------------------------------------------------------------------
def get_settings(force_reload: bool = False) -> Settings:
    """Obtém Settings cacheado; use force_reload=True para recarregar .env."""
    global _ENV_CACHE
    if _ENV_CACHE is not None and not force_reload:
        return _ENV_CACHE

    loaded = _load_env_chain()

    tg_token = _validate_telegram_token(os.getenv("TELEGRAM_BOT_TOKEN"))
    admin = _parse_admin(os.getenv("ADMIN_CHAT_ID"))
    openai_key = _validate_openai_key(os.getenv("OPENAI_API_KEY"))
    openai_model = (os.getenv("OPENAI_MODEL") or "gpt-4o-mini").strip()
    llm_enabled = bool(openai_key)

    _ENV_CACHE = Settings(
        telegram_bot_token=tg_token,
        admin_chat_id=admin,
        openai_api_key=openai_key,
        openai_model=openai_model,
        llm_enabled=llm_enabled,
        env_files_loaded=loaded,
    )
    # Log mínimo (mascarado)
    log.info(_ENV_CACHE.masked().diagnostics().replace("\n", " | "))
    return _ENV_CACHE

def force_reload() -> Settings:
    """Limpa cache e recarrega .env (útil em testes/REPL)."""
    return get_settings(force_reload=True)
