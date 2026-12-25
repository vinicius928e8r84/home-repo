from typing import Callable, NamedTuple

from scripts.video import voz_regras as limites
from scripts.video.escrita import diretrizes, do_dono, medidas, passiva, repetida, vocabulario


class Regra(NamedTuple):
    id: str
    numero: int
    nome: str
    porque: str
    acusar: Callable | None = None
    do_texto: bool = False
    desligada: str = ""
    desligada_no: tuple = ()
    ve_a_linha: bool = False


def _separar(frase, idioma):
    pronta = medidas.cortar(frase, idioma)
    if pronta:
        return pronta
    meio = len(frase) / 2
    pontos = [m.start() for m in medidas.SUBORDINA[idioma].finditer(frase) if m.start() > 0]
    if not pontos:
        return "uma ideia por frase: feche a primeira com ponto e comece outra"
    onde = min(pontos, key=lambda p: abs(p - meio))
    return f"uma ideia por frase: leve para outra frase o trecho que começa em “{' '.join(frase[onde:].split()[:4])}”"


def frase_ativa(frase, idioma):
    achado = passiva.achar(frase, idioma)
    if achado:
        yield f"passiva com quem fez no fim: “{achado.group()}”", passiva.ativa(frase, idioma)


def frase_simples(frase, idioma):
    encaixes = medidas.encaixes(frase, idioma)
    if len(encaixes) >= limites.ESCRITA_ORACOES_ENCAIXADAS:
        yield f"{len(encaixes)} orações encaixadas ({', '.join(encaixes)})", _separar(frase, idioma)


def frase_curta(frase, idioma):
    tamanho = len(medidas.palavras(frase))
    if tamanho > limites.ESCRITA_PALAVRAS_POR_FRASE:
        yield f"{tamanho} palavras (aviso acima de {limites.ESCRITA_PALAVRAS_POR_FRASE})", _separar(frase, idioma)


def palavra_comum(frase, idioma):
    nova, pares = vocabulario.trocar(frase, idioma)
    if pares:
        yield "palavra pomposa: " + ", ".join(f"{velha} → {curta}" for velha, curta in pares), nova


def palavra_longa(frase, idioma):
    minimo = limites.ESCRITA_SILABAS_DA_PALAVRA_LONGA[idioma]
    longas = [p for p in medidas.palavras(frase) if p.isalpha() and medidas.silabas(p, idioma) >= minimo]
    if longas:
        yield f"palavra com {minimo} sílabas ou mais: {', '.join(longas)}", "procure uma palavra do dia a dia"


def leitura(frases, idioma):
    nivel, teto = medidas.nivel(frases, idioma), limites.ESCRITA_NIVEL_DE_LEITURA[idioma]
    total = sum(len(medidas.palavras(f)) for f in frases)
    if nivel > teto and total >= limites.ESCRITA_LEITURA_A_PARTIR_DE:
        pior = max(frases, key=lambda f: medidas.nivel([f], idioma) if len(medidas.palavras(f)) >= 2 * medidas.LADO_MINIMO else 0)
        yield frases.index(pior), f"o texto pede {nivel:.1f} anos de escola (aviso acima de {teto}); esta é a frase mais difícil", _separar(pior, idioma)


def explicada_de_novo(frases, idioma):
    for nova, velha in repetida.pares(frases, idioma):
        yield nova, f"já foi dito antes: “{frases[velha]}”", "tire a frase, ou deixe nela só o que é novo"


