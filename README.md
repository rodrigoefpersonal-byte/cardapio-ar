# Cardápio AR

Cardápio digital aberto por QR Code em que cada prato pode ser visto **em 3D e em tamanho real, em cima da mesa**, pela câmera do celular do cliente. Funciona no navegador, sem instalar app.

```
QR da mesa → cardápio no navegador → toca no prato → "Ver na minha mesa" → câmera abre e o prato aparece na mesa
```

## O que tem aqui

| Arquivo | Para que serve |
| --- | --- |
| `index.html`, `js/app.js`, `css/app.css` | O cardápio que o cliente vê. |
| `admin.html` | Painel do restaurante: gera QR Codes (por mesa ou por prato) e confere a escala e o peso de um modelo `.glb`. |
| `data/cardapio.json` | Os pratos: nome, preço, descrição, foto e modelo 3D. Para ter vários restaurantes, crie `data/<nome>.json` e abra com `?r=<nome>`. |
| `modelos/*.glb` | Os modelos 3D, em metros (1 unidade = 1 m). |
| `img/*.webp` | As capas dos pratos. |
| `scripts/otimizar-modelo.sh` | Deixa um prato escaneado leve para o celular. |
| `scripts/gerar_posters.cjs` | Gera a capa de cada prato a partir do próprio modelo 3D. |
| `scripts/gerar_pratos_exemplo.py` | Gera os 3 pratos de exemplo (risoto, hambúrguer, petit gâteau). |
| `scripts/foto_para_3d.py` | Monta o 3D de um prato a partir de uma foto tirada de cima (veja abaixo). |
| `fotos/` | Fotos usadas como textura: a foto de cima já endireitada (só o prato) e o recorte da lateral. |
| `vendor/` | model-viewer (Google), decodificador Draco e gerador de QR, todos servidos pelo próprio site. |

> Os 3 pratos que vêm junto são **modelos de exemplo, estilizados**, feitos por código e só para teste. Os de verdade vêm do escaneamento (veja abaixo).

### Links que o sistema entende

- `index.html?mesa=12` abre o cardápio com "Mesa 12" no topo (é o que vai no QR de cada mesa).
- `index.html#prato=risoto` abre direto no prato (QR de um prato, para display na mesa ou na vitrine).
- `index.html?r=outro-restaurante` lê o arquivo `data/outro-restaurante.json`.

## Rodar no computador

```bash
npm run servir
```

Abra http://localhost:8080 para o cardápio e http://localhost:8080/admin.html para o painel. No computador dá para girar os pratos em 3D. O AR só funciona no celular.

## Testar no celular (AR de verdade)

A câmera só é liberada em site com **HTTPS**, e o visualizador de AR do Android precisa conseguir baixar o modelo pela internet. Por isso, para testar o AR, publique o site. Ele é só um conjunto de arquivos estáticos e não precisa de servidor:

- **GitHub Pages:** suba esta pasta para um repositório e ative em *Settings → Pages → Deploy from branch → main / (root)*.
- **Netlify Drop** ou **Vercel:** arraste a pasta ou conecte o repositório.

Depois abra o `admin.html` do site publicado, gere os QR Codes e leia um deles com o celular.

| Celular | O que acontece ao tocar em "Ver na minha mesa" |
| --- | --- |
| Android com ARCore (a maioria) | Abre a câmera dentro do Chrome (WebXR) ou o Scene Viewer do Google. |
| iPhone/iPad (iOS 12+) | Abre o AR Quick Look da Apple. Se o prato não tiver `modeloIos`, o model-viewer gera o `.usdz` sozinho a partir do `.glb`. |
| Sem suporte a AR / computador | Mostra o prato em 3D para girar e um QR Code para abrir no celular. |

O atributo `ar-scale="fixed"` impede que o cliente aumente ou diminua o prato, então ele sempre aparece no tamanho real.

## Como colocar um prato de verdade

