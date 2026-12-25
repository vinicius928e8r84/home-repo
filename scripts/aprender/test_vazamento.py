import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.aprender.amostra import LISTAS

REPO = Path(__file__).resolve().parents[2]
REAL = "turquesa voa baixo sobre o farol"
CURTA = "girafa lilás"


class Vazamento(unittest.TestCase):
    def setUp(self):
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.casa, self.repo = Path(pasta.name) / "casa", Path(pasta.name) / "repo"
        self.persona = self.casa / "video-dados/persona"
        self.escrever(self.persona / "bruto/whatsapp.jsonl", [{"texto": REAL}, {"texto": CURTA}])
        self.escrever(self.persona / "sensiveis.json", LISTAS | {"das_conversas": [r"\bberinjela\b"]})
        self.escrever(self.persona / "terceiros.txt", "Sicrana\n")
        shutil.copytree(REPO / "scripts", self.repo / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(REPO / ".githooks", self.repo / ".githooks")
        self.git("init", "-q")
        self.commitar("inicio", "base", sem_gancho=True)
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")

    def escrever(self, arquivo, dados):
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(dados, list):
            dados = "".join(json.dumps(linha, ensure_ascii=False) + "\n" for linha in dados)
        arquivo.write_text(dados if isinstance(dados, str) else json.dumps(dados), encoding="utf-8")

    def git(self, *args):
        limpo = {nome: valor for nome, valor in os.environ.items() if not nome.startswith("GIT_")}
        limpo |= {"HOME": str(self.casa), "GIT_CONFIG_NOSYSTEM": "1", "PYTHONDONTWRITEBYTECODE": "1"}
        nome = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
        return subprocess.run(["git", *nome, *args], cwd=self.repo, env=limpo, capture_output=True, text=True)

    def commitar(self, mensagem, conteudo, onde="scripts/aprender/nota.md", sem_gancho=False):
        self.escrever(self.repo / onde, conteudo + "\n")
        self.git("add", "-A")
        gancho = "/dev/null" if sem_gancho else ".githooks"
        return self.git("-c", f"core.hooksPath={gancho}", "commit", "-q", "-m", mensagem)

    def test_recusa_frase_nome_e_vocabulario_das_conversas(self):
        for conteudo, tipo in (
            (f"antes {REAL} depois", "frase de mensagem real"),
            (f'x = "{CURTA}"', "frase de mensagem real"),
            ("vi a Sicrana", "nome de terceiro"),
            ("uma berinjela", "vocabulário das conversas"),
        ):
            with self.subTest(tipo=tipo, conteudo=conteudo):
                feito = self.commitar("nota", conteudo)
                self.assertNotEqual(feito.returncode, 0)
                self.assertIn(f"scripts/aprender/nota.md:1: {tipo}", feito.stderr)

    def test_recusa_frase_real_na_mensagem_do_commit(self):
        feito = self.commitar(REAL, "conteúdo inventado")
        self.assertNotEqual(feito.returncode, 0)
        self.assertIn("mensagem do commit:1", feito.stderr)

    def test_texto_inventado_passa(self):
        feito = self.commitar("nota", "conteúdo inventado")
        self.assertEqual(feito.returncode, 0, feito.stderr)

    def test_branch_que_nao_toca_o_codigo_da_voz_nao_e_conferida(self):
        self.assertEqual(self.commitar("nota", REAL, onde="outro.md").returncode, 0)

    def test_sem_lista_ou_sem_mensagens_o_commit_para(self):
        self.escrever(self.persona / "sensiveis.json", LISTAS)
        self.assertNotEqual(self.commitar("nota", "conteúdo inventado").returncode, 0)
        self.escrever(self.persona / "sensiveis.json", LISTAS | {"das_conversas": ["berinjela"]})
        (self.persona / "bruto/whatsapp.jsonl").unlink()
        self.assertNotEqual(self.commitar("nota", "outro inventado").returncode, 0)


if __name__ == "__main__":
    unittest.main()
