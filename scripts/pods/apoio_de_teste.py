import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import api  # noqa: E402
import base  # noqa: E402
import entrega  # noqa: E402
import escada  # noqa: E402
import pods  # noqa: E402
import trabalho  # noqa: E402

ABRIR, AVISAR, COLETAR = trabalho.abrir, base.avisar, entrega.coletar
TOKEN = "sk-ant-oat01-" + "x" * 30
TAREFA = dict(repo="PerpetualMiner", tarefa="conserto-x", tipo="implement", triagem="fazer: teste", pedido="p", pronto="d")


class Falsa:
    def __init__(self):
        self.pods, self.criados, self.quebrada, self.preco, self.estoque = {}, 0, False, 0.48, None

    def criar(self, corpo, unica):
        maquina = (corpo["cpu"]["id"], corpo["cpu"]["vcpuCount"])
        if self.estoque is not None and self.estoque.get(maquina, 0) <= 0:
            raise api.Recusado(400, "There are no longer any instances available with the requested specifications.")
        if self.estoque is not None:
            self.estoque[maquina] -= 1
        self.criados += 1
        self.pods[unica] = dict(id=unica, name=corpo["name"], status="RUNNING", cost=self.preco)
        return self.pods[unica]

    def apagar(self, pod):
        if self.quebrada:
            raise OSError("sem rede")
        self.pods.pop(pod, None)
        return True

    def nossos(self):
        return list(self.pods.values())


class Caso(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.api = Falsa()
        self.saldo = 10
        self.acordar = mock.patch.object(pods, "acordar")
        trocas = [mock.patch.object(base, "PASTA", self.pasta.name), mock.patch.object(pods, "SSH_DO_DONO", self.pasta.name + "/config"),
                  mock.patch.dict(os.environ, PODS_SEM_RELOGIO="1"), mock.patch.object(base, "avisar", base.anotar),
                  mock.patch.object(api, "saldo", lambda: self.saldo), mock.patch.object(api, "preco", lambda *_: 0.48), mock.patch.object(pods, "instalar"),
                  mock.patch.object(base, "deu_certo", return_value=True), mock.patch.object(entrega, "coletar", return_value=True),
                  mock.patch.object(base, "SEGREDO", self.pasta.name + "/segredo"), mock.patch.object(pods, "segredo_vale", return_value=True),
                  self.acordar, mock.patch.object(trabalho, "abrir", return_value=dict(estado="espera", motivo="cota")), mock.patch("builtins.print"), mock.patch("os.fsync"), mock.patch.object(escada, "ESPERA", 0)]
        trocas += [mock.patch.object(api, nome, getattr(self.api, nome)) for nome in ("criar", "apagar", "nossos")]
        for troca in trocas:
            troca.start()
            self.addCleanup(mock.patch.stopall if troca is self.acordar else troca.stop)
        with open(base.SEGREDO, "w", encoding="utf-8") as f:
            f.write(TOKEN)
        with open(self.pasta.name + "/t.json", "w", encoding="utf-8") as f:
            json.dump([TAREFA], f)

    def ligar(self, *extra):
        fim = time.time() + 6 * 3600
        with mock.patch.object(pods, "fim_de", return_value=fim):
            pods.main(["ligar", self.pasta.name + "/t.json", *extra])
        return fim

    def instalados(self):
        with base.mudar() as estado:
            for pod in base.vivos(estado).values():
                pod["instalado"] = time.time()