1. **Escanear.** Use um iPhone Pro com LiDAR e o app **Reality Composer** (Object Capture), ou Polycam, RealityScan ou KIRI Engine. Monte o prato como ele é servido, sobre uma base giratória, com luz difusa (sem sol direto e sem flash). Tire de 80 a 150 fotos em 3 alturas e inclua a borda do prato.
2. **Limpar e conferir a escala no Blender.** Apague o fundo e a mesa, centralize o prato com a base em Y=0 e meça: o diâmetro do prato real, medido com régua, tem que ser igual ao do modelo. Se não for, use *Escala = medida real ÷ medida atual* e aplique (`Ctrl+A → Scale`). Exporte como `.glb`.
3. **Otimizar.** Escaneamentos têm milhões de triângulos, e a meta é até 8 MB por prato:
   ```bash
   npm run otimizar -- prato-escaneado.glb modelos/moqueca.glb
   ```
4. **Conferir no painel.** Abra `admin.html` e solte o `.glb` em *Conferir modelo 3D*. Ele mostra as medidas em cm, avisa se a escala ou o tamanho do arquivo estão errados e já monta o item para o JSON.
5. **Cadastrar.** Cole o item em `pratos` no `data/cardapio.json` e ajuste nome, preço e categoria. Se você exportou um `.usdz` pelo Reality Composer, coloque o caminho em `modeloIos` (fica melhor no iPhone do que o gerado automaticamente).
6. **Gerar a capa** (opcional; você também pode usar uma foto real):
   ```bash
   npm run servir            # num terminal
   npm run capas             # em outro (precisa do Playwright: npm i -D playwright && npx playwright install chromium)
   ```

### Atalho: 3D a partir de uma foto tirada de cima

Quando ainda não dá para escanear, `scripts/foto_para_3d.py` monta um "relevo fotográfico" a partir de **uma foto tirada de cima**:

1. A borda do prato na foto (uma elipse) é "endireitada" até virar um círculo, como se a foto fosse exatamente de cima.
2. Cada alimento é marcado por um polígono, com a altura real em cm, em `scripts/pratos/<id>.json`. Um alimento pode ser um "bloco" (como a lasanha), com a lateral vestida por um recorte de uma foto de lado.
3. O script levanta o relevo sobre um prato de louça em escala real e veste tudo com a própria foto.

```bash
python3 scripts/foto_para_3d.py scripts/pratos/<prato>.json --foto foto-de-cima.jpg --grade
npm run otimizar -- modelos/<prato>.glb modelos/<prato>.glb
```

Use `--grade` para gerar `fotos/<id>-grade.jpg` com as coordenadas e os polígonos desenhados, para ajustar a config.

Visto de cima, o modelo fica igual à foto. De lado, as alturas são aproximadas, porque a foto não mostra embaixo dos anéis nem o outro lado das batatas. Por isso vale configurar `"camera"` no prato, para ele abrir mais de cima. Para um 3D completo, de todos os lados, o caminho continua sendo o escaneamento (passo 1).

### 3D completo a partir de fotos em volta do prato (fotogrametria)

Com **10 a 15 fotos tiradas em volta** (girando a bandeja ou andando em volta), `scripts/fotogrametria/` monta um 3D de todos os lados, vestido com as próprias fotos. Foi assim que saiu o *Hambúrguer duplo com fritas* (12 fotos de celular). Requer `pip install pycolmap trimesh scipy opencv-python pillow`.

As fotos e o banco intermediário ficam numa pasta de trabalho **fora do repositório** (elas costumam mostrar pessoas e outras mesas); no repositório só entram a config, o `.glb` e a capa.

