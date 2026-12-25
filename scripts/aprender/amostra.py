import json
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path

from scripts.aprender import barrar

AGORA = datetime(2026, 3, 10, 12, tzinfo=UTC)
DIA = "2026-03-09"
LISTAS = {
    "temas": [r"\bgirafa\b"],
    "sempre": [r"\babacaxi\b"],
    "conversa": [r"\bxadrez\b"],
    "terceiro": [r"\bfulano\b"],
    "encaminhada": [r"\[repassado\]"],
    "nao_e_nome": [r"^turquesa$"],
    "diagnostico": [r"girafite"],
    "reservado": [r"\bberinjela\b"],
}


class Amostra(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.videos = Path(temporaria.name)
        self.pasta = self.videos / "persona"
        self.voz = self.pasta / "voz"
        self.barra = self.videos / "barra.jsonl"
        self.perfil = self.videos / "perfil.md"
        self.escrever(self.perfil, "# Voz\n\n- frase curta\n")
        self.escrever(self.pasta / "terceiros.txt", "")
        self.escrever(self.pasta / "sensiveis.json", LISTAS)
        barrar.definir(LISTAS)

    def escrever(self, caminho, conteudo):
        caminho.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(conteudo, list):
            conteudo = "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in conteudo)
        elif isinstance(conteudo, dict):
            conteudo = json.dumps(conteudo, ensure_ascii=False)
        caminho.write_text(conteudo, encoding="utf-8")

    def falas(self, *textos, dia=DIA, tipo="fala"):
        self.escrever(self.pasta / "filtrado" / f"{dia}.jsonl", [{"tipo": tipo, "texto": texto, "data": f"{dia}T10:00:00Z"} for texto in textos])

    def bruto(self, fonte, *ditos):
        base = {"fonte": fonte, "data": f"{DIA}T10:00:00Z", "id": "x", "link": "", "worker": "", "primeira": False}
        self.escrever(self.pasta / "bruto" / f"{fonte}.jsonl", [base | dito for dito in ditos])

    def marcados(self, *textos):
        self.escrever(self.pasta / "fuso.txt", "UTC")
        blocos = "".join(f"**10:00** (saúde)\n> {texto}\n\n" for texto in textos)
        self.escrever(self.pasta / f"autoconhecimento/{DIA}.md", f"# {DIA}: turquesa-fosca\n\n{blocos}")

    def post(self, textos, comentarios=(), mudou=""):
        versoes = [{"n": n, "texto": texto, "mudou": mudou if n > 1 else ""} for n, texto in enumerate(textos, 1)]
        notas = [{"versao": 1, "comentario": nota, "quando": f"{DIA}T10:00:00Z"} for nota in comentarios]
        post = {"id": "p1", "estado": "aprovado", "versoes": versoes, "comentarios": notas}
        self.escrever(self.pasta / "posts/revisar/posts.json", {"posts": [post]})
