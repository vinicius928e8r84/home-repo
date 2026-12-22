import dataclasses
import json
import os
import time

from scripts.video import audio, medir, registro, roteiro, transcricao
from scripts.video.gravar import modelo, texto
from scripts.video.gravar.base import LIMITES, OK, Achado, ErroDaGravacao, aviso, certo, checagem_do_registro, errado

TOMADA = LIMITES["tomada"]
PRAZO_S = 30


def tomadas_anteriores(parte, cena, ponto=None):
    caminho = os.path.join(parte, registro.ARQUIVO)
    if not os.path.isfile(caminho):
        return 0
    contagem = 0
    with open(caminho, encoding="utf-8") as arquivo:
        for linha in arquivo:
            try:
                dados = json.loads(linha)
            except ValueError:
                continue
            igual = dados.get("etapa") == "gravacao" and dados.get("tipo") == "tomada" and dados.get("cena") == cena
            contagem += 1 if igual and dados.get("ponto") == ponto else 0
    return contagem


def limite_de_tomadas(numero):
    maximo = TOMADA["tomadas_maximas"]
    if numero is None:
        return errado("tomadas", "não sei qual é esta tomada", "passe --parte (pasta da parte) ou --tomada N")
    if numero <= maximo:
        return certo("tomadas", f"tomada {numero} de no máximo {maximo}")
    return errado("tomadas", f"esta seria a tomada {numero}; o máximo é {maximo} por cena", "não grave de novo: a cena vai para regravar.md e o dono decide")


def cronometrar(funcao, *argumentos):
    inicio = time.monotonic()
    achado = funcao(*argumentos)
    return dataclasses.replace(achado, segundos=round(time.monotonic() - inicio, 2))


def do_arquivo(pedido):
    from scripts.video.gravar import quadros, som

    arquivo, faixa = pedido["arquivo"], pedido["faixa_da_voz"]
    try:
        sonda = quadros.sondar(arquivo)
        inicio = time.monotonic()
        varredura = quadros.varrer(arquivo, sonda["duracao"])
    except ErroDaGravacao as erro:
        return [errado("imagem", str(erro), "o arquivo veio quebrado do PC: puxe de novo ou regrave")]
    achados = [dataclasses.replace(quadros.sem_preto_nem_parado(varredura), segundos=round(time.monotonic() - inicio, 2))]
    achados.append(cronometrar(quadros.sincronia, sonda, faixa))
    if pedido["tela"]:
        achados.append(cronometrar(quadros.tela_esperada, varredura["amostras"], pedido["tela"]))
    else:
        achados.append(errado("tela", "sem a tela de referência para comparar", "guarde a tela com checar-antes --guardar-tela e passe --tela"))
    achados.append(cronometrar(som.so_a_voz, arquivo, faixa, pedido["faixa_do_computador"], len(quadros.faixas_de(sonda, "audio"))))
    return achados


def opcoes_do(pedido):
    previstas = " ".join(f["frase"] for f in pedido["frases"])
    termos = tuple(texto.termos_da_cena(pedido["termos"], roteiro.formas_do_texto(previstas)))
    return medir.Opcoes(faixa=pedido["faixa_da_voz"], threads=pedido["threads"], roteiro=previstas, termos=termos, prosodia=tuple(pedido["mapa"]))


def transcrever(pedido):
    inicio = time.monotonic()
    opcoes = opcoes_do(pedido)
    try:
        motor = modelo.carregar(opcoes.threads)
        with audio.pasta_de_trabalho() as pasta:
            entrada = medir.processar_arquivo(pedido["arquivo"], motor, opcoes, pasta)
    except (audio.ErroDeAudio, transcricao.ErroDeTranscricao) as erro:
        raise ErroDaGravacao(f"a transcrição local falhou: {erro}") from erro
    segundos = round(time.monotonic() - inicio, 2)
    ouvido = f"{len(entrada['palavras'])} palavras ouvidas"
    return entrada, opcoes, Achado("transcricao", OK, ouvido, "", segundos)


def do_texto(entrada, pedido):
    palavras, frases = entrada["palavras"], pedido["frases"]
    return [
        cronometrar(texto.cobertura, frases, palavras),
        cronometrar(texto.prosodia, entrada["frases"], entrada["erro_acustico"], pedido["mapa"]),
        cronometrar(texto.articulacao, frases, palavras, pedido["termos"]),
    ]


def prazo(achados):
    total = round(sum(a.segundos for a in achados), 2)
    if total <= PRAZO_S:
        return certo("prazo", f"as checagens levaram {total:g} s, dentro dos {PRAZO_S} s")
    return aviso("prazo", f"as checagens levaram {total:g} s, acima dos {PRAZO_S} s")


def checar(pedido):
    achados = [limite_de_tomadas(pedido["numero"])] + do_arquivo(pedido)
    try:
        entrada, opcoes, ouvido = transcrever(pedido)
    except ErroDaGravacao as erro:
        return achados + [errado("transcricao", str(erro), "confira o modelo local do faster-whisper e rode de novo")], None
    if not roteiro.formas_das_palavras(entrada["palavras"]):
        return achados + [errado("transcricao", "nenhuma palavra ouvida: nenhuma palavra casou com o roteiro", "confira a faixa da voz (--faixa-da-voz) e se a tomada tem fala; se não tiver, regrave")], None
    achados += [ouvido] + do_texto(entrada, pedido)
    return achados + [prazo(achados)], medir.resultado([entrada], opcoes)


def linha_do_registro(pedido, achados, resultado):
    palavras = resultado["arquivos"][0]["palavras"] if resultado else []
    medidas = json.loads(json.dumps(resultado["medidas"], default=medir.nativo)) if resultado else {}
    cores = medidas.pop("prosodia", None)
    linha = {
        "cena": pedido["cena"], "arquivo": os.path.basename(pedido["arquivo"]), "inicio_s": 0.0,
        "fim_s": max(palavras[-1]["fim"] if palavras else 0.0, 0.1), "tomada": pedido["numero"],
        "intencao": pedido["intencao"], "medidas": medidas, "checagem": checagem_do_registro(achados),
        "segundos": round(sum(a.segundos for a in achados), 2),
    }
    extras = {"prosodia": cores, "ponto": pedido["ponto"], "variante": pedido["variante"]}
    return {**linha, **{c: v for c, v in extras.items() if v}}
