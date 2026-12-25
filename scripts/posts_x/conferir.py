import html
from dataclasses import dataclass, field
from datetime import timedelta

from scripts.coletor import guarda
from scripts.posts_x import api, fila, gasto, marcar, na_mao, publicar, revisar, saiu, texto
from scripts.posts_x.caminho import Duvida, eh_video, link

PRONTO = "Saiu, conferido"
SEM_TETO = "sem teto de gasto para ler o X agora"
ESPERA = timedelta(minutes=2)
ENTRE_TENTATIVAS = timedelta(minutes=10)
TENTATIVAS = 3
FOLGA_DA_FORMA = 0.02
NADA_A_CONFERIR = "este post ainda não saiu, não há o que conferir"


@dataclass
class Esperado:
    partes: list
    anexos: list
    desde: object
    numeros: list = field(default_factory=list)


def forma(dados):
    if not dados or dados[:8] != b"\x89PNG\r\n\x1a\n" or len(dados) < 24:
        return None
    return int.from_bytes(dados[16:20]), int.from_bytes(dados[20:24])


def _exato(frase):
    linhas = (" ".join(texto.LINK.sub("", linha).split()) for linha in texto.composto(frase).split("\n"))
    return "\n".join(linhas).strip()


def _dito(item):
    return api.MENCOES_NO_COMECO.sub("", html.unescape(item["text"]))


def _imagem_errada(anexo, item, midias):
    juntas = [midias.get(chave, {}) for chave in item.get("attachments", {}).get("media_keys", [])]
    if anexo is None:
        return "saiu com imagem a mais" if juntas else ""
    if not juntas:
        return "saiu sem a imagem"
    if len(juntas) > 1:
        return "saiu com imagem a mais"
    if (juntas[0].get("type") == "video") != eh_video(anexo):
        return "saiu com outro tipo de mídia"
    certa, vista = forma(anexo), (juntas[0].get("width"), juntas[0].get("height"))
    if certa and all(vista) and abs(certa[0] / certa[1] * vista[1] / vista[0] - 1) > FOLGA_DA_FORMA:
        return "saiu com uma imagem de outro formato"
    return ""


def _da_parte(esperado, indice, itens):
    iguais = [i for i in itens if texto.igual(_dito(i)) == texto.igual(esperado.partes[indice])]
    conhecido = esperado.numeros[indice] if indice < len(esperado.numeros) else None
    return next((i for i in iguais if i["id"] == conhecido), iguais[-1] if iguais else None), len(iguais)


def _responde_a(item):
    return next((r["id"] for r in item.get("referenced_tweets", []) if r["type"] == "replied_to"), None)


def avaliar(esperado, itens, midias):
    falhas, achados = [], []
    for indice, parte in enumerate(esperado.partes):
        nome = f"parte {indice + 1}" if len(esperado.partes) > 1 else "o post"
        item, vezes = _da_parte(esperado, indice, itens)
        achados.append(item)
        if not item:
            falhas.append(f"{nome} não aparece no X")
            continue
        if vezes > 1:
            falhas.append(f"{nome} saiu {vezes} vezes")
        if _exato(_dito(item)) != _exato(parte):
            falhas.append(f"{nome} saiu com o texto diferente")
        errada = _imagem_errada(esperado.anexos[indice], item, midias)
        falhas += [f"{nome} {errada}"] if errada else []
        anterior = achados[indice - 1] if indice else None
        if indice and (not anterior or _responde_a(item) != anterior["id"]):
            falhas.append(f"{nome} saiu fora da ordem")
    return falhas, achados


def _ler_tudo(rodada, leitor, desde):
    itens, midias, pagina = [], {}, None
    for _ in range(publicar.PAGINAS_DA_CONTA):
        if rodada.sobra() < gasto.USD_DA_LEITURA:
            raise Duvida(SEM_TETO)
        lidos, novas, pagina = leitor.ler_desde(desde, pagina)
        gasto.cobrar_leitura(rodada.estado, rodada.agora, [i["id"] for i in lidos])
        itens, midias = itens + lidos, midias | novas
        if not pagina:
            return itens, midias
    raise Duvida("a conta tem páginas demais")


