import io
import os
import signal
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import decodificacao

L, A, TAXA = 6, 4, 10


def quadro(k):
    import numpy as np

    return (np.arange(L * A, dtype=np.uint8).reshape(A, L) + k).astype(np.uint8)


LIMITE_S = 20


def travou(*_):
    raise AssertionError(f"o teste passou de {LIMITE_S} s: o leitor travou")


class Atrasado(io.BufferedReader):
    def __init__(self, caminho, falhar_em):
        super().__init__(io.FileIO(caminho))
        self.falhar_em, self.falhou = falhar_em, False

    def read(self, n=-1):
        if not self.falhou and self.tell() == self.falhar_em:
            self.falhou = True
            return b""
        return super().read(n)


@exige_numpy
class Compartilhada(unittest.TestCase):
    def setUp(self):
        signal.signal(signal.SIGALRM, travou)
        signal.alarm(LIMITE_S)
        self.addCleanup(signal.alarm, 0)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.pasta = os.path.join(self.tmp.name, "cache")
        self.video = os.path.join(self.tmp.name, "v.mp4")
        Path(self.video).write_bytes(b"video")
        self.decodificacoes = []
        self.total = 7

    def direto(self, video, taxa, inicio=0.0):
        self.decodificacoes.append(inicio)
        for j in range(round(inicio * taxa), self.total):
            yield j - round(inicio * taxa), quadro(j)

    def fluxo(self, direto=None, taxa=TAXA, largura=L):
        return decodificacao.Fluxo(direto or self.direto, self.video, taxa, self.pasta, largura, A)

    def escrever(self, direto=None):
        with mock.patch.object(decodificacao, "espaco_basta", return_value=True):
            return decodificacao.escrever_e_repartir(self.fluxo(direto))

    def seguir(self, inicio=0.0):
        return decodificacao.seguir(self.fluxo(), inicio)

    def arquivos(self, sufixo):
        return list(Path(self.pasta).glob(f"cinza-*{sufixo}"))

    def test_quem_chega_primeiro_decodifica_e_os_outros_leem_o_arquivo_sem_decodificar(self):
        primeiro = list(self.escrever())
        self.assertEqual(self.decodificacoes, [0.0])
        self.assertEqual(len(self.arquivos(".gray")), 1)
        self.assertEqual(self.arquivos(".trava") + self.arquivos(".parcial"), [])
        lidos = list(self.seguir())
        self.assertEqual(self.decodificacoes, [0.0])
        self.assertEqual([k for k, _ in lidos], list(range(7)))
        for (k, a), (_, b), (_, c) in zip(primeiro, lidos, ((j, quadro(j)) for j in range(7))):
            self.assertTrue((a == b).all() and (b == c).all(), k)

    def test_ler_a_partir_de_um_quadro_devolve_a_numeracao_do_arquivo(self):
        list(self.escrever())
        lidos = list(self.seguir(0.3))
        self.assertEqual([k for k, _ in lidos], [3, 4, 5, 6])
        self.assertTrue((lidos[0][1] == quadro(3)).all())

    def test_o_segundo_processo_segue_o_arquivo_enquanto_o_primeiro_ainda_escreve(self):
        liberar = threading.Event()

        def devagar(video, taxa, inicio=0.0):
            self.decodificacoes.append(inicio)
            for j in range(self.total):
                if j == 4:
                    liberar.wait(5)
                yield j, quadro(j)

        escritor = self.escrever(devagar)
        achados = []
        fio = threading.Thread(target=lambda: achados.extend(k for k, _ in escritor))
        fio.start()
        for _ in range(100):
            if self.arquivos(".parcial") and self.arquivos(".parcial")[0].stat().st_size >= 4 * L * A:
                break
            time.sleep(0.02)
        seguidor = self.seguir()
        vistos = [next(seguidor)[0] for _ in range(4)]
        self.assertEqual(vistos, [0, 1, 2, 3])
        liberar.set()
        resto = [k for k, _ in seguidor]
        fio.join()
        self.assertEqual(vistos + resto, list(range(7)))
        self.assertEqual(self.decodificacoes, [0.0])

    def test_o_leitor_que_chega_ao_fim_antes_do_escritor_nao_pula_nem_repete_quadro(self):
        list(self.escrever())
        final = self.arquivos(".gray")[0]
        leitor = decodificacao.lendo(self.fluxo(), Atrasado(final, 5 * L * A), 0)
        lidos = list(leitor)
        self.assertEqual([k for k, _ in lidos], list(range(7)))
        for k, q in lidos:
            self.assertTrue((q == quadro(k)).all(), k)

    def test_terminou_nao_deixa_o_leitor_um_quadro_adiante(self):
        list(self.escrever())
        final = self.arquivos(".gray")[0]
        with open(final, "rb") as arquivo:
            arquivo.seek(5 * L * A)
            self.assertFalse(decodificacao.terminou(arquivo, 5, L * A, final))
            self.assertEqual(arquivo.tell(), 5 * L * A)
            self.assertTrue(decodificacao.terminou(arquivo, 7, L * A, final))
            self.assertIsNone(decodificacao.terminou(arquivo, 5, L * A, final.with_suffix(".nao")))

    def test_arquivo_final_com_cauda_incompleta_termina_sem_girar(self):
        list(self.escrever())
        final = self.arquivos(".gray")[0]
        with open(final, "ab") as arquivo:
            arquivo.write(b"x" * 7)
        self.assertEqual([k for k, _ in self.seguir()], list(range(7)))

    def test_a_gravacao_e_a_leitura_devolvem_o_cache_de_arquivo_ao_sistema_a_cada_lote(self):
        with mock.patch.object(decodificacao, "LOTE", 2), mock.patch("os.posix_fadvise") as soltar:
            list(self.escrever())
            gravou = soltar.call_count
            list(self.seguir())
        self.assertEqual(gravou, 3)
        self.assertEqual(soltar.call_count, 6)
        self.assertTrue(all(c.args[3] == os.POSIX_FADV_DONTNEED for c in soltar.call_args_list))

    def test_mutante_arquivo_incompleto_nunca_vira_o_final(self):
        escritor = self.escrever()
        next(escritor)
        next(escritor)
        escritor.close()
        self.assertEqual(self.arquivos(".gray"), [])
        self.assertEqual(self.arquivos(".parcial"), [])
        self.assertEqual(self.arquivos(".trava"), [])

    def test_mutante_decodificacao_que_quebra_nao_deixa_final(self):
        def quebra(video, taxa, inicio=0.0):
            yield 0, quadro(0)
            raise RuntimeError("ffmpeg caiu")

        with self.assertRaises(RuntimeError):
            list(self.escrever(quebra))
        self.assertEqual(self.arquivos(".gray") + self.arquivos(".trava"), [])

    def test_escritor_que_morreu_no_meio_faz_o_seguidor_decodificar_o_resto(self):
        escritor = self.escrever()
        next(escritor)
        next(escritor)
        parcial = self.arquivos(".parcial")[0]
        trava = self.arquivos(".trava")[0]
        trava.write_text("999999999", encoding="utf-8")
        seguidor = self.seguir()
        inicio = time.monotonic()
        lidos = [(k, q.copy()) for k, q in seguidor]
        self.assertLess(time.monotonic() - inicio, 5)
        escritor.close()
        self.assertEqual([k for k, _ in lidos], list(range(7)))
        self.assertTrue(all((q == quadro(k)).all() for k, q in lidos))
        self.assertEqual(self.decodificacoes, [0.0, 0.2])
        self.assertFalse(parcial.exists())

    def test_escritor_vivo_mas_parado_nao_prende_o_seguidor_para_sempre(self):
        escritor = self.escrever()
        next(escritor)
        next(escritor)
        with mock.patch.object(decodificacao, "PARADO_S", 0.3):
            lidos = [k for k, _ in self.seguir()]
        escritor.close()
        self.assertEqual(lidos, list(range(7)))
        self.assertEqual(self.decodificacoes, [0.0, 0.2])

    def test_so_um_escritor_por_vez(self):
        primeiro = self.escrever()
        self.assertIsNotNone(primeiro)
        self.assertIsNone(self.escrever())
        primeiro.close()

    def test_trava_de_processo_morto_e_retomada(self):
        self.escrever().close()
        Path(self.arquivos(".trava")[0] if self.arquivos(".trava") else Path(self.pasta) / "x").unlink(missing_ok=True)
        final_trava = self.fluxo().caminhos()[2]
        final_trava.write_text("999999999", encoding="utf-8")
        outro = self.escrever()
        self.assertIsNotNone(outro)
        outro.close()

    def test_mutante_disco_sem_espaco_decodifica_direto_sem_gravar(self):
        with mock.patch.object(decodificacao, "espaco_basta", return_value=False):
            self.assertIsNone(decodificacao.escrever_e_repartir(self.fluxo()))
        self.assertEqual(os.listdir(self.pasta), [])

    def test_mutante_quem_comeca_no_meio_nao_segue_arquivo_parcial(self):
        escritor = self.escrever()
        next(escritor)
        self.assertIsNone(self.seguir(0.5))
        escritor.close()

    def test_mutante_video_trocado_usa_outro_arquivo(self):
        list(self.escrever())
        os.utime(self.video, ns=(1, 1))
        Path(self.video).write_bytes(b"video novo e maior")
        self.assertIsNone(self.seguir())

    def test_mutante_taxa_ou_formato_diferente_usa_outro_arquivo(self):
        list(self.escrever())
        self.assertIsNone(decodificacao.seguir(self.fluxo(taxa=5), 0.0))
        self.assertIsNone(decodificacao.seguir(self.fluxo(largura=L + 1), 0.0))

    def test_mutante_versao_do_ffmpeg_diferente_usa_outro_arquivo(self):
        list(self.escrever())
        with mock.patch.object(decodificacao.cache, "versao_do_ffmpeg", return_value="outro"):
            self.assertIsNone(self.seguir())

    def test_um_video_novo_apaga_a_decodificacao_antiga(self):
        list(self.escrever())
        os.utime(self.video, ns=(1, 1))
        Path(self.video).write_bytes(b"video novo e maior")
        list(self.escrever())
        self.assertEqual(len(self.arquivos(".gray")), 1)

    def test_mutante_nao_apaga_a_decodificacao_de_quem_ainda_escreve(self):
        escritor = self.escrever()
        next(escritor)
        outra = Path(self.video).with_name("w.mp4")
        outra.write_bytes(b"outro video")
        video, self.video = self.video, str(outra)
        list(self.escrever())
        self.video = video
        self.assertEqual(len(self.arquivos(".parcial")), 1)
        escritor.close()


