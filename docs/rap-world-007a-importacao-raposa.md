# RAP-WORLD-007A — Importação e preparação da raposa

**Estado:** preparação visual técnica concluída; aprovação artística e integração com a simulação continuam pendentes.

## 1. Arquivos e escopo

- Original preservado em `godot/assets/animals/fox/original/Fox.blend`.
- Modelo exportado em `godot/assets/animals/fox/optimized/fox.glb` (894.208 bytes).
- Cena visual reutilizável: `godot/scenes/animals/FoxVisual3D.tscn`.
- Galeria isolada: `godot/scenes/FoxAnimationGallery3D.tscn`.
- Demonstração no mundo otimizado: `godot/scenes/FoxWorldPreview3D.tscn`.
- A cena histórica `godot/scenes/Fox.tscn` não foi alterada. A raposa não foi adicionada à cena principal e nenhuma decisão, navegação ou estado foi transferido para Godot.

O SHA-256 do `.blend` fornecido e da cópia no projeto coincide: `14BB38CD76FB6554A4ECBAC9E972D54708F49C07F95C00F958143D48F64CA009`.

As cenas novas são demonstrações visuais independentes. Não há `AnimationTree`, colisão de simulação nem conexão ao backend Python.

## 2. Auditoria do arquivo de origem

O arquivo 2.79 foi aberto e inspecionado com Blender 5.3.0. A migração removeu somente uma região antiga do editor “Info”; não impediu a leitura dos dados da cena.

| Item | Resultado da origem |
|---|---|
| Malhas | 1 objeto de malha, `Fox` / datablock `Cube` |
| Geometria | 926 vértices, 952 polígonos, 1.848 triângulos |
| Materiais | 5: `Main`, `Black`, `Eyes`, `Main_Light`, `Grey` |
| Esqueleto | Armature `AnimalArmature`, 51 ossos |
| Vertex groups | 72 grupos; os 926 vértices têm pesos |
| Influências por vértice | até 8; todas exportadas em `JOINTS_0/1` e `WEIGHTS_0/1` |
| Dimensões originais | X 1,122 × Y 5,591 × Z 2,692 unidades Blender |
| Origem | próximo ao plano do chão: menor Z ≈ −0,0019 |
| FPS de origem | 30 |
| Bibliotecas externas | nenhuma |

A malha de origem não tem camadas UV nem atributos de cor de vértice. O GLB também não contém `TEXCOORD_0`, `COLOR_0` ou tangentes. A aparência depende das cinco cores de material, sem mapas de textura. O datablock órfão `Texture.png` aponta para um caminho local antigo inexistente e não é usado por nenhum material; nenhuma textura externa é necessária para o GLB.

Os materiais do arquivo 2.79 guardavam as cores úteis em `diffuse_color`, com grafos de nós antigos/desconectados. Para a exportação, uma cópia em memória converteu essas cores em `Base Color` de Principled BSDF, roughness 0,85 e metallic 0. O `.blend` original não foi salvo nem alterado.

O eixo vertical original é Z. As dimensões do modelo exportado são aproximadamente 0,232 m de largura × 1,229 m de comprimento × 0,577 m de altura, com escala uniforme 0,22 e proporções originais preservadas. O marcador `ShoulderHeight` na cena visual é uma referência de 0,35 m, não uma alteração da malha.

## 3. Esqueleto, pesos e movimento de raiz

O GLB contém uma malha com cinco primitives, um skin e os 51 ossos de `AnimalArmature`. Os nomes de materiais e as superfícies correspondem aos cinco materiais de origem. O JSON do GLB confirma 1.848 triângulos, normais e até oito influências por vértice. O reimportador do Blender cria uma Icosphere auxiliar de inspeção; ela não existe no JSON do GLB nem aparece na cena do Godot.

O objeto visual não tem canais de transformação animados. Há chaves de localização no osso `Body` em algumas Actions, incluindo movimentos internos do esqueleto. Elas deformam/animam a representação visual; não movem o `Node3D` raiz nem a posição lógica da raposa. A transformação lógica continua sob autoridade externa.

O rig contém quatro restrições IK de pernas com ossos auxiliares. Como essas restrições não são um recurso glTF portátil, o exportador do Blender as assa nas amostras das animações. A galeria confirma poses reproduzíveis sem deformação grosseira visível.

## 4. Inventário de animações

Os nomes abaixo são os nomes originais e aparecem no `AnimationPlayer` importado. As durações são as medidas no GLB final e conferidas pela interface da galeria no Godot 4.4, a 30 amostras/s.

| Action | Duração | Uso identificado pelo nome/pose |
|---|---:|---|
| `Attack` | 1,33 s | ataque |
| `Death` | 1,07 s | queda/morte |
| `Eating` | 2,53 s | alimentação |
| `Gallop` | 0,57 s | galope/corrida |
| `Gallop_Jump` | 0,93 s | salto durante galope |
| `Idle` | 3,33 s | repouso |
| `Idle_2` | 3,33 s | variação de repouso |
| `Idle_2_HeadLow` | 4,00 s | repouso com cabeça baixa |
| `Idle_HitReact_Left` | 0,67 s | reação à esquerda |
| `Idle_HitReact_Right` | 0,67 s | reação à direita |
| `Jump_ToIdle` | 1,33 s | transição de salto para repouso |
| `Walk` | 1,07 s | caminhada |

