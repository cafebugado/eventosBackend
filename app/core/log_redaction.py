"""Mascaramento de dados sensíveis nos logs.

Roda como processor do structlog, no ponto único de renderização, então vale para
logs do structlog e da stdlib, em todos os ambientes.
"""

import re
from typing import Any

from structlog.typing import EventDict, WrappedLogger

MASK = "***"

# Uma chave é sensível se o nome, em minúsculo, CONTÉM um destes trechos.
# Cobre variações como nova_senha, senha_atual, access_token, client_secret e
# SUPABASE_SERVICE_ROLE_KEY.
_SENSITIVE_KEY_PARTS = (
    "password",
    "senha",
    "token",
    "secret",
    "authorization",
    "apikey",
    "api_key",
    "cookie",
    "service_role",
)

# Mantém a 1ª letra e o domínio: fulano@dominio.com -> f***@dominio.com.
_EMAIL_RE = re.compile(
    r"([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*"  # 1ª letra + resto do usuário
    r"@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})"  # domínio
)


def _is_sensitive_key(key: object) -> bool:
    if not isinstance(key, str):
        return False
    lowered = key.lower()
    return any(part in lowered for part in _SENSITIVE_KEY_PARTS)


def mask_emails(text: str) -> str:
    return _EMAIL_RE.sub(rf"\1{MASK}@\2", text)


def _mask_value(value: Any) -> Any:
    if isinstance(value, str):
        return mask_emails(value)
    if isinstance(value, dict):
        return {k: MASK if _is_sensitive_key(k) else _mask_value(v) for k, v in value.items()}
    if isinstance(value, list | tuple | set):
        return type(value)(_mask_value(v) for v in value)
    return value


def mask_sensitive_data(_: WrappedLogger, __: str, event_dict: EventDict) -> EventDict:
    """Troca o valor de chaves sensíveis por ``***`` e mascara e-mails em strings.

    Percorre dicts, listas e tuplas aninhados. Outros objetos passam como estão:
    não logue objetos cujo ``repr`` contenha dado pessoal.
    """
    return {key: MASK if _is_sensitive_key(key) else _mask_value(value) for key, value in event_dict.items()}
