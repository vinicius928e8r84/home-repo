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
DA_IA = "o pinguim coleciona selos antigos"
DO_LAVISH = "uma bicicleta verde atravessou nuvens"
DA_MESA = "três marmotas dançam no telhado"
INVENTADO = "conteúdo inventado"
SEM_GANCHO = ("core.hooksPath=/dev/null",)


class Vazamento(unittest.TestCase):
    def setUp(self):
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.casa, self.repo = Path(pasta.name) / "casa", Path(pasta.name) / "repo"
        self.persona = self.casa / "video-dados/persona"
        self.mesa = self.casa / "home-repo/state/crew/_mesa/conversa-do-dono.jsonl"
        self.escrever(self.persona / "bruto/whatsapp.jsonl", [{"texto": REAL}, {"texto": CURTA}])
        self.escrever(self.persona / "bruto/ia.jsonl", [{"texto": DA_IA}])
        self.escrever(self.persona / "bruto/lavish.jsonl", [{"texto": DO_LAVISH}])
        self.escrever(self.mesa, [{"resposta": DA_MESA}])
        self.escrever(self.persona / "sensiveis.json", LISTAS | {"das_conversas": [r"\bberinjela\b"]})
        self.escrever(self.persona / "terceiros.txt", "Sicrana\n")
        shutil.copytree(REPO / "scripts", self.repo / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(REPO / ".githooks", self.repo / ".githooks")
        self.git("init", "-q")
        self.commitar("inicio", "base", config=SEM_GANCHO)
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")

    def escrever(self, arquivo, dados):
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(dados, list):
            dados = "".join(json.dumps(linha, ensure_ascii=False) + "\n" for linha in dados)
        arquivo.write_text(dados if isinstance(dados, str) else json.dumps(dados), encoding="utf-8")

    def git(self, *args):
        limpo = {nome: valor for nome, valor in os.environ.items() if not nome.startswith("GIT_")}
        limpo["PATH"] = f"{self.casa / 'bin'}{os.pathsep}{limpo['PATH']}"
        limpo |= {"HOME": str(self.casa), "GIT_CONFIG_NOSYSTEM": "1", "PYTHONDONTWRITEBYTECODE": "1"}
        nome = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
        return subprocess.run(["git", *nome, *args], cwd=self.repo, env=limpo, capture_output=True, text=True)

    def commitar(self, mensagem, conteudo, onde="scripts/aprender/nota.md", config=()):
        self.escrever(self.repo / onde, conteudo + "\n")
        self.git("add", "-A")
        opcoes = [opcao for par in ("core.hooksPath=.githooks", *config) for opcao in ("-c", par)]
        return self.git(*opcoes, "commit", "-q", "-m", mensagem)

    def recusado(self, feito, trecho):
        self.assertNotEqual(feito.returncode, 0, feito.stderr)
        self.assertIn(trecho, feito.stderr)
        self.assertNotIn("Traceback", feito.stderr)

    def aceito(self, feito, aviso=""):
        self.assertEqual(feito.returncode, 0, feito.stderr)
        self.assertIn(aviso, feito.stderr)
        self.assertNotIn("Traceback", feito.stderr)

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
        self.aceito(self.commitar("nota", INVENTADO))

    def test_branch_que_nao_toca_o_codigo_da_voz_nao_e_conferida(self):
        self.aceito(self.commitar("nota", REAL, onde="outro.md"))

    def test_confere_ia_lavish_e_mesa(self):
        for frase in (DA_IA, DO_LAVISH, DA_MESA):
            with self.subTest(frase=frase):
                self.recusado(self.commitar("nota", frase), "frase de mensagem real")

    def test_arquivo_privado_que_falta_recusa_dizendo_qual(self):
        for arquivo, trecho in (
            ("terceiros.txt", "falta terceiros.txt"),
            ("bruto/whatsapp.jsonl", "falta bruto/whatsapp.jsonl"),
            ("bruto/ia.jsonl", "falta bruto/ia.jsonl"),
            ("bruto/lavish.jsonl", "falta bruto/lavish.jsonl"),
            ("sensiveis.json", "sensiveis.json sem"),
        ):
            with self.subTest(arquivo=arquivo):
                caminho = self.persona / arquivo
                guardado = caminho.read_bytes()
                caminho.unlink()
                self.recusado(self.commitar("nota", INVENTADO), trecho)
                caminho.write_bytes(guardado)

    def test_lista_vazia_recusa(self):
        self.escrever(self.persona / "terceiros.txt", "\n")
        self.recusado(self.commitar("nota", INVENTADO), "falta terceiros.txt")
        self.escrever(self.persona / "terceiros.txt", "Sicrana\n")
        self.escrever(self.persona / "sensiveis.json", LISTAS | {"das_conversas": []})
        self.recusado(self.commitar("nota", INVENTADO), "sem das_conversas")

    def test_linha_partida_no_acervo_nao_atrapalha(self):
        with open(self.persona / "bruto/ia.jsonl", "a", encoding="utf-8") as arquivo:
            arquivo.write('{"texto": "parti\n')
        self.aceito(self.commitar("nota", INVENTADO))

    def test_mensagem_que_comeca_com_cerquilha_e_conferida(self):
        self.recusado(self.commitar(f"# {REAL}", INVENTADO), "mensagem do commit:1")

    def test_comentario_do_editor_que_o_git_apaga_nao_conta(self):
        editor = self.casa / "editor.sh"
        self.escrever(editor, f"printf 'titulo\\n# {REAL}\\n' > \"$1\"\n")
        self.escrever(self.repo / "scripts/aprender/nota.md", INVENTADO)
        self.git("add", "-A")
        self.aceito(self.git("-c", "core.hooksPath=.githooks", "-c", f"core.editor=sh {editor}", "commit", "-q"))

    def test_sem_origin_main_confere_e_avisa(self):
        self.git("update-ref", "-d", "refs/remotes/origin/main")
        self.aceito(self.commitar("nota", INVENTADO, onde="outro.md"), "sem origin/main")
        self.recusado(self.commitar("nota", REAL), "frase de mensagem real")

    def test_merge_nao_confere_o_que_veio_do_outro_lado(self):
        self.git("checkout", "-q", "-b", "voz")
        self.commitar("nota", INVENTADO)
        self.git("checkout", "-q", "-b", "principal", "HEAD~1")
        self.commitar("de fora", REAL, onde="scripts/outro.md", config=SEM_GANCHO)
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("checkout", "-q", "voz")
        self.assertEqual(self.git("merge", "-q", "--no-commit", "--no-ff", "principal").returncode, 0)
        self.aceito(self.git("-c", "core.hooksPath=.githooks", "commit", "-q", "-m", "junta"))

    def test_juntar_branch_mais_velha_so_confere_o_que_a_main_nao_tem(self):
        self.commitar("de fora", REAL, onde="scripts/outro.md", config=SEM_GANCHO)
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("checkout", "-q", "-b", "velha", "HEAD~1")
        self.commitar("nota", INVENTADO, config=SEM_GANCHO)
        self.git("checkout", "-q", "-b", "nova", "origin/main")
        self.assertEqual(self.git("merge", "-q", "--no-commit", "--no-ff", "velha").returncode, 0)
        self.recusado(self.commitar("junta", f"{INVENTADO}\n{REAL}"), "scripts/aprender/nota.md:2: frase de mensagem real")
        self.aceito(self.commitar("junta", INVENTADO))

    def branch_antiga(self, conteudo, onde="scripts/outro.md"):
        self.commitar("a main anda", INVENTADO, onde="scripts/aprender/da-main.md", config=SEM_GANCHO)
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("checkout", "-q", "-b", "velha", "HEAD~1")
        self.commitar("da velha", conteudo, onde=onde, config=SEM_GANCHO)

    def juntar(self, em, outra):
        self.git("checkout", "-q", *em)
        self.git("merge", "-q", "--no-commit", "--no-ff", outra)

    def test_frase_que_so_existe_no_lado_que_chega_e_recusada(self):
        self.branch_antiga(REAL)
        self.juntar(("-b", "nova", "origin/main"), "velha")
        self.recusado(self.commitar("junta", INVENTADO), "scripts/outro.md:1: frase de mensagem real")

    def test_conflito_resolvido_com_a_linha_que_chega_e_recusado(self):
        self.branch_antiga(REAL, onde="scripts/aprender/da-main.md")
        self.juntar(("-b", "nova", "origin/main"), "velha")
        self.recusado(self.commitar("junta", REAL, onde="scripts/aprender/da-main.md"), "scripts/aprender/da-main.md:1: frase de mensagem real")

    def test_sem_origin_main_a_juncao_confere_os_dois_lados(self):
        self.branch_antiga(REAL)
        self.juntar(("-b", "nova", "origin/main"), "velha")
        self.git("update-ref", "-d", "refs/remotes/origin/main")
        self.recusado(self.commitar("junta", INVENTADO), "scripts/outro.md:1: frase de mensagem real")

    def test_trazer_a_main_nao_conta_a_mudanca_dela_como_da_branch(self):
        self.branch_antiga(REAL)
        self.juntar(("velha",), "origin/main")
        self.aceito(self.git("-c", "core.hooksPath=.githooks", "commit", "-q", "-m", "junta"))
        self.aceito(self.commitar("segue fora da area", INVENTADO, onde="scripts/outro.md"))

    def test_contagem_de_um_digito_nao_e_frase_mas_numero_comprido_e(self):
        self.escrever(self.persona / "bruto/ia.jsonl", [{"texto": "gavetas 1, 2, 3, 4"}, {"texto": "ramal 55 11 90000 1234"}])
        self.aceito(self.commitar("c", "parte: [1, 2, 3, 4]"))
        self.recusado(self.commitar("c", "gavetas 1, 2, 3"), "nota.md:1: frase de mensagem real")
        self.recusado(self.commitar("c", "55 11 90000 1234"), "nota.md:1: frase de mensagem real")

    def test_linha_ja_publicada_na_branch_que_chega_continua_recusada(self):
        self.branch_antiga(REAL)
        self.git("update-ref", "refs/remotes/origin/velha", "velha")
        self.juntar(("-b", "nova", "origin/main"), "velha")
        self.recusado(self.commitar("junta", INVENTADO), "scripts/outro.md:1: frase de mensagem real")

    def test_sem_os_dados_privados_passa_dizendo_que_nao_conferiu(self):
        shutil.rmtree(self.persona)
        self.aceito(self.commitar("nota", REAL), "não conferido: sem os dados privados")

    def test_python_ausente_ou_antigo_nao_trava(self):
        falso = self.casa / "bin/python3"
        self.escrever(falso, "#!/bin/sh\nexit 49\n")
        falso.chmod(0o755)
        self.aceito(self.commitar("nota", REAL), "não conferido: sem Python")

    def test_desliga_so_a_trava_com_uma_linha(self):
        desligada = ("aprender.travaVazamento=false",)
        self.aceito(self.commitar("nota", REAL, config=desligada), "não conferido: trava desligada")


if __name__ == "__main__":
    unittest.main()
