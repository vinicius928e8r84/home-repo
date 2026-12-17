import unittest
from types import SimpleNamespace

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    import numpy as np

    from scripts.video.conferir import ultima_palavra
    from scripts.video.conferir.base import Relatorio

FALA = -20.0
CALADO = -60.0
TRECHO = (1.0, 3.0)


def db_em_quadros(blocos, n=1500):
    db = np.full(n, CALADO)
    for a, b, *nivel in blocos:
        db[a:b] = nivel[0] if nivel else FALA
    return db


def com_cauda(volta, rajada, pausa, **opcoes):
    fim_da_fala = opcoes.get("fim_da_fala", 290)
    comeco = fim_da_fala + volta
    fim = comeco + rajada
    return db_em_quadros([(opcoes.get("de", 120), fim_da_fala), (comeco, fim, opcoes.get("nivel", FALA)), (fim + pausa, fim + pausa + 100), *opcoes.get("extras", ())])


def respiro(primeira, vazio, segunda, pausa):
    comeco = 290 + 25
    return db_em_quadros([(120, 290), (comeco, comeco + primeira), (comeco + primeira + vazio, comeco + primeira + vazio + segunda), (comeco + primeira + vazio + segunda + pausa, 1400)])


def casos():
    return (
        ("a cauda que ficou de fora", com_cauda(25, 30, 200), 3.0, "falha"),
        ("o fim levado para depois da cauda", com_cauda(25, 30, 200), 3.5, "ok"),
        ("fala que continua numa rajada longa", com_cauda(25, 85, 200), 3.0, "ok"),
        ("a fala seguinte normal: pausa curta depois da rajada", com_cauda(25, 30, 70), 3.0, "ok"),
        ("volta em 44 quadros", com_cauda(44, 30, 200), 3.0, "falha"),
        ("volta em 45 quadros", com_cauda(45, 30, 200), 3.0, "ok"),
        ("rajada de 60 quadros", com_cauda(25, 60, 200), 3.0, "falha"),
        ("rajada de 61 quadros", com_cauda(25, 61, 200), 3.0, "ok"),
        ("pausa de 100 quadros", com_cauda(25, 30, 100), 3.0, "falha"),
        ("pausa de 99 quadros", com_cauda(25, 30, 99), 3.0, "ok"),
        ("microfone 25 dB mais baixo", com_cauda(25, 30, 200) - 25.0, 3.0, "falha"),
        ("microfone 10 dB mais alto", com_cauda(25, 85, 200) + 10.0, 3.0, "ok"),
        ("a última palavra dita mais baixo, 15 dB abaixo do trecho", com_cauda(25, 30, 200, nivel=-35.0), 3.0, "falha"),
        ("um estalo alto de um quadro não muda o nível do trecho", com_cauda(25, 30, 200, extras=((200, 201, 10.0),)), 3.0, "falha"),
        ("o nível é o do trecho, não o do arquivo", com_cauda(25, 30, 200, extras=((800, 1400, 10.0),)), 3.0, "falha"),
        ("a cauda 24 dB abaixo do nível do trecho é fala", com_cauda(25, 30, 200, nivel=-44.0), 3.0, "falha"),
        ("a cauda 26 dB abaixo do nível do trecho não é fala", com_cauda(25, 30, 200, nivel=-46.0), 3.0, "ok"),
        ("trecho de 15% de fala: o nível é o do percentil 90, não o da mediana", com_cauda(25, 30, 200, de=260), 3.0, "falha"),
        ("três quadros altos em 1,5% do trecho não mudam o nível", com_cauda(25, 30, 200, extras=((150, 153, 10.0),)), 3.0, "falha"),
        ("a rajada que começa 1 quadro antes do corte tem 61 quadros", com_cauda(9, 61, 200), 3.0, "ok"),
        ("a rajada que começa 1 quadro antes do corte, com 60 quadros", com_cauda(9, 60, 200), 3.0, "falha"),
        ("a cauda exatamente 25 dB abaixo do nível do trecho não é fala", com_cauda(25, 30, 200, nivel=-45.0), 3.0, "ok"),
        ("um resto de 3 quadros é a menor fala que conta", com_cauda(25, 3, 200), 3.0, "falha"),
        ("vazio de 14 quadros ainda é a mesma rajada", respiro(10, 14, 10, 200), 3.0, "falha"),
        ("vazio de 15 quadros separa duas rajadas", respiro(10, 15, 10, 200), 3.0, "ok"),
        ("fim em 2,30 s é o quadro 230, não o 229", com_cauda(44, 30, 200, fim_da_fala=230), 2.3, "falha"),
        ("um resto de 5 quadros da palavra já é cauda", com_cauda(25, 5, 200), 3.0, "falha"),
        ("um respiro de 10 quadros dentro da rajada", respiro(20, 10, 20, 200), 3.0, "falha"),
        ("duas rajadas curtas separadas por 30 quadros: a primeira é seguida de pausa curta", respiro(10, 30, 10, 200), 3.0, "ok"),
        ("estalo de 2 quadros antes do corte não é o fim da fala", com_cauda(46, 30, 200, extras=((295, 297),)), 3.0, "ok"),
        ("estalo de 2 quadros no silêncio não é a volta da fala", com_cauda(25, 30, 200, extras=((296, 298),)), 3.0, "falha"),
        ("o ruído de fundo abaixo do nível da fala", np.where(com_cauda(25, 30, 200) == CALADO, -52.0, FALA), 3.0, "falha"),
    )