REGRAS = (
    Regra("4us", 1, "4 U's: urgente, útil, única, ultraespecífica", "o leitor decide em segundos se fica; a frase precisa dizer por que agora, o que ele ganha, o que só você tem e o detalhe exato"),
    Regra("ativa", 2, "frase ativa", "quem faz vem primeiro, e o leitor vê a ação na hora", frase_ativa),
    Regra("simples", 3, "frase simples", "cada oração dentro de outra obriga o leitor a guardar a primeira na cabeça", frase_simples),
    Regra("curta", 4, "frase curta", f"acima de {limites.ESCRITA_PALAVRAS_POR_FRASE} palavras o leitor começa a se perder (GOV.UK)", frase_curta, desligada_no=("roteiro",)),
    Regra("comum", 5, "palavra comum e curta", "a palavra do dia a dia se lê sem tradução (plainlanguage.gov)", palavra_comum),
    Regra("longa", 5, "palavra longa", "palavra longa cansa", palavra_longa, desligada="acusa termo técnico e palavra comum sem ter troca melhor"),
    Regra("leitura", 3, "índice de leitura", "mede frase e palavra juntas: Flesch-Kincaid em inglês; em português, a fórmula refeita para o idioma (Moreno e outros, 2022, arXiv:2203.12135)", leitura, do_texto=True),
    Regra("paragrafo", 6, "parágrafo de até duas linhas", "um bloco grande de texto cansa antes de ser lido", diretrizes.paragrafo_curto, do_texto=True, desligada_no=("roteiro",), ve_a_linha=True),
    Regra("pergunta", 7, "sem pergunta, fora duas exceções", "pergunta só serve para conversar (“right?”) ou para abrir um enigma", diretrizes.pergunta, desligada_no=("roteiro",)),
    Regra("adverbio", 8, "sem advérbio", "o verbo certo ou o número diz mais", diretrizes.adverbio, desligada_no=("roteiro",)),
    Regra("imagine", 9, "mostre a cena, não mande imaginar", "“imagine” lembra o leitor de que não é real", diretrizes.manda_imaginar),
    Regra("conversa", 10, "converse com quem lê", "quem lê precisa se achar no texto", diretrizes.conversa, do_texto=True),
    Regra("sem-ponte", 10, "ponte entre as ideias", "numa conversa, uma ideia puxa a outra", diretrizes.sem_ponte, do_texto=True, desligada_no=("roteiro",)),
    Regra("repetida", 11, "o que já foi explicado não se explica de novo", "quem já entendeu para de prestar atenção", explicada_de_novo, do_texto=True, desligada="metade dos avisos é falsa; quem julga é o revisor de copy"),
    Regra("uma-pessoa", 12, "fale com uma pessoa só", "quem lê está sozinho; “vocês” fala com uma plateia", do_dono.uma_pessoa),
    Regra("detalhe", 13, "sem detalhe de código na fala", "nome de arquivo, linha e função fazem quem não conhece o repo se perder", do_dono.detalhe_de_codigo, desligada_no=("post", "pagina")),
    Regra("dois-pontos", 14, "sem dois-pontos falados", "ninguém fala dois-pontos: soa a texto lido", do_dono.dois_pontos, desligada_no=("post", "pagina")),
    Regra("nao-diria", 15, "vá direto ao fato", "anunciar que vem algo engraçado ou importante enfraquece o que vem", do_dono.nao_diria),
    Regra("ao-vivo", 16, "não prometa criar ao vivo", "a gravação pode não mostrar isso", do_dono.ao_vivo, desligada_no=("post", "pagina")),
    Regra("relembrar", 17, "relembre pelo nome, sem explicar de novo", "quem já viu não precisa da lista outra vez", do_dono.relembrar),
    Regra("email", 18, "não peça o email na fala", "o pedido afasta quem ia clicar; o link basta", do_dono.pede_email, desligada_no=("post", "pagina")),
    Regra("comentario", 19, "diga o que comentar", "um convite vago soa forçado e ninguém sabe o que escrever", do_dono.comentario_vago),
    Regra("quem-fez", 20, "diga quem fez", "“got broken” esconde quem quebrou, e a frase fica de trás para a frente", do_dono.voz_sofrida),
    Regra("pergunta-seca", 21, "sem pergunta e resposta secas", "a dupla “The rest? None.” tem cara de texto de IA", do_dono.pergunta_seca, do_texto=True),
    Regra("fragmentos", 22, "sem fragmentos em série", "pedaços sem verbo em sequência têm cara de texto de IA", do_dono.fragmentos, do_texto=True),
    Regra("bloco", 23, "bloco de até duas linhas", "um bloco maior vira uma parede de texto no celular", do_dono.bloco_curto, do_texto=True, desligada_no=("roteiro", "pagina"), ve_a_linha=True),
)


def do_tipo(tipo):
    return tuple(r._replace(desligada=r.desligada or f"não vale para {tipo}") if tipo in r.desligada_no else r for r in REGRAS)