@exige_numpy
class ViaCinza(unittest.TestCase):
    def test_desligada_com_pasta_e_so_a_decodificacao_de_sempre(self):
        from scripts.video.conferir import cinza

        with mock.patch.dict(os.environ, {decodificacao.VARIAVEL: ""}), mock.patch.object(cinza, "decodificar", return_value=iter([(0, 1)])), mock.patch.object(cinza.decodificacao, "seguir") as s:
            self.assertEqual(list(cinza.quadros_em_cinza("v.mp4", 10, 0.0, "/c")), [(0, 1)])
        s.assert_not_called()

    def test_ligada_so_com_a_variavel_em_1(self):
        for valor, esperado in (("", False), ("0", False), ("1", True)):
            with mock.patch.dict(os.environ, {decodificacao.VARIAVEL: valor}):
                self.assertEqual(decodificacao.ligada(), esperado)

    def test_sem_pasta_e_so_a_decodificacao_de_sempre(self):
        from scripts.video.conferir import cinza

        with mock.patch.object(cinza, "decodificar", return_value=iter([(0, 1)])) as d, mock.patch.object(cinza.decodificacao, "seguir") as s:
            self.assertEqual(list(cinza.quadros_em_cinza("v.mp4", 10)), [(0, 1)])
        d.assert_called_once_with("v.mp4", 10, 0.0)
        s.assert_not_called()

    def test_sem_pasta_no_contexto_chama_como_antes(self):
        from types import SimpleNamespace
        from scripts.video.conferir import cinza

        with mock.patch.object(cinza, "quadros_em_cinza", return_value=iter(())) as q:
            cinza.quadros_do(SimpleNamespace(video="v.mp4", op=SimpleNamespace(cache="")), 10)
            cinza.quadros_do(SimpleNamespace(video="v.mp4"), 10)
        self.assertEqual([c.args for c in q.call_args_list], [("v.mp4", 10), ("v.mp4", 10)])

    def test_com_pasta_o_contexto_repassa_a_pasta(self):
        from types import SimpleNamespace
        from scripts.video.conferir import cinza

        with mock.patch.object(cinza, "quadros_em_cinza", return_value=iter(())) as q:
            cinza.quadros_do(SimpleNamespace(video="v.mp4", op=SimpleNamespace(cache="/c")), 10)
        self.assertEqual(q.call_args.args, ("v.mp4", 10, 0.0, "/c"))

    def test_a_fase_decodificar_so_le_o_fluxo_inteiro_e_nao_deixa_item_no_relatorio(self):
        from types import SimpleNamespace
        from scripts.video.conferir import cinza, medicao, principal

        lidos = []

        def fluxo(c, taxa, inicio=0.0):
            for k in range(3):
                lidos.append(k)
                yield k, None

        op = principal.Opcoes(fase="decodificar", cache="/c")
        with mock.patch.object(cinza, "quadros_do", fluxo), mock.patch.object(principal, "Conferencia", return_value=SimpleNamespace(rel=medicao.RelatorioMedido(), op=op)):
            rel = principal.conferir("v.mp4", op)
        self.assertEqual(lidos, [0, 1, 2])
        self.assertEqual(rel.itens, [])
        self.assertEqual([m["check"] for m in rel.medicoes], ["decodificação em cinza"])


if __name__ == "__main__":
    unittest.main()