class SemOArquivo:
    @property
    def db(self):
        raise FileNotFoundError(2, "No such file", "db10ms.npy")


def parte(db, trechos=(TRECHO,)):
    lista = [{"cena": 1, "fonte": "a", "inicio": a, "fim": b} for a, b in trechos]
    return SimpleNamespace(trechos=lista, fontes={"a": SimpleNamespace(db=db) if db is not None else SemOArquivo()})


@exige_numpy
class Cauda(unittest.TestCase):
    def medir(self, db, fim=3.0):
        return ultima_palavra.medir_cauda(db, TRECHO[0], fim)

    def reprova(self, db, fim=3.0):
        return ultima_palavra.e_cauda(self.medir(db, fim))

    def conferir(self, db, trechos=(TRECHO,)):
        c = SimpleNamespace(parte=parte(db, trechos), rel=Relatorio())
        ultima_palavra.conferir_ultima_palavra(c)
        return c.rel.itens[0]

    def test_cada_caso_da_tabela_tem_a_resposta_dele(self):
        for nome, db, fim, esperado in casos():
            with self.subTest(nome):
                self.assertEqual(self.conferir(db, ((TRECHO[0], fim),))["estado"], esperado)

    def test_a_cauda_que_ficou_de_fora_diz_o_trecho_e_o_conserto(self):
        detalhe = self.conferir(com_cauda(25, 30, 200))["detalhes"][0]
        self.assertIn("trecho 1 (cena 1, fim em 00:03.00 do original)", detalhe)
        self.assertIn("a fala volta 0.25 s depois do fim da fala, fala por 0.30 s e fica 2.00 s calada", detalhe)
        self.assertIn("leve o fim do trecho para depois de 00:03.45", detalhe)

    def test_trecho_que_termina_no_meio_da_palavra_com_um_resto_curto_reprova(self):
        self.assertTrue(self.reprova(db_em_quadros([(120, 305), (305, 335)])))

    def test_fala_ate_o_fim_do_trecho_e_depois_silencio_passa(self):
        self.assertFalse(self.reprova(db_em_quadros([(120, 300)])))

    def test_o_trecho_certo_e_o_que_reprova_entre_varios(self):
        db = com_cauda(25, 30, 200)
        item = self.conferir(db, ((1.0, 3.5), (1.0, 3.0)))
        self.assertEqual(item["estado"], "falha")
        self.assertEqual(len(item["detalhes"]), 1)
        self.assertIn("trecho 2 ", item["detalhes"][0])

    def test_todos_os_fins_certos_passam_e_dizem_quantos(self):
        item = self.conferir(com_cauda(25, 30, 200), ((1.0, 3.5),))
        self.assertEqual(item["estado"], "ok")
        self.assertIn("1 fins de trecho medidos", item["texto"])

    def test_trecho_sem_duracao_nao_mede(self):
        self.assertIsNone(ultima_palavra.medir_cauda(com_cauda(25, 30, 200), 3.0, 3.0))

    def test_trecho_fora_do_som_nao_esconde_a_cauda_de_outro(self):
        item = self.conferir(com_cauda(25, 30, 200), ((1.0, 99.0), (1.0, 3.0)))
        self.assertEqual(item["estado"], "falha")
        self.assertIn("trecho 2 ", item["detalhes"][0])

    def test_sem_a_lista_de_cortes_nao_mede(self):
        c = SimpleNamespace(parte=None, rel=Relatorio())
        ultima_palavra.conferir_ultima_palavra(c)
        self.assertEqual(c.rel.itens[0]["estado"], "sem medida")

    def test_sem_o_som_do_original_preparado_nao_mede_e_diz_o_conserto(self):
        item = self.conferir(None)
        self.assertEqual(item["estado"], "sem medida")
        self.assertIn("montar preparar", item["texto"])

    def test_fim_alem_do_som_do_original_nao_mede(self):
        self.assertEqual(self.conferir(com_cauda(25, 30, 200), ((1.0, 99.0),))["estado"], "sem medida")
