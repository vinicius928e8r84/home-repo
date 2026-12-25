import re

FORA = "[segredo]"
ANTES = 90
TAMANHO_DE_CHAVE = 14
CODIGO_SOZINHO = 6

ARTIGO = r"(?:(?:a|o|the|la|el|minha|nossa|sua|my|mi)\s+)?"
SENHA = r"(?:senhas?|snhs?|pins?|puk|passwords?|passcodes?|passphrase|pw|pass(?=\s*(?:[:=]|is\s))|(?<=\n)pass(?=\s+$)|contrase[nñ]as?|clave|парол[ьяею]|пин)"
CHAVE = r"(?:chaves?|key|token|secret|segredo)"
CODIGO = r"(?:c[oó]d(?:igos?)?|codes?|код|2fa|autenticador|itoken|token\s+d[eoa]\s+(?:app|banco)(?:\s+do\s+banco)?)"
PORTA = r"(?:port[aã]o|port[oõ]es|pr[eé]dio|cofre|alarme|cadeado|roteador|fechadura|interfone|garagem|edificio|gate|door|домофон\w*|подъезд\w*)"
GIRA = r"(?:abre|abrir|entra|desliga|digita|digite|aperta|marca|code|c[oó]digo|com|é|eh|is|now)"
RECEBIDO = r"(?:sms|verifica\w*|whats\w*|zap|2fa|autenticador|compartilh\w*|log\s?in|expires?|chegou|lleg[oó]|смс)"

NUMERO = r"\d(?:[ .-]?\d){2,11}(?![\w/:%]|[.,]\d)"
DE_DENTRO = r"[^\s\"',;()\[\]/:=]"
MISTA = rf"(?={DE_DENTRO}*\d)(?={DE_DENTRO}*[^\W\d_]){DE_DENTRO}{{5,}}"
CANDIDATO = re.compile(rf"(?<![\w/:.@$=\]-])(?:{NUMERO}|{MISTA})|(?<=[:=]){NUMERO}")
SO_NUMERO = re.compile(r"[\d .-]+")
FRASE = re.compile(r"[.!;]\s")

TEM_SENHA = re.compile(rf"(?i)(?<!\w){SENHA}(?!\w)")
TEM_CODIGO = re.compile(rf"(?i)(?<!\w){CODIGO}(?!\w)")
PERTO_DE_PORTA = re.compile(rf"(?i)(?<!\w){PORTA}(?!\w)")
CODIGO_DEPOIS = re.compile(rf"(?i)\s+(?:é|eh|is)\s+(?:o\s+)?(?:seu|teu|meu|your|my)\s+{CODIGO}(?!\w)")
DE_COMANDO = re.compile(r"(?<!\S)((?:-u|--user)[ =]?[\w.@-]+:)(?=\S*\d)[^\s\"']{5,}")
TEM_CHAVE = re.compile(rf"(?i)(?<!\w){CHAVE}(?!\w)")
TEM_RECEBIDO = re.compile(rf"(?i)(?<!\w){RECEBIDO}(?!\w)")
TEM_PORTA = re.compile(rf"(?i)(?<!\w){PORTA}(?:\s*[:=]\s*$|(?!\w)[^\n]{{0,30}}(?<!\w){GIRA}\s+(?:o\s+)?[#*]?$)")
E_A = rf"(?:(?:essa|esse|that'?s|это)\s+)(?:(?:é|eh|is)\s+)?{ARTIGO}|(?:é|eh|e|era|is|es)\s+(?:essa\s+)?{ARTIGO}|(?:a|o|the|la|minha|my|mi)\s+"
SENHA_DEPOIS = re.compile(rf"(?i)\W{{0,4}}(?:{E_A})(?:{SENHA}|{CHAVE})(?!\w)")

