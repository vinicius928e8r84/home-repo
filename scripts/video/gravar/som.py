import subprocess

import numpy

from scripts.video.gravar.base import LIMITES, ErroDaGravacao, certo, errado

TAXA_HZ = 48000
JANELA_S = 0.05
PISO_DB = -120.0
TETO_DO_INT16 = 32768.0
SOBRE_O_TETO = 0.999
CORRIDA_MINIMA = 3
TESTE = LIMITES["teste_de_som"]
TOMADA = LIMITES["tomada"]


def ler(arquivo, faixa):
    comando = [
        "nice", "-n", "19", "ffmpeg", "-nostdin", "-loglevel", "error", "-threads", "2",
        "-i", arquivo, "-map", f"0:a:{faixa}", "-ac", "1", "-ar", str(TAXA_HZ), "-f", "s16le", "-",
    ]
    resposta = subprocess.run(comando, capture_output=True, check=False)
    if resposta.returncode != 0 or not resposta.stdout:
        motivo = (resposta.stderr.decode(errors="replace").strip().splitlines() or ["sem áudio"])[-1]
        raise ErroDaGravacao(f"não li a faixa de áudio {faixa} de {arquivo}: {motivo}")
    return numpy.frombuffer(resposta.stdout, dtype=numpy.int16)


def janelas(x):
    tamanho = int(TAXA_HZ * JANELA_S)
    inteiras = len(x) // tamanho
    if inteiras == 0:
        raise ErroDaGravacao("o áudio tem menos de 50 ms")
    blocos = x[: inteiras * tamanho].reshape(inteiras, tamanho).astype(numpy.float64)
    rms = numpy.sqrt((blocos ** 2).mean(axis=1)) / TETO_DO_INT16
    db = 20 * numpy.log10(numpy.maximum(rms, 10 ** (PISO_DB / 20)))
    return db, numpy.abs(blocos).max(axis=1)


def corridas_no_teto(x):
    no_teto = numpy.abs(x.astype(numpy.int32)) >= SOBRE_O_TETO * (TETO_DO_INT16 - 1)
    contagem, atual = 0, 0
    for valor in no_teto:
        atual = atual + 1 if valor else 0
        contagem += 1 if atual == CORRIDA_MINIMA else 0
    return contagem


def ruido(db):
    valor = float(numpy.percentile(db, 10))
    if valor <= TESTE["ruido_db_maximo"]:
        return certo("ruido", f"o ruído de fundo está em {valor:.1f} dBFS")
    return errado("ruido", f"o ruído de fundo está em {valor:.1f} dBFS, acima de {TESTE['ruido_db_maximo']:g}", "feche a janela, desligue ventilador e ar-condicionado, ou aproxime o microfone")


def nivel(db):
    valor = float(numpy.percentile(db, 90))
    baixo, alto = TESTE["fala_db_minimo"], TESTE["fala_db_maximo"]
    if baixo <= valor <= alto:
        return certo("nivel", f"a voz está em {valor:.1f} dBFS")
    lado = "fraca" if valor < baixo else "forte"
    return errado("nivel", f"a voz está {lado}: {valor:.1f} dBFS, o certo é de {baixo:g} a {alto:g}", "ajuste o ganho do microfone no OBS e leia de novo por 10 s")


def estouro(x):
    corridas = corridas_no_teto(x)
    pico = 20 * float(numpy.log10(max(int(numpy.abs(x.astype(numpy.int32)).max()), 1) / TETO_DO_INT16))
    if corridas <= TESTE["corridas_no_teto_maximo"] and pico <= TESTE["pico_db_maximo"]:
        return certo("estouro", f"pico em {pico:.1f} dBFS, sem corte")
    return errado("estouro", f"pico em {pico:.1f} dBFS e {corridas} trechos cortados no teto", "baixe o ganho do microfone no OBS até o pico ficar abaixo de -1 dBFS")


def buracos(picos):
    pct = 100 * float((picos == 0).mean())
    if pct <= TESTE["silencio_digital_pct_maximo"]:
        return certo("buracos", f"{pct:.1f}% do som em silêncio digital")
    return errado("buracos", f"{pct:.1f}% do som em silêncio digital (zero absoluto): o filtro do microfone está cortando", "afrouxe o noise gate e a supressão de ruído do microfone no OBS")


def teste_de_10s(arquivo, faixa):
    x = ler(arquivo, faixa)
    db, picos = janelas(x)
    return [ruido(db), nivel(db), estouro(x), buracos(picos)]


def correlacao(db_a, db_b):
    n = min(len(db_a), len(db_b))
    if n < 2 or db_a[:n].std() == 0 or db_b[:n].std() == 0:
        return 0.0
    return float(numpy.corrcoef(db_a[:n], db_b[:n])[0, 1])


def escolher_computador(arquivo, faixa_da_voz, quantas):
    candidatas = [i for i in range(quantas) if i != faixa_da_voz]
    if not candidatas:
        raise ErroDaGravacao(f"o arquivo tem {quantas} faixa(s) de áudio e a voz é a {faixa_da_voz}: falta a faixa do som do computador")
    db_voz = janelas(ler(arquivo, faixa_da_voz))[0]
    semelhanca = {i: correlacao(db_voz, janelas(ler(arquivo, i))[0]) for i in candidatas}
    return min(candidatas, key=lambda i: (semelhanca[i], -i))


def so_a_voz(arquivo, faixa_da_voz, faixa_do_computador, quantas=0):
    try:
        if faixa_do_computador is None:
            faixa_do_computador = escolher_computador(arquivo, faixa_da_voz, quantas)
        voz, computador = ler(arquivo, faixa_da_voz), ler(arquivo, faixa_do_computador)
    except ErroDaGravacao as erro:
        return errado("so_a_voz", str(erro), "grave no padrão sf-v3: faixa 0 a mistura, faixa 1 o microfone e faixa 2 o som do computador (ou diga --faixa-do-computador)")
    db_voz, db_computador = janelas(voz)[0], janelas(computador)[0]
    nivel_do_computador = float(numpy.percentile(db_computador, 95))
    if nivel_do_computador <= TOMADA["som_do_computador_db_maximo"]:
        return certo("so_a_voz", f"o computador (faixa {faixa_do_computador}) ficou em silêncio ({nivel_do_computador:.1f} dBFS): o microfone só pegou a voz")
    parecido = correlacao(db_voz, db_computador)
    if parecido >= TOMADA["vazamento_correlacao_maxima"]:
        return errado("so_a_voz", f"o som do computador (faixa {faixa_do_computador}, {nivel_do_computador:.1f} dBFS) vazou para o microfone (semelhança {parecido:.2f})", "use fone para a voz modelo e feche a página de ensaio antes da tomada")
    return errado("so_a_voz", f"o computador (faixa {faixa_do_computador}) tocou som durante a tomada ({nivel_do_computador:.1f} dBFS)", "silencie notificações e feche o que toca som antes da tomada")
