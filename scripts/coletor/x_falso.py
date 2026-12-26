from urllib.parse import parse_qs, urlsplit

from scripts.coletor import guarda, x
from scripts.coletor.x_conta import Recusou


def post(numero, quando, texto="olá", conversa=None, **resto):
    return {
        "id": str(numero),
        "conversation_id": str(conversa or numero),
        "created_at": x.hora(quando),
        "text": texto,
        **resto,
    }


def _quando(item):
    return item["created_at"]


NUMEROS = {"impression_count": 5, "like_count": 1, "reply_count": 0, "repost_count": 2}


class XFalso:
    def __init__(self, posts, mencoes=(), antigo=False, quebras=None):
        self.listas = {"tweets": posts, "mentions": list(mencoes)}
        self.antigo = antigo
        self.agora = None
        self.pedidos = []
        self.enderecos = []
        self.quebras = quebras or {}
        self.lidos = 0
        self.crescente = False

    def __call__(self, url, _dados, _cabecalhos):
        partes = urlsplit(url)
        consulta = {nome: valores[0] for nome, valores in parse_qs(partes.query).items()}
        if self.antigo and "post.fields" in consulta:
            raise Recusou(400)
        self.pedidos.append(consulta)
        lista = partes.path.rsplit("/", 1)[-1]
        self.enderecos.append(partes.path)
        if quebra := self.quebras.get((lista, self.enderecos.count(partes.path)), self.quebras.get(lista)):
            raise quebra
        inicio, fim = consulta["start_time"], consulta["end_time"]
        achados = [item for item in sorted(self.listas[lista], key=_quando, reverse=not self.crescente) if inicio <= item["created_at"] < fim]
        comeco = int(consulta.get("pagination_token", 0))
        ate = comeco + int(consulta["max_results"])
        itens = [{**item, "public_metrics": self.numeros(item)} for item in achados[comeco:ate]]
        self.lidos += len(itens)
        seguinte = {"next_token": str(ate)} if ate < len(achados) else {}
        return {"meta": {"result_count": len(itens), **seguinte}, **({"data": itens} if itens else {})}

    def numeros(self, item):
        horas = int((self.agora - guarda.momento(item["created_at"])).total_seconds() // 3600)
        repost = "retweet_count" if self.antigo else "repost_count"
        return {"impression_count": horas, "like_count": 1, "reply_count": 0, repost: 2}
