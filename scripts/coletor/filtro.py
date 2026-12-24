import re
import unicodedata

from scripts.coletor import segredo

EMAIL = re.compile(r"[\w.+%-]+@[\w-]+(?:\.[\w-]+)+")
TELEFONE = re.compile(
    r"(?<![\w/])(?:\+\d[\d ()-]{8,}\d|\(\d{2}\)\s?9?\d{4}[ -]?\d{4}|\d{2}\s9\d{4}[ -]?\d{4}"
    r"|(?:55)?[1-9]\d9\d{4}-?\d{4}|9\d{4}-\d{4})(?!\w)"
)
NUMERO_LONGO = re.compile(r"(?<![\w/=.-])\+?(?:\d[ ()./-]{0,2}){9,}\d(?!\w)")
CAMPO_DE_FICHA = re.compile(r"\b(?:cpf|rg|nome|mae|pai|nascimento|nasc|endereco|cep|telefones?|cartoes|renda)\b[^\n]{0,20}[:\]]")
CAMPOS_DE_UMA_FICHA = 3
LINK_DE_CONVERSA = re.compile(r"(?i)(wa\.me/|\bphone=)\+?\d{8,15}")
PERFIL = re.compile(r"(?<![\w@])@\w{1,15}\b")
LINK_DE_PERFIL = re.compile(r"(?i)\b((?:x|twitter)\.com/)(?!i/)\w{1,15}(?:/status(?:es)?/\d+)?")
INTIMO = {
    "saúde": r"medic[oa]s?|remedios?|doen[cç]as?|doente|ansiedade|ansios[oa]|depress\w+|deprimid[oa]|terapia|terapeuta"
    r"|psic[oó]log\w+|psiquiatr\w+|hospital|internad[oa]|cirurgia|exames? de|insonia|tdah|autis\w+|panico|burnout"
    r"|cancer|tumor|diabet\w+|gravid[ae]\w*|rivotril|ritalina|venvanse|sertralina|antidepressivos?"
    r"|(?:minha|sua|nossa) saude|problemas? de saude",
    "família": r"(?:meus?|nossos?) (?:pai|pais|filhos?|irmaos?|avos?|tios?|primos?|sogros?|sobrinhos?)|mamae|papai"
    r"|(?:minhas?|nossas?) (?:mae|filhas?|irmas?|familia|avos?|tias?|primas?|sogras?|sobrinhas?)|my (?:mom|mother|dad|father|wife|son|daughter|family)",
    "relacionamento": r"namor\w+|noiv[oa]s?|esposa|meu marido|minha mulher|(?:minha|meu) ex|casamento|divorci\w+"
    r"|separacao|relacionamento|(?:termin|briguei|sai|fiquei)\w* com el[ae]",
    "dinheiro": r"dinheiro|grana|salarios?|dividas?|endividad[oa]|falid[oa]|conta [^.]{0,12}no vermelho|aluguel|boletos?|minha renda|conta bancaria"
    r"|emprestimo|usdt|(?:to|estou|estava|fiquei) devendo|(?:um|meu|o) pix|pix de|ganho [^ ]+ (?:mil|reais|k)"
    r"|(?:conseguir|ganhar) [^ ]+ (?:dolar\w*|reais)|money|debt|broke",
}


def dobrar(texto):
    decomposto = unicodedata.normalize("NFKD", texto)
    return "".join(letra for letra in decomposto if not unicodedata.combining(letra)).casefold()


TEMAS = {tema: re.compile(rf"\b(?:{dobrar(termos)})\b") for tema, termos in INTIMO.items()}


LETRAS = {}
for codigo in (*range(0xC0, 0x530), *range(0x1E00, 0x1F00)):
    LETRAS[dobrar(chr(codigo))] = LETRAS.get(dobrar(chr(codigo)), "") + chr(codigo)


def _letra(letra):
    return f"[{re.escape(letra)}{LETRAS.get(letra, '')}][\u0300-\u036f]*"


def sem_dado_de_pessoa(texto):
    if len(set(CAMPO_DE_FICHA.findall(dobrar(texto)))) >= CAMPOS_DE_UMA_FICHA:
        return "[ficha de pessoa]"
    return NUMERO_LONGO.sub("[número]", segredo.sem_segredo(texto))


def trocador(nomes):
    nomes = sorted({dobrar(nome.strip()) for nome in nomes if nome.strip()}, key=len, reverse=True)
    opcoes = "|".join("".join(map(_letra, nome)) for nome in nomes)
    padrao = re.compile(rf"(?<![^\W_])(?:{opcoes})(?![^\W_])", re.I) if nomes else None

    def trocar(texto):
        texto = LINK_DE_CONVERSA.sub(r"\1[telefone]", EMAIL.sub("[email]", texto))
        texto = TELEFONE.sub("[telefone]", texto)
        return padrao.sub("[pessoa]", texto) if padrao else texto

    return trocar


def sem_perfil(texto):
    return LINK_DE_PERFIL.sub(r"\1[pessoa]", PERFIL.sub("[pessoa]", texto))


def temas_intimos(texto):
    simples = dobrar(texto)
    return [tema for tema, padrao in TEMAS.items() if padrao.search(simples)]
