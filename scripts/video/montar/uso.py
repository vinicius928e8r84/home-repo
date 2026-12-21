COMANDOS = ("preparar", "regras", "plano", "geo", "video", "legendas", "som", "final", "lista", "folha", "amostra", "tudo", "ritmo", "nova-versao")

USO = """Monta uma parte do vídeo a partir da lista de cortes (JSON), no padrão único de edição (docs/video/padrao-de-edicao.md).
Só usa ffmpeg com libx264; a imagem e o som vêm só dos originais. Sem IA além da transcrição local (Whisper) do comando preparar.

  python -m scripts.video montar partes/<parte>.json <comando> [opções] [--raiz PASTA] [--seguir]

  preparar   de cada original: microfone (wav), nível a cada 10 ms e palavras com hora (Whisper local, se faltar)
  regras     confere as regras do dono (telas, frases, folga, tela parada, ritmo das peças, aceleração, palavras por minuto, última palavra inteira), lista de uma vez as deixas inválidas dos motions e propõe motions para o mapa parado -> trabalho/<parte>/regras.md; sai com erro se houver violação
  plano      peças, duração, trocas de imagem
  geo        em cada tomada de mapa: onde está o dono, onde está o desenho e o encaixe com o desenho de referência
  video      grava cada clipe sem perda (x264 -qp 0) em trabalho/<parte>/clipes/; só refaz o que mudou
  legendas   legendas em blocos de frase + etiqueta de cena -> legendas.ass
  som        voz tratada + música + whoosh em -14 LUFS -> som.wav
  final      junta os clipes, põe as legendas, acelera e codifica uma vez (x264 slow, crf 14, film; AAC 320k)
  lista      lista de cortes em md (arquivo de origem de cada trecho) ao lado da saída
  folha      folhas de contato da saída (um quadro a cada N s) em folhas/<parte>/ ; opções: [arquivo] [passo]
  amostra A B   só o trecho A..B (segundos da saída) -> <saída>-amostra.mp4, pelo mesmo caminho do final
  ritmo      propõe a velocidade de cada trecho (até 1,30, fala final até o alvo, mediana e degrau entre vizinhos dentro do limite) -> trabalho/<parte>/ritmo.json (`ajustes` prontos para colar)
  nova-versao vK  copia a lista de cortes para <parte>-vK.json (saída própria, `ajustes` e `motions` abertos), sem sobrescrever
  tudo       regras, plano, geo, video, legendas, som, final, lista, folha (para nas regras se houver violação, a não ser com --seguir); ao fim, dispara sozinho o conferir (do repo principal) e o Neon e avisa o chief (--sem-depois-conferir desliga)

  --o-que-muda  (sem comando) lista os clipes e blocos que seriam refeitos e por qual campo mudou a chave; só lê o cache, não renderiza

--raiz é a pasta de trabalho (partes/, trabalho/, folhas/); o padrão é a pasta atual."""
