import re
from dataclasses import dataclass, field

LOCAL = re.compile(r"[a-z0-9!#$%&'*+/=?^_`{|}~-]+(\.[a-z0-9!#$%&'*+/=?^_`{|}~-]+)*")
DOMINIO = re.compile(r"([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,61}[a-z0-9]")
ORIGEM = re.compile(r"[a-z0-9-]{1,40}")
SEM_ORIGEM = "direct"


@dataclass(frozen=True)
class Inscricao:
    email: str = field(repr=False)
    pagina: str
    origem: str


def limpar_email(texto: object) -> str | None:
    if not isinstance(texto, str):
        return None
    email = texto.strip().lower()
    local, arroba, dominio = email.rpartition("@")
    if not arroba or len(email) > 254 or len(local) > 64:
        return None
    return email if LOCAL.fullmatch(local) and DOMINIO.fullmatch(dominio) else None


def limpar_origem(texto: object) -> str:
    return texto if isinstance(texto, str) and ORIGEM.fullmatch(texto) else SEM_ORIGEM
