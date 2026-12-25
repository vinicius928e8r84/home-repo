# `publicar`: o envio ao YouTube

**Desligado.** `scripts/video/publicar/ligado.json` diz `false`, e `enviar` recusa antes de tocar na internet. Ligar é uma PR própria, depois do login do dono.

| Comando | O que faz |
|---|---|
| `python -m scripts.video publicar checar pacote.json` | Confere o pacote, sem internet |
| `python -m scripts.video publicar entrar` | Mostra o endereço do login único; com `--volta`, lê da entrada padrão o endereço em que o navegador parou |
| `python -m scripts.video publicar canal` | Só lê: diz se o canal existe, o id dele e se o telefone está confirmado |
| `python -m scripts.video publicar enviar pacote.json` | Envia, ou continua o mesmo envio. Sai 0 com tudo lido de volta, 3 se o YouTube ainda processa, 1 com erro |

## O pacote

Um JSON com estes campos, todos obrigatórios. Os caminhos são relativos a ele.

```json
{
  "video": "final.mp4",
  "titulo": "...",
  "descricao": "descricao.txt",
  "miniatura": "miniatura.png",
  "legenda": "final.en.srt",
  "canal": "UC...",
  "privacidade": "unlisted",
  "para_criancas": false,
  "duracao_s": 955.2
}
```

## As travas

- **Sempre não listado.** Outro valor em `privacidade` reprova o pacote. Tornar público é do dono, no Studio: o comando não tem esse caminho.
- **Não é para crianças**, declarado no pacote e no envio.
- **Só envia vídeo, miniatura e legenda.** Os pedidos permitidos estão numa lista em `api.py`; apagar e editar vídeo não estão nela.
- **Não duplica.** O endereço do envio é gravado antes do primeiro byte, por sha256 do vídeo. Se cair, continua do ponto que o YouTube confirma. Título que já está entre os 50 vídeos mais recentes do canal é recusado, antes de abrir o envio e de novo antes do último pedaço: é ele que cria o vídeo. Um envio por canal de cada vez. Se a sessão vencer depois do último pedaço, para e pede para olhar o canal.
- **Canal certo.** O id do canal da conta tem de ser o do pacote, e o canal tem de aceitar vídeo com mais de 15 minutos.
- **Lê tudo de volta**: canal, título, descrição, privacidade, crianças, processamento, miniatura e legenda. Da miniatura e da legenda, confirma que estão no ar, não o conteúdo.
- **O pacote passa na conferência**: compressão, duração, tamanho dos textos, capítulos que começam junto com uma fala, legenda dentro do vídeo, miniatura 16:9.

O acesso fica em `~/.config/youtube-canal/`, fechado aos outros usuários, e nunca vai para o repo. O Google não oferece permissão menor que sirva para legenda: `youtube.force-ssl` também permitiria apagar, e quem impede é a lista de `api.py`.

Os testes usam um YouTube falso, local (`youtube_falso.py`). Nada foi provado ainda contra o YouTube de verdade.

## Antes de enviar: título, descrição e capa

Junto da última revisão do vídeo, sem pedido separado, o dono escolhe os dois numa página de voto ([`pagina-de-voto.md`](../pagina-de-voto.md)). Nenhum comando faz este passo nem confere a escolha: quem envia confere, e sem a escolha dele não envia.

- **Título e descrição:** a IA propõe 3 pares; ele toca em um. O escolhido é o que vai no envio.
- **Capa:** 3 opções lado a lado, no tamanho em que aparecem no celular. A 2ª rodada só existe se ele recusar as 3, e é a última.
- **Registro da capa:** cada rodada acrescenta uma linha em `video-dados/<serie>/parte-<n>/capa.jsonl` com a data, as opções, a escolhida e o motivo de recusa das outras, quando ele disser. As imagens ficam na pasta, fora do git.
