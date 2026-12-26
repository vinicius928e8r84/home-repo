import json
from datetime import UTC, datetime, timedelta
from functools import partial
from urllib.parse import urlencode

from scripts.coletor import guarda, x
from scripts.coletor.x_conta import API, Recusou, http

TETO_DA_RODADA = 1000
TETO_DO_CICLO = 3000
DIA_QUE_O_CICLO_VIRA = 20
TETO_COM_O_PUBLICADOR = 5000
LEITURAS_POR_USD = 1000
POR_PAGINA = 100
MENOR_PAGINA = 5
PAGINAS_POR_TRECHO = 64
ATRASO = timedelta(minutes=1)
SEGUNDO = timedelta(seconds=1)
MENCOES = "mencoes"
FLUXOS = ("historico", *x.IDADES, MENCOES)
SO_DO_DONO = ("24h", "7d")
CAMPOS_DA_MENCAO = "created_at,text,conversation_id"
CAMPOS = f"{CAMPOS_DA_MENCAO},entities,attachments,public_metrics"
NOMES = (("post.fields", "note_post"), ("tweet.fields", "note_tweet"))
LIBERAR = "python3 -m scripts.coletor --liberar-x"


class GastoAlto(RuntimeError):
    pass


def ciclo_de(agora):
    dia = agora.astimezone(UTC).date()
    if dia.day < DIA_QUE_O_CICLO_VIRA:
        dia = dia.replace(day=1) - timedelta(days=1)
    return dia.replace(day=DIA_QUE_O_CICLO_VIRA).isoformat()


def _por_ciclo(por_mes, nos_dois):
    for mes in [chave for chave in por_mes if len(chave) == len("2026-01")]:
        valor, inicio = por_mes.pop(mes), f"{mes}-{DIA_QUE_O_CICLO_VIRA}"
        antes = ciclo_de(datetime.fromisoformat(f"{mes}-01T00:00:00+00:00"))
        for ciclo in (antes, inicio) if nos_dois else (inicio,):
            por_mes[ciclo] = por_mes.get(ciclo, 0) + valor


class Caderno:
    def __init__(self, pasta):
        self.caminho = pasta / "bruto/x-estado.json"
        self.dados = {"falta": {}, "gasto": {}, "liberado": {}}
        if self.caminho.exists():
            self.dados |= json.loads(self.caminho.read_text(encoding="utf-8"))
        _por_ciclo(self.dados["gasto"], nos_dois=True)
        _por_ciclo(self.dados["liberado"], nos_dois=False)

    def gravar(self):
        guarda.trocar(self.caminho, json.dumps(self.dados))

    def gasto(self, ciclo):
        return self.dados["gasto"].get(ciclo, 0)

    def gastar(self, ciclo, leituras):
        self.dados["gasto"][ciclo] = self.gasto(ciclo) + leituras
        self.gravar()

    def restam(self, ciclo):
        cota = max(TETO_DO_CICLO, self.dados["liberado"].get(ciclo, 0))
        return min(cota, TETO_COM_O_PUBLICADOR - self._do_publicador(ciclo)) - self.gasto(ciclo)

    def _do_publicador(self, ciclo):
        fila = self.caminho.parent.parent / "posts/fila.json"
        gastos = json.loads(fila.read_text(encoding="utf-8")).get("gasto", {}) if fila.exists() else {}
        return round(gastos.get(ciclo, 0) * LEITURAS_POR_USD)

    def parar(self):
        self.dados["parado"] = True
        self.gravar()

    def liberar(self, ciclo):
        self.dados["parado"] = False
        self.dados["liberado"][ciclo] = self.gasto(ciclo) + TETO_DA_RODADA
        self.gravar()

    def _anotar(self, fluxo, inicio, fim):
        trechos = self.dados["falta"].setdefault(fluxo, [])
        if trechos and trechos[-1][1] == x.hora(inicio):
            trechos[-1][1] = x.hora(fim)
        else:
            trechos.append([x.hora(inicio), x.hora(fim)])

    def planejar(self, desde, agora):
        primeira = "ate" not in self.dados
        anterior = guarda.momento(f"{desde}T00:00:00Z" if primeira else self.dados["ate"])
        if agora - anterior < ATRASO:
            return
        for fluxo, idade in {"historico": timedelta(0)}.items() if primeira else x.IDADES.items():
            self._anotar(fluxo, anterior - idade, agora - idade)
        self._anotar(MENCOES, anterior, agora)
        self.dados["ate"] = x.hora(agora)
        self.gravar()