```bash
T=~/trabalho-hamburguer          # coloque as fotos em $T/fotos/<nome>.jpg
C=scripts/pratos/hamburguer-fritas.json
python3 scripts/fotogrametria/1_alinhar_fotos.py $C $T       # posição das câmeras + plano da mesa
python3 scripts/fotogrametria/2_ajustar_coroa.py $C $T       # encaixa o pão de cima pelas fotos
python3 scripts/fotogrametria/3_refinar_superficie.py $C $T  # relevo fino da superfície (estéreo)
python3 scripts/fotogrametria/4_texturas.py $C $T            # cores tiradas das fotos
python3 scripts/fotogrametria/5_exportar.py $C $T            # $T/saida/prato.glb
npx -y @gltf-transform/cli@4 optimize $T/saida/prato.glb modelos/hamburguer-fritas.glb \
  --compress draco --texture-compress auto --texture-size 2048 --simplify false --palette false
PRATO=hamburguer-fritas npm run capas                         # com npm run servir rodando
```

Na config: `fotos` traz um polígono em volta da bandeja em cada foto (só ali se procuram pontos, porque o fundo muda quando a bandeja gira); `quadro` e `chao.bandeja` são medidos na prévia `saida/orto_previa.jpg` do passo 1; `knots` é o perfil do lanche (raio por altura) e `fritas` controla o relevo das batatas. A escala vem de `cm_por_unidade`: meça a bandeja ou o pão de verdade e ajuste.

O lanche é modelado como um corpo "de revolução" com a coroa e o recheio encaixados pelas fotos e um relevo fino por cima; as batatas são um relevo arredondado sobre a bandeja. De ângulos parecidos com os das fotos fica igual ao real; de muito baixo (rente à mesa) as batatas parecem esticadas, porque nenhuma foto mostra por baixo delas.

### 3D de garrafa, lata ou copo a partir de um vídeo girando

Para itens redondos, basta um vídeo curto do item girando na frente da câmera (e um instante de cima, para a tampa). `scripts/video_giro_para_3d.py` tira a forma do contorno (corrigindo a perspectiva do celular), desenrola o rótulo quadro a quadro numa volta completa e monta corpo translúcido, rótulo e tampa. A escala vem do volume informado (ex.: 510 ml). Foi assim que saiu a *Água mineral 510 ml*:

```bash
python3 scripts/video_giro_para_3d.py scripts/pratos/agua-510ml.json --video video.mp4 --trabalho /tmp/agua --conferir
npx -y @gltf-transform/cli@4 optimize /tmp/agua/garrafa.glb modelos/agua-510ml.glb --compress draco --texture-compress auto --simplify false --palette false
```

**O que costuma sair mal no escaneamento:** molho muito brilhante, sopa e caldos, copos e taças, vapor, folhas muito finas e qualquer coisa que derreta enquanto você fotografa. Para esses, fotografe rápido, use spray fosco (num prato que não vai ser servido) ou monte um prato só para a captura.

## Métricas

Toda interação passa por `registrarEvento()` em `js/app.js` (`abriu_cardapio`, `abriu_prato`, `clicou_ar`, `abriu_ar`), com a mesa e o prato. Hoje ela só envia para `window.dataLayer` (Google Tag Manager) e para o console. Ligue ao seu analytics para saber quais pratos são mais vistos em 3D e se isso aumenta os pedidos.

## Próximos passos sugeridos

- Painel com login e banco de dados (Supabase ou Firebase) no lugar de editar o JSON, com upload dos modelos para um storage/CDN.
- Pedido e chamada do garçom pelo próprio cardápio (o número da mesa já chega pela URL).
- Vários idiomas, alergênicos e informação nutricional.
- Um "kit de captura" padronizado (base giratória, caixa de luz, régua) para escanear rápido nos restaurantes.

## O que ainda não foi testado

O cardápio, o visualizador 3D, a medição em cm, os QR Codes e o painel foram testados em navegador (Chrome emulando celular e computador). O AR propriamente dito (câmera e prato na mesa) **ainda precisa ser testado num celular de verdade**, num iPhone e num Android, depois que o site estiver publicado com HTTPS.