OUTRO_ASSUNTO = re.compile(
    r"(?i)(?<!\w)(?:total|valor|pre[cç]o|cust\w+|erros?|faltam?|liga|protocolo|fila|peguei|chamou|preferencial"
    r"|produto|pedido|cupom|vence|expira|modelo|vers[aã]o|ticket|chamado|chego|chegamos)(?!\w)"
)
DITA = re.compile(r"(?i)(?:(?<!\w)(?:é|eh|e|era|is|es)\s+|[:=]\s*)$")
DE_ANO = re.compile(r"(?i)(?<!\w)(?:em|in|en|desde|at[eé]|de)\s+$")
DE_HORA = re.compile(r"(?i)(?<!\w)(?:[aà]s|at|в)\s+$")
DE_QUEM = re.compile(r"(?i)(?<!\w)(?:d[aoe]s?|n[ao]s?|of|for)\s+$")
ANO = re.compile(r"(?:19|20)\d\d")
UNIDADE = (
    r"\s*(?:reais|real|contos|pessoas|clientes|usu[aá]rios|v[ií]deos|views|vezes|anos?|dias|horas|min\w*|passos|linhas"
    r"|mil|milh\w+|k|caracteres|d[ií]gitos|letras|n[uú]meros|palavras|senhas|times|people|years|days|salvos|seguidores|dividid\w+)(?!\w)"
)
MEDIDA = re.compile(rf"(?i){UNIDADE}")

NOME_DE_REDE = r"(?:wi-?fi|rede|internet|netflix|roteador|zoom)"
PALAVRA_DE_REDE = re.compile(rf"(?im)((?<!\w){SENHA}\s[^\n:=]{{0,20}}(?<!\w){NOME_DE_REDE}(?!\w)[^\n:=]{{0,20}}\s*[:=]\s*)[^\W\d_]{{4,}}(?=\W*$)")
DE_CARTEIRA = re.compile(r"(?i)(?<!\w)(?:seed|recovery|recupera[cç][aã]o|mnemonic|carteira|wallet|metamask|ledger|trezor|(?:12|24)\s+palavras)(?!\w)")
LIGACAO = r"(?:de|da|do|que|para|pra|com|uma?|os?|as?|no|na|em|and|the|is|my|to|of|hoje|gostei|muito|carteira|seed|words?|phrase|palavras|recovery|recupera\w+|wallet|metamask|ledger|trezor|backup)"
UMA_PALAVRA = rf"(?:\d{{1,2}}[ .)]+)?(?!{LIGACAO}\b)[^\W\d_]{{3,10}}"
DOZE_PALAVRAS = re.compile(rf"(?i)(?<![\w]){UMA_PALAVRA}(?:[\s,]+{UMA_PALAVRA}){{11,23}}(?!\w)")


def _antes(texto, comeco):
    return FRASE.split(texto[max(0, comeco - ANTES) : comeco])[-1]


def _algarismos(valor):
    return sum(map(str.isdigit, valor))


def _depois_de_senha(antes, valor):
    achado = TEM_SENHA.search(antes)
    if not achado or OUTRO_ASSUNTO.search(antes, achado.end()):
        return False
    if OUTRO_ASSUNTO.search(antes, 0, achado.start()) and not DITA.search(antes):
        return False
    if SO_NUMERO.fullmatch(valor):
        return not (DE_HORA.search(antes) or ANO.fullmatch(valor) and DE_ANO.search(antes))
    return not DE_QUEM.search(antes)


def _codigo_recebido(antes, valor, texto):
    if not TEM_CODIGO.search(antes) or OUTRO_ASSUNTO.search(antes):
        return False
    if PERTO_DE_PORTA.search(antes):
        return True
    if not SO_NUMERO.fullmatch(valor):
        return False
    return _algarismos(valor) == CODIGO_SOZINHO or bool(TEM_RECEBIDO.search(texto))


def _chave_comprida(antes, valor):
    return len(valor) >= TAMANHO_DE_CHAVE and bool(TEM_CHAVE.search(antes))


def _e_segredo(texto, achado):
    valor, antes = achado[0], _antes(texto, achado.start())
    if MEDIDA.match(texto, achado.end()):
        return False
    if SENHA_DEPOIS.match(texto, achado.end()) or CODIGO_DEPOIS.match(texto, achado.end()) or TEM_PORTA.search(antes):
        return True
    return _depois_de_senha(antes, valor) or _codigo_recebido(antes, valor, texto) or _chave_comprida(antes, valor)


def _trocar(achado):
    valor = achado[0]
    fim = len(valor.rstrip(".!?"))
    return FORA + valor[fim:] if _e_segredo(achado.string, achado) else valor


def _sem_carteira(achado):
    return FORA if DE_CARTEIRA.search(achado.string, max(0, achado.start() - ANTES), achado.end()) else achado[0]


def sem_senha_dita(texto):
    texto = DOZE_PALAVRAS.sub(_sem_carteira, texto)
    texto = DE_COMANDO.sub(rf"\1{FORA}", texto)
    return CANDIDATO.sub(_trocar, PALAVRA_DE_REDE.sub(rf"\1{FORA}", texto))