class Leitor:
    def __init__(self, conta, caderno, agora, chamar=http):
        self.usuario, self.cabecalhos = conta
        self.caderno = caderno
        self.agora = agora
        self.chamar = chamar
        self.lidos = 0

    def _cabem(self):
        ciclo = ciclo_de(self.agora)
        if self.caderno.dados.get("parado") or TETO_DA_RODADA - self.lidos < MENOR_PAGINA:
            self.caderno.parar()
            raise GastoAlto(f"parou no teto de {TETO_DA_RODADA} leituras por rodada; para seguir de onde parou: {LIBERAR}")
        if self.caderno.restam(ciclo) < MENOR_PAGINA:
            gasto = self.caderno.gasto(ciclo)
            raise GastoAlto(f"o ciclo já teve {gasto} leituras; volta no dia {DIA_QUE_O_CICLO_VIRA}, ou agora com {LIBERAR}")
        return min(POR_PAGINA, TETO_DA_RODADA - self.lidos, self.caderno.restam(ciclo))

    def _pagina(self, lista, campos, extras):
        for posicao, (parametro, texto_longo) in enumerate(NOMES):
            consulta = urlencode({**extras, parametro: f"{campos},{texto_longo}"})
            try:
                return self.chamar(f"{API}/users/{self.usuario}/{lista}?{consulta}", None, self.cabecalhos)
            except Recusou as erro:
                if erro.codigo != 400 or posicao == len(NOMES) - 1:
                    raise

    def paginas(self, fluxo, inicio, fim):
        lista, campos, extras = "tweets", CAMPOS, {"start_time": inicio, "end_time": fim, "exclude": "retweets"}
        if fluxo == MENCOES:
            lista, campos = "mentions", CAMPOS_DA_MENCAO
            del extras["exclude"]
        elif fluxo in SO_DO_DONO:
            campos += ",non_public_metrics"
        marcadores = set()
        for _ in range(PAGINAS_POR_TRECHO):
            resposta = self._pagina(lista, campos, {**extras, "max_results": self._cabem()})
            itens, meta = resposta.get("data", []), resposta.get("meta", {})
            self.lidos += len(itens)
            self.caderno.gastar(ciclo_de(self.agora), len(itens))
            seguinte = meta.get("next_token")
            yield itens, len(itens) == meta.get("result_count") and seguinte not in marcadores
            if not seguinte:
                return
            marcadores.add(seguinte)
            extras["pagination_token"] = seguinte
        raise RuntimeError("o X mandou páginas demais: rode de novo")


def _ou_nada(funcao, *argumentos):
    try:
        return funcao(*argumentos)
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def _guardar(caminho, lidos):
    legiveis = [item for item in lidos if item is not None]
    if lidos and not legiveis:
        raise RuntimeError("o X não mandou nada legível: o formato pode ter mudado")
    return guarda.acrescentar(caminho, legiveis), len(lidos) - len(legiveis)


def _guardar_pagina(bruto, fluxo, itens, agora):
    if fluxo == MENCOES:
        return _guardar(bruto / "x.jsonl", [_ou_nada(x.mencao, item) for item in itens])
    novos, sem_post = _guardar(bruto / "x.jsonl", [_ou_nada(x.registro, item) for item in itens])
    medidos = [_ou_nada(x.medicao, item, fluxo, agora) for item in itens]
    return novos, sem_post + _guardar(bruto / "x-medicoes.jsonl", medidos)[1]


def _data(item):
    return guarda.momento(item["created_at"])


def _ate_onde_leu(itens, fim):
    datas = [data for item in itens if (data := _ou_nada(_data, item))]
    if datas != sorted(datas, reverse=True) or not datas:
        return fim
    return min(fim, x.hora(datas[-1] + SEGUNDO))


def _ler_fluxo(leitor, fluxo):
    caderno = leitor.caderno
    trechos = caderno.dados["falta"][fluxo]
    while trechos:
        inicio, fim = trechos[0]
        for itens, inteira in leitor.paginas(fluxo, inicio, fim):
            yield _guardar_pagina(caderno.caminho.parent, fluxo, itens, leitor.agora)
            if not inteira:
                raise RuntimeError("a resposta do X veio incompleta: rode de novo")
            trechos[0][1] = _ate_onde_leu(itens, trechos[0][1])
            caderno.gravar()
        trechos.pop(0)
        caderno.gravar()


def tarefas(leitor, desde):
    leitor.caderno.planejar(desde, leitor.agora - ATRASO)
    falta = leitor.caderno.dados["falta"]
    return [partial(_ler_fluxo, leitor, fluxo) for fluxo in FLUXOS if falta.get(fluxo)]
