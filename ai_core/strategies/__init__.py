# ai_core/strategies/__init__.py
from importlib import import_module

_REGISTRY = {
    "ma": "ai_core.strategies.ma",
    "rsi": "ai_core.strategies.rsi",
}

def get(name: str):
    name = (name or "").lower().strip()
    if name not in _REGISTRY:
        raise ValueError(f"Estratégia desconhecida: {name}")
    module = import_module(_REGISTRY[name])
    if not hasattr(module, "generate"):
        raise ValueError(f"Estratégia {name} não expõe função generate")
    return module.generate
