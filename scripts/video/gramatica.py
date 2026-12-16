import re

from scripts.video.fala import normalizar

REGRAS = {
    "plural + has/is": r"\b(files|checks|modules|things|callers|agents|candidates|tests|prs|pull requests|steps)\s+(has|is)\b",
    "by agent sem artigo": r"\bby agent\b",
    "3a pessoa sem s": (
        r"\b((the|your|an|a|this|that|each|my) agent|it|this pr|(the|this|a) (deep |shallow )?module|the skill|he|she)"
        r"\s+(read|take|go|need|want|find|open|work|pay|have|do|make|give|know|run|write|show|handle|require|pass"
        r"|search|guess|jump)\b"
    ),
    "-s em sujeito plural": r"\b(people|agents|they|we|you|callers|modules)\s+(thinks|needs|goes|makes|finds|opens|searches|wants|knows|costs)\b",
    "a/an trocado": r"\ba (interface|implementation|agent|error|issue|idea|advice|api|extra|entire|open|easy|example|exact|explanation|import)\b",
    "dupla negacao": r"\b(not|doesn't|does not|don't) (cost|have|need|want|know)\b[^.?]{0,25}\bno (attention|time|guess)",
    "every pr be sem to": r"\bevery (pr|pull request)\s+be\b",
    "can't/cannot": r"\bcan'?t\b",
}
PADROES = {nome: re.compile(padrao) for nome, padrao in REGRAS.items()}


def texto_normalizado(palavras):
    return " ".join(normalizar(p["palavra"]) for p in palavras)


def contar(grupos):
    textos = [texto_normalizado(g) for g in grupos]
    return {nome: sum(len(padrao.findall(t)) for t in textos) for nome, padrao in PADROES.items()}


def por_mil_palavras(grupos):
    total = sum(len(g) for g in grupos)
    achados = sum(contar(grupos).values())
    return round(1000 * achados / total, 1) if total else None