def _da_fila(rodada, item):
    feitas = [r for r in rodada.estado["registro"] if r["post"] == item["id"] and r["situacao"] != "nao_saiu"]
    comeco = min((fila.momento(r["quando"]) for r in feitas), default=rodada.agora)
    if any(r.get("caminho") == saiu.NA_MAO for r in feitas):
        comeco = min(rodada.agora - fila.VALIDADE, fila.momento(item["criado_em"]))
    anexos = [fila.anexo_da_parte(item, rodada.pasta, i) for i in range(len(item["partes"]))]
    return Esperado(item["partes"], anexos, comeco - publicar.FOLGA_DO_RELOGIO, item["enviados"])


def _da_mao(rodada, numero):
    ficha = na_mao.ficha(rodada.pasta, rodada.estado, numero)
    imagens = [p["imagem"] and rodada.pasta / "revisar/img" / p["imagem"] for p in ficha["partes"]]
    anexos = [i.read_bytes() if i else None for i in imagens]
    desde = fila.momento(ficha["quando"]) - publicar.FOLGA_DO_RELOGIO
    return Esperado([p["texto"] for p in ficha["partes"]], anexos, desde)


def _resolver_duvida(rodada, item):
    if "pc" in item and not rodada.passou_o_prazo(item):
        return "o seu PC está com este post agora"
    if "pc" in item:
        rodada.avisos.append(rodada.pc_calado(item))
    if item["estado"] == "enviando":
        rodada.avisos.append(publicar._parou(item, "duvida", "o processo caiu no meio do envio"))
    if item["estado"] != "duvida":
        return ""
    espera = rodada.tirar_a_duvida(item, None)
    if espera:
        return espera
    if len(item["enviados"]) == len(item["partes"]):
        rodada.publicado(item)
        return ""
    publicar._parou(item, "parado", "conferi no X e não saiu" if not item["enviados"] else "conferi no X e o resto não saiu")
    return ""


def _ficha(rodada, situacao, falhas=(), links=()):
    frases = {"conferido": PRONTO, "nao_saiu": "Não saiu", "nao_sei": "Não sei, confira"}
    return {
        "situacao": situacao,
        "frase": frases[situacao],
        "falhas": list(falhas),
        "links": list(links),
        "quando": rodada.agora.isoformat(),
    }


def _comparar(rodada, esperado, leitor):
    try:
        falhas, achados = avaliar(esperado, *_ler_tudo(rodada, leitor, esperado.desde))
    except Duvida as erro:
        gasto.cobrar_leitura(rodada.estado, rodada.agora, getattr(erro, "lidos", []))
        return _ficha(rodada, "nao_sei", [str(erro)]), []
    except Exception as erro:
        return _ficha(rodada, "nao_sei", [f"não consegui ler o X ({type(erro).__name__})"]), []
    links = [link(item["id"]) for item in achados if item]
    if not falhas:
        return _ficha(rodada, "conferido", links=links), achados
    recente = rodada.agora - esperado.desde < publicar.ESPERA_PARA_CONFIAR_NA_AUSENCIA + publicar.FOLGA_DO_RELOGIO
    if recente and not all(achados):
        falhas.append("pode demorar uns minutos para aparecer")
    sumiu = not any(achados) and not recente and not esperado.numeros
    return _ficha(rodada, "nao_saiu" if sumiu else "nao_sei", falhas, links), achados


def _fechar_a_mao(rodada, numero, achados):
    if numero in marcar.abertos_a_mao(rodada.pasta):
        na_mao.fechar(rodada.pasta, rodada.estado, numero)
    saiu.completar(rodada.pasta, [(texto.igual(_dito(i)), i["id"], i["created_at"].replace("Z", "+00:00")) for i in achados])


def _conferir(rodada, numero, leitor):
    item = marcar.da_revisao(rodada.estado, numero)
    pela_mao = numero in marcar.abertos_a_mao(rodada.pasta) or numero in rodada.estado.get("a_mao", {})
    if pela_mao and not (item and item["enviados"]):
        ficha, achados = _comparar(rodada, _da_mao(rodada, numero), leitor)
        if ficha["situacao"] == "conferido":
            _fechar_a_mao(rodada, numero, achados)
        return ficha
    if not item or item["estado"] not in ("publicado", "enviando", "duvida"):
        raise revisar.Recusa(NADA_A_CONFERIR)
    espera = _resolver_duvida(rodada, item)
    if espera:
        return _ficha(rodada, "nao_sei", [espera], item.get("links", []))
    if item["estado"] == "parado":
        return _ficha(rodada, "nao_sei" if item["enviados"] else "nao_saiu", [item["aviso"]], item.get("links", []))
    return _comparar(rodada, _da_fila(rodada, item), leitor)[0]


