import io
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from types import SimpleNamespace
from unittest import mock

from scripts.video import cli, sessoes, sessoes_uso

ROTEIRO = {"cenas": {
    "9": {"nome": "Run", "falas": [{"texto": "Back in VS Code on my real repo. On the left the real folders."}]},
    "10": {"nome": "Answer", "falas": [{"texto": "The answer is here. The agent found candidates."}]},
}}
FALA_DA_9 = "Okay so back in VS Code on my real repo, on the left the real folders"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dados = os.path.join(self.tmp.name, "dados")
        os.makedirs(os.path.join(self.dados, "gravacao-p2-1812", "2026-12-18_10-00"))
        self.roteiro = os.path.join(self.tmp.name, "r.json")
        with open(self.roteiro, "w", encoding="utf-8") as arquivo:
            json.dump(ROTEIRO, arquivo)
        self.saida = os.path.join(self.tmp.name, "inv.json")
        self.textos = {}
        self.escutadas = []
        self.duracao = 50.0

    def escutar(self, arquivo, motor, inicio):
        self.escutadas.append((arquivo, inicio))
        dito = self.textos[os.path.basename(os.path.dirname(arquivo))]
        return dito[inicio // sessoes.SEGUNDOS_ESCUTADOS] if isinstance(dito, list) else dito

    def rodar(self, no_pc, copiar_pc=lambda nome, destino: None, copiar=True, cenas=None):
        def original(pasta):
            return os.path.join(pasta, "sf-v3.mp4")

        with mock.patch.object(sessoes, "escutar", self.escutar), mock.patch.object(sessoes, "original_da_sessao", original), \
                mock.patch.object(sessoes.inventario, "sondar", return_value={"duracao_s": self.duracao}):
            return sessoes.inventariar(self.roteiro, "2026-12-17", self.dados, self.saida, cenas, copiar, lambda desde: no_pc, copiar_pc, SimpleNamespace(obter=lambda: None))


class Classificacao(unittest.TestCase):
    def test_cena_so_conta_com_a_maior_parte_de_uma_frase_do_kit(self):
        assinadas = sessoes.assinaturas([{"cena": 9, "frase": t} for t in ["Back in VS Code on my real repo.", "Tiny one."]])
        self.assertEqual(sessoes.cenas_do_trecho(FALA_DA_9, assinadas)[0], [9])
        self.assertEqual(sessoes.cenas_do_trecho("just testing the audio", assinadas)[0], [])

    def test_frase_curta_demais_nao_assina_a_cena(self):
        self.assertEqual(sessoes.assinaturas([{"cena": 1, "frase": "Okay so."}]), {1: []})

    def test_cenas_pedidas_limitam_a_assinatura(self):
        frases = [{"cena": 1, "frase": "alpha bravo charlie"}, {"cena": 2, "frase": "delta echo foxtrot"}]
        self.assertEqual(list(sessoes.assinaturas(frases, {2})), [2])


class Inventario(Base):
    def test_sessao_que_so_o_pc_tem_e_copiada_e_a_cena_aparece(self):
        self.textos = {"2026-12-17_10-00": FALA_DA_9, "2026-12-18_10-00": "The answer is here, the agent found candidates"}

        def copiar(nome, destino):
            pasta = os.path.join(destino, nome)
            os.makedirs(pasta)
            return pasta

        inv = self.rodar(["2026-12-17_10-00", "2026-12-18_10-00"], copiar)
        self.assertEqual(inv["cenas"], {"9": ["2026-12-17_10-00"], "10": ["2026-12-18_10-00"]})
        self.assertTrue(inv["ok"])
        self.assertEqual(inv["faltando_na_vps"], [])
        self.assertTrue(os.path.isdir(os.path.join(self.dados, "gravacao-pc-1712", "2026-12-17_10-00")))
        self.assertEqual(inv["pc_mais_recente"], "2026-12-18_10-00")

    def test_pasta_que_nao_copia_vira_erro_com_a_cena_e_o_nome(self):
        self.textos = {"2026-12-18_10-00": "The answer is here, the agent found candidates"}
        inv = self.rodar(["2026-12-17_10-00", "2026-12-18_10-00"])
        self.assertFalse(inv["ok"])
        self.assertEqual(inv["cenas_sem_gravacao"], [9])
        texto = sessoes.resumo(inv)
        self.assertIn("erro: cena 9: nenhuma gravação encontrada; pastas do PC fora da VPS: 2026-12-17_10-00", texto)

    def test_sem_copiar_nao_chama_o_scp(self):
        copiar = mock.Mock()
        self.textos = {"2026-12-18_10-00": "nothing"}
        inv = self.rodar(["2026-12-17_10-00", "2026-12-18_10-00"], copiar, copiar=False)
        copiar.assert_not_called()
        self.assertEqual(inv["faltando_na_vps"], ["2026-12-17_10-00"])

    def test_sessao_sem_cena_e_desconhecida_e_nao_e_erro(self):
        self.textos = {"2026-12-18_10-00": "testing one two"}
        inv = self.rodar(["2026-12-18_10-00"], cenas={9})
        self.assertEqual(inv["desconhecidas"], ["2026-12-18_10-00"])
        self.assertEqual(inv["cenas_sem_gravacao"], [9])

    def test_sem_cena_nos_primeiros_90_s_olha_o_resto_e_para_na_primeira_janela_que_casa(self):
        self.duracao = 500.0
        self.textos = {"2026-12-18_10-00": ["warm up", "still nothing", FALA_DA_9, "never read", "never read", "never read"]}
        inv = self.rodar(["2026-12-18_10-00"])
        self.assertEqual(inv["cenas"]["9"], ["2026-12-18_10-00"])
        self.assertEqual([i for _, i in self.escutadas], [0, 90, 180])

    def test_sessao_curta_so_escuta_uma_janela(self):
        self.textos = {"2026-12-18_10-00": "nothing"}
        self.rodar(["2026-12-18_10-00"])
        self.assertEqual(len(self.escutadas), 1)

    def test_segunda_rodada_continua_de_onde_parou(self):
        self.duracao = 300.0
        self.textos = {"2026-12-18_10-00": ["nothing", "still", FALA_DA_9, "end"]}
        sessoes.escrever(self.rodar(["2026-12-18_10-00"], cenas={10}), self.saida)
        total = len(self.escutadas)
        self.assertEqual(total, 4)
        self.rodar(["2026-12-18_10-00"], cenas={10})
        self.assertEqual(len(self.escutadas), total)

    def test_lacuna_entre_parenteses_do_kit_nao_conta(self):
        assinadas = sessoes.assinaturas([{"cena": 10, "frase": "The agent found (the number you see) candidates today."}])
        self.assertEqual(assinadas[10], [{"agent", "found", "candidates", "today"}])
        self.assertEqual(sessoes.cenas_do_trecho("the agent found candidates today", assinadas)[0], [10])

    def test_segunda_rodada_reaproveita_a_escuta_guardada(self):
        self.textos = {"2026-12-18_10-00": FALA_DA_9}
        sessoes.escrever(self.rodar(["2026-12-18_10-00"]), self.saida)
        self.assertEqual(len(self.escutadas), 1)
        self.rodar(["2026-12-18_10-00"])
        self.assertEqual(len(self.escutadas), 1)

    def test_cache_antigo_com_trecho_ainda_vale(self):
        sessoes.escrever({"sessoes": [{"pasta": "2026-12-18_10-00", "trecho": FALA_DA_9, "duracao_s": 50.0}]}, self.saida)
        inv = self.rodar(["2026-12-18_10-00"])
        self.assertEqual(self.escutadas, [])
        self.assertEqual(inv["cenas"]["9"], ["2026-12-18_10-00"])

    def test_so_sessao_de_data_valida_entra_na_lista_do_pc(self):
        saida = "2026-12-17_10-00\nsf-v3 solto\n2026-12-16_09-00\n2026-12-18_10-00_2\n"
        executar = mock.Mock(return_value=subprocess.CompletedProcess([], 0, saida, ""))
        self.assertEqual(sessoes.listar_no_pc("2026-12-17", executar), ["2026-12-17_10-00", "2026-12-18_10-00_2"])
        self.assertIn("windows-pc", executar.call_args.args[0])

    def test_pc_fora_do_ar_levanta_erro(self):
        executar = mock.Mock(return_value=subprocess.CompletedProcess([], 255, "", "timed out"))
        with self.assertRaises(sessoes.ErroDeInventario):
            sessoes.listar_no_pc("2026-12-17", executar)

    def test_scp_so_le_do_pc(self):
        executar = mock.Mock(return_value=subprocess.CompletedProcess([], 0, "", ""))
        sessoes.copiar_do_pc("2026-12-17_10-00", os.path.join(self.tmp.name, "d"), executar)
        comando = executar.call_args.args[0]
        self.assertEqual(comando[0], "scp")
        self.assertTrue(comando[-2].startswith("windows-pc:"))


class Trava(Base):
    def gravar_inventario(self, **mudancas):
        inv = {"desde": "2026-12-17", "pc_mais_recente": "2026-12-18_10-00", "cenas": {"9": ["a"], "10": ["b"]}}
        inv.update(mudancas)
        sessoes.escrever(inv, self.saida)

    def recusa(self, no_pc=("2026-12-18_10-00",)):
        frases = [{"cena": 9, "frase": "x"}, {"cena": 10, "frase": "y"}]
        return sessoes.recusa_da_trava(self.saida, frases, lambda desde: list(no_pc))

    def test_sem_arquivo_recusa(self):
        self.assertIn("sem inventário", self.recusa())

    def test_inventario_em_dia_deixa_passar(self):
        self.gravar_inventario()
        self.assertIsNone(self.recusa())

    def test_sessao_nova_no_pc_recusa(self):
        self.gravar_inventario()
        self.assertIn("2026-12-18_10-00_2", self.recusa(("2026-12-18_10-00", "2026-12-18_10-00_2")))

    def test_cena_do_roteiro_sem_gravacao_recusa(self):
        self.gravar_inventario(cenas={"9": ["a"], "10": []})
        self.assertIn("cena 10", self.recusa())

    def test_pc_fora_do_ar_recusa(self):
        self.gravar_inventario()
        erro = sessoes.ErroDeInventario("sem ssh")
        self.assertIn("--sem-inventario", sessoes.recusa_da_trava(self.saida, [{"cena": 9}], mock.Mock(side_effect=erro)))


class Comandos(Base):
    def test_candidatas_sem_inventario_nem_a_opcao_recusa_com_2(self):
        palavras = os.path.join(self.tmp.name, "p.json")
        with open(palavras, "w", encoding="utf-8") as arquivo:
            json.dump([], arquivo)
        saida, erro = io.StringIO(), io.StringIO()
        with redirect_stdout(saida), redirect_stderr(erro):
            codigo = cli.main(["candidatas", self.roteiro, palavras])
        self.assertEqual(codigo, 2)
        self.assertIn("--inventario", erro.getvalue())

    def test_candidatas_com_sem_inventario_nao_consulta_o_pc(self):
        args = SimpleNamespace(sem_inventario=True, inventario=None)
        self.assertIsNone(sessoes_uso.recusa(args, self.roteiro))

    def test_comando_sai_com_1_quando_falta_cena_e_grava_o_json(self):
        self.textos = {"2026-12-18_10-00": "nothing"}
        args = SimpleNamespace(roteiro=self.roteiro, desde="2026-12-17", dados=self.dados, saida=self.saida, cenas="9-10", sem_copiar=True)
        with redirect_stdout(io.StringIO()), mock.patch.object(sessoes, "listar_no_pc", return_value=["2026-12-17_10-00", "2026-12-18_10-00"]), \
                mock.patch.object(sessoes, "escutar", self.escutar), mock.patch.object(sessoes.inventario, "sondar", return_value={"duracao_s": 1.0}), \
                mock.patch.object(sessoes, "original_da_sessao", lambda p: os.path.join(p, "x.mp4")), mock.patch.object(sessoes, "MotorTardio"):
            codigo = sessoes_uso.comando(args, lambda texto, destino: destino.write(texto + "\n"))
        self.assertEqual(codigo, 1)
        self.assertTrue(os.path.isfile(self.saida))
        self.assertEqual(sessoes_uso.ler_cenas("9-10,12"), {9, 10, 12})