Não há Actions independentes de Trot, Sit, Lie Down, Sleep, Sniff, Look Around, Drink ou um Jump genérico. `Gallop`, `Gallop_Jump`, `Jump_ToIdle` e `Eating` são os clipes mais próximos, sem equivalência assumida para os estados ausentes.

### Causa e correção do recorte de animação

A primeira exportação incluía os doze nomes, mas encurtava clipes: o arquivo 2.79 termina a cena no frame 50, enquanto os strips NLA chegam aos frames 76, 100 e 120. Com `export_frame_range=True`, o exportador glTF respeitava o intervalo global da cena e cortava os canais após o frame 50. Por isso, a primeira importação mostrava `Idle` com 1,67 s e `Idle_2_HeadLow` com 1,67 s, embora as Actions de origem durassem 3,33 s e 4,00 s.

A correção do bake amplia temporariamente `scene.frame_end` até o maior `frame_end` entre os strips NLA (120) e exporta de novo. O GLB resultante agora contém as durações completas listadas acima. A origem `.blend` permanece intacta.

## 5. Cenas e uso

### `FoxVisual3D.tscn`

Raiz `Node3D`, instância do GLB e marcadores `GroundOrigin` e `ShoulderHeight`. Não inclui colisão porque a representação ainda não participa de regras da simulação.

### `FoxAnimationGallery3D.tscn`

Ambiente neutro, chão, referência vertical de 1 m, iluminação com sombras, câmera orbital e interface. No Godot, abrir a cena e executar com **F6**. Usar o seletor para escolher um clipe; os controles permitem reproduzir/pausar, reiniciar, alternar loop e ajustar velocidade entre 0,1× e 2×. Botão direito + arrasto orbita a câmera; roda do mouse aproxima/afasta. Os botões de captura salvam a pose atual ou uma pose de cada clipe em `docs/assets/rap-world-007a/`.

### `FoxWorldPreview3D.tscn`

Instancia o mundo otimizado existente e a representação da raposa no marcador `FoxSpawn`. A prévia encontra a superfície do terreno por raycast, coloca os pés junto ao solo, seleciona meio-dia no sistema atmosférico daquela instância e mostra FPS. A câmera é fixa para esta demonstração. Executar a cena com **F6**.

## 6. Validação gráfica e capturas

O GLB foi reimportado no Blender 5.3 e executado no Godot 4.4 com renderer OpenGL Compatibility. A galeria mostra as cinco superfícies coloridas, esqueleto/skinning, sombra e poses distintas. Foram salvas capturas reais do viewport Godot de todas as 12 animações:

- Idle: ![Fox Idle](assets/rap-world-007a/godot-gallery-Idle.png)
- Walk: ![Fox Walk](assets/rap-world-007a/godot-gallery-Walk.png)
- Gallop_Jump: ![Fox Gallop Jump](assets/rap-world-007a/godot-gallery-Gallop_Jump.png)
- Death: ![Fox Death](assets/rap-world-007a/godot-gallery-Death.png)
- O conjunto completo está em `docs/assets/rap-world-007a/godot-gallery-*.png`.

Capturas do mesmo ponto do preview no mundo:

| Hora visual | Captura |
|---|---|
| Amanhecer | ![Prévia ao amanhecer](assets/rap-world-007a/godot-world-dawn.png) |
| Meio-dia | ![Prévia ao meio-dia](assets/rap-world-007a/godot-world-noon.png) |
| Entardecer | ![Prévia ao entardecer](assets/rap-world-007a/godot-world-sunset.png) |
| Noite | ![Prévia à noite](assets/rap-world-007a/godot-world-night.png) |

**Limitação visual observada:** no marcador atual, o groundcover do mundo otimizado passa em primeiro plano e encobre partes da raposa nessa câmera. A captura registra a composição sem ocultar vegetação nem deslocar o marcador da cena. A aparência e todas as poses podem ser inspecionadas sem obstrução na galeria neutra; a composição do preview no mundo ainda requer avaliação artística.

## 7. Desempenho e preservação

Na janela de 1280×720, renderer Compatibility, máquina com AMD Radeon RX 580 2048SP, a galeria mostrou 59–60 FPS. No preview do mundo, as amostras capturadas indicaram 60 FPS ao meio-dia, entardecer e noite; o primeiro quadro do amanhecer marcou 46 FPS durante a inicialização. São leituras de execução, não um benchmark comparativo; não havia uma medição anterior equivalente para calcular delta de FPS ou chamadas de desenho.

Nenhum modelo, posição de vegetação, terreno, água, estrutura natural, instância MultiMesh, backend, manifesto ou caminhabilidade foi alterado por esta tarefa. A cena do mundo otimizado foi apenas instanciada na cena independente de prévia. A contagem das 10.008 instâncias vegetais não foi regenerada nem reduzida.

## 8. Origem, licença e limitações

O arquivo veio do pacote `Ultimate Animated Animals - July 2021`, em `Blends/Fox.blend`, fornecido pelo responsável do projeto. O pacote identifica “LowPoly Models by @Quaternius” e inclui uma declaração CC0 1.0 Universal. Isso registra a declaração encontrada no pacote, sem presumir direitos de redistribuição sobre outros elementos do pacote.

Limitações restantes: não há mapas UV/textura, as restrições IK são assadas na exportação, o preview no mundo sofre obstrução local pelo groundcover e não foi medida regressão de desempenho contra baseline. Não foi criada animação nova nem iniciado `AnimationTree`, root motion lógico ou integração com o backend. A avaliação artística e qualquer integração futura permanecem fora desta entrega.
