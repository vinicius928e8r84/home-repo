import sys

from scripts.freios import rapido
from scripts.freios.contexto import Achado

ID = "testes"
TITULO = "Os testes cujo conteúdo mudou desde a última aprovação passam (o resto vem do cache em ~/.cache/freios)"
CONSERTO = (
    "Conserte o teste que falha (python -m unittest <módulo>). Para rodar tudo sem cache: freios.py --tudo-mesmo. "
    "Um teste lento ou travado falha pelo limite de tempo; --limite-modulo muda o limite."
)
PADROES = {"paralelo": 4, "limite": 300}


def resumo(relatorio, decisoes):
    motivos = {d.modulo: d.motivo for d in decisoes if d.motivo}
    partes = [f"{len(relatorio.do_cache)} do cache", f"{len(relatorio.rodados)} rodados"]
    sempre = [m for m, mot in relatorio.nao_gravados]
    if sempre:
        partes.append(f"{len(sempre)} sem cache possível")
    return f"testes: {len(decisoes)} módulos ({', '.join(partes)}); {len(motivos)} precisavam rodar"


def achado_da_falha(resultado):
    cabeca = f"{resultado.modulo}: {resultado.motivo or 'falhou'}"
    return Achado(ID, resultado.modulo, f"{cabeca}\n{resultado.saida}")


def verificar(ctx):
    opcoes = {**PADROES, **getattr(ctx, "opcoes", {})}
    relatorio, decisoes = rapido.executar(ctx.raiz, opcoes)
    sys.stdout.write(resumo(relatorio, decisoes) + "\n")
    return [achado_da_falha(f) for f in sorted(relatorio.falhas, key=lambda r: r.modulo)]