def conferir(pasta, numero, caminhos=None, agora=None):
    leitor = (caminhos or {"api": api.Api()})["api"]
    with guarda.tranca(pasta / "rodada"), guarda.tranca(pasta):
        agora = agora or marcar.agora_no_fuso(pasta)
        rodada = publicar.Rodada(fila.ler(pasta), pasta, agora, {"api": leitor})
        ficha = _conferir(rodada, numero, leitor)
        guardadas = rodada.estado.get("conferencias", {})
        ficha["tentativas"] = guardadas.get(numero, {}).get("tentativas", 0) + 1
        rodada.estado["conferencias"] = guardadas | {numero: ficha}
        rodada.gravar()
        saiu.registrar(rodada.estado, pasta)
    falhas = f": {', '.join(ficha['falhas'])}" if ficha["falhas"] else ""
    return ficha, f"x-posts: conferi {numero} no X. {ficha['frase']}{falhas}"


def guardada(estado, numero):
    ficha, item = estado.get("conferencias", {}).get(numero), marcar.da_revisao(estado, numero)
    if ficha and item and item.get("publicado_em", "") and fila.momento(item["publicado_em"]) > fila.momento(ficha["quando"]):
        return None
    return ficha


def _falta(estado, numero, desde, agora):
    if not ESPERA <= agora - fila.momento(desde) < fila.VALIDADE:
        return False
    ficha = guardada(estado, numero)
    if not ficha:
        return True
    cedo = agora - fila.momento(ficha["quando"]) < ENTRE_TENTATIVAS
    return ficha["situacao"] != "conferido" and ficha["tentativas"] < TENTATIVAS and not cedo


def pendentes(pasta, caminhos=None, agora=None):
    estado, agora = fila.ler(pasta), agora or marcar.agora_no_fuso(pasta)
    saidas = [(p["revisao"], p["publicado_em"]) for p in fila.com(estado, "publicado") if p.get("revisao")]
    saidas += [(numero, f["postei"]) for numero, f in estado.get("a_mao", {}).items() if f.get("postei")]
    avisos = []
    for numero, desde in saidas:
        if _falta(estado, numero, desde, agora):
            ficha, aviso = conferir(pasta, numero, caminhos, agora)
            avisos += [aviso] if ficha["situacao"] != "conferido" else []
    return avisos


def saida(estado, numero, aberto):
    ficha, item = guardada(estado, numero), marcar.da_revisao(estado, numero)
    mao = estado.get("a_mao", {}).get(numero)
    agenda = marcar.agenda_de(estado, numero) if item else None
    total = len(item["partes"]) if item else len(mao["partes"]) if mao else 1
    nada = {"falhas": [], "links": [], "quando": "", "custo_usd": round(total * gasto.USD_POR_POST_LIDO, 4)}
    if agenda and agenda["estado"] in ("enviando", "duvida"):
        return nada | {"situacao": "nao_sei", "frase": "Não sei, confira", "falhas": [agenda["aviso"]], "links": agenda["links"]}
    if agenda and agenda["estado"] == "parado" and (agenda["no_ar"] or agenda["aviso"]):
        metade = {"situacao": "metade", "frase": f"Saiu pela metade: {agenda['no_ar']} de {agenda['total']}"}
        situacao = metade if agenda["no_ar"] else {"situacao": "nao_saiu", "frase": "Não saiu"}
        return nada | situacao | {"falhas": [agenda["aviso"]], "links": agenda["links"]}
    if ficha:
        return nada | {chave: ficha[chave] for chave in ("situacao", "frase", "falhas", "links", "quando")}
    if (agenda and agenda["estado"] == "publicado") or (mao and not aberto):
        links = agenda["links"] if agenda and agenda["estado"] == "publicado" else []
        return nada | {"situacao": "falta", "frase": "Saiu, falta conferir", "links": links}
    return None


def saiu_em(estado, numero):
    item = marcar.da_revisao(estado, numero) or {}
    pela_mao = estado.get("a_mao", {}).get(numero, {}).get("postei", "")
    return item["publicado_em"] if item.get("estado") == "publicado" and item.get("publicado_em") else pela_mao
