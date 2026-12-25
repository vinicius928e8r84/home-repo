## 4 Gravação: `cena` e `inventario`

Antes da primeira tomada:

- OBS na cena certa, em 1080p e 30 quadros, com o nome do arquivo no padrão.
- Microfone ativo e câmera com imagem.
- 10 s de teste: ruído de fundo, volume e estouro do som.
- Espaço livre no disco.

Depois de cada tomada, em até 30 s:

- Cobertura: cada frase escrita da cena tem uma tentativa completa.
- Prosódia de cada frase contra o mapa, com a cor da frase e a lista das vermelhas para regravar.
- Articulação: os termos difíceis, e as palavras do roteiro que a máquina ouviu como outra, separadas em consoante final, vogal e terminação.
- Imagem e som: sem quadro preto nem parado, som e imagem juntos, a tela esperada, o microfone só com a voz do dono.
- `gravar checar-tomada` ainda conta no máximo 3 tomadas por cena (`--ponto` conta por ponto). Com uma tomada por frase ([`gravacao.md`](../gravacao.md)), o fechamento do dia é o `checar-bloco`; mudar esse limite pede código.

No carimbo da sessão:

- Cada arquivo com duração e sha256, e a cópia confirmada.
- Uma linha do registro por tentativa.
- A cobertura do roteiro na sessão e a lista do que regravar.

## Como as checagens rodam

As duas rodam na VPS, com `python -m scripts.video gravar`, sem IA e sem gastar token. Os limites estão em `scripts/video/gravar/limites.json` e são provisórios até a primeira gravação do dono.

Antes da primeira tomada, `gravar checar-antes`:

- Pelo túnel do obs-websocket, confere a cena, 1080p a 30 quadros, o padrão do nome do arquivo, o microfone (existe, sem mudo, volume acima do chão), a câmera (imagem que não é preta nem lisa) e o espaço livre no disco do PC.
- `--gravar-teste` manda o OBS gravar 10 s e diz o caminho do arquivo no PC. Com o arquivo puxado para a VPS, `--teste ARQUIVO` mede ruído de fundo, volume da voz, estouro e buracos de silêncio digital.
- `--guardar-tela PNG` guarda a tela da cena, a referência da checagem da tomada.
- `--parte PASTA` grava a linha de `ambiente` no registro.

Depois de cada tomada, `gravar checar-tomada ARQUIVO --roteiro mapa_fala.json --cena N --prosodia roteiro/prosodia.json --intencao segura|conversacional|expressiva`:

- Imagem: quadro preto na imagem toda e imagem parada só na região da câmera (canto inferior direito, `camera_regiao` em `limites.json`): o mapa parado com o dono falando não reprova; a câmera parada reprova. Por ffmpeg em streaming.
- Sincronia entre a imagem e a faixa da voz.
- Tela esperada: a referência aparece na maioria dos quadros amostrados.
- Som: a faixa do computador em silêncio; se tocou, diz se vazou para o microfone. Sem `--faixa-do-computador`, a máquina escolhe a faixa que menos se parece com o microfone (no sf-v3: a 0 é a mistura, a 1 o microfone e a 2 o computador).
- Transcrição local (faster-whisper) e, sobre ela, cobertura por frase, prosódia contra o mapa e articulação dos termos de `--termos`.
- Com `--parte`, conta as tomadas da cena no registro (`--ponto` conta por ponto), passa a 4ª como reprovada e grava a linha de `tomada` com as medidas e a checagem.

Cada checagem reprovada diz o que fazer. A prosódia vermelha é aviso: lista o que regravar e não reprova a tomada. O processo roda com `nice 19`, 2 threads e `MemoryMax=2G`, e lê o vídeo em fluxo. Para caber em 2G o Whisper `large-v3-turbo` roda quantizado (`int8`, em `gravar/modelo.py`); em `float32` ele passa de 3,5 GB e é morto. Medido em tomadas reais: pico de 1,7 GB.
