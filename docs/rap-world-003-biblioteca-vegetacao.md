# RAP-WORLD-003 — Biblioteca de vegetação

## Resultado

Foram preservados os 150 FBX originais e geradas 150 cenas reutilizáveis configuráveis pelo Inspector. A galeria e a composição de demonstração são cenas independentes. A cena geográfica principal mantém a vegetação colocada manualmente; o pequeno agrupamento experimental fica somente na cena de prévia.

Não foram alterados o backend, o manifesto, o banco de dados, as regras de caminhabilidade ou o renderer. Não foram baixados recursos nem instaladas dependências.

## Diagnóstico da iluminação e dos materiais

O problema principal era a orientação do `DirectionalLight3D` controlado por `DayNightPreview3D.gd`. A rotação em X aplicava o sinal oposto ao necessário no renderer OpenGL Compatibility utilizado pelo projeto: as malhas recebiam pouca iluminação direta e a folhagem ficava quase toda sob iluminação ambiente. Um teste A/B no Godot 4.4, com a mesma cena e os mesmos materiais, confirmou que a orientação corrigida ilumina o terreno; desligar as sombras ou aumentar a luz ambiente não produziu a mesma correção.

O controlador agora inclina a direção local `+Z` da luz para baixo durante o dia. O início diurno da cena geográfica foi ajustado de `day_fraction = 0.32` para `0.43`, mantendo a energia direta abaixo de `0.9`. A paleta e os materiais não receberam emissão nem aumento artificial de albedo.

Nos FBX de `BirchTree_1`, os materiais importados permanecem distintos: `White`, `Black`, `Green` e `DarkGreen`. A superfície `Green` usa a cor de vértice como albedo, mas a malha importada não contém uma camada de cores de vértice; portanto, não havia multiplicação adicional causada por esses dados. A cena avulsa `birch_tree_1.tscn` tinha um override de material na superfície verde que achatava o material importado. O override foi removido, preservando o transform manual da árvore e herdando os materiais originais do FBX. Os materiais importados têm emissão desativada na prática (`Emission Energy = 0`).

O valor sRGB da grama `#73964B` é convertido uma vez para linear na malha geográfica. A correção de iluminação não altera esse pipeline de cor.

## Inventário e licença

| Categoria visual | Cenas reutilizáveis | Conteúdo de origem |
|---|---:|---:|
| Trees | 94 | Árvores, incluindo coníferas, caducifólias e variantes sazonais |
| Bushes | 11 | Arbustos; modelos de cactos com flores foram agrupados visualmente em Flowers |
| Grass | 12 | Grama e outras plantas rasteiras |
| Ferns | 0 | O pacote não contém FBX de samambaias |
| Mushrooms | 0 | O pacote não contém modelos autônomos de cogumelos |
| Rocks | 21 | Pedras e formações rochosas |
| Logs | 6 | Troncos, tocos e variantes |
| Flowers | 6 | Modelos de flores agrupados a partir das pastas originais |
| **Total** | **150** | Todos os FBX de origem permanecem preservados |

Os cogumelos encontrados em alguns troncos são superfícies de material do modelo original, não recursos independentes. A licença fornecida com o pacote identifica os modelos como Quaternius, sob CC0 1.0. O arquivo da licença foi mantido em `godot/assets/nature/LICENSE.txt`.

Os arquivos-fonte estão em `godot/assets/nature/{trees,bushes,grass,rocks,logs}`. As cenas preparadas estão em `godot/scenes/natures/library/{trees,bushes,grass,ferns,mushrooms,rocks,logs,flowers}`. A classificação visual pode diferir da pasta-fonte; os FBX não foram renomeados nem movidos para formar as categorias da galeria.

## Cenas e Inspector

- `res://scenes/VegetationGallery3D.tscn`: galeria isolada, exposição por categoria, rótulos e hastes de escala de 1 m.
- `res://scenes/VegetationExperimentalPatch3D.tscn`: agrupamento editável de 14 elementos numa área aproximada de 30 × 30 m.
- `res://scenes/WorldGeography3DVegetationPreview.tscn`: prévia que instancia o mundo original e acrescenta o agrupamento como filho de `Vegetation`. Não substitui nem recria a cena principal.
- `res://scenes/natures/trees/birch_tree_1.tscn`: cena avulsa manual do responsável, agora herdando os materiais FBX sem override de cor.

Cada cena da biblioteca tem um nó `VegetationAsset3D` com `asset_id`, categoria, elegibilidade futura para pincel e propriedades de distribuição. Os valores iniciais de referência são escala `0.8–1.2`, inclinação máxima `25°`, espaçamento mínimo `4 m` e rotação aleatória no eixo vertical. São metadados de preparação; não há pincel implementado nem distribuição automática nesta etapa.

Sombras estão habilitadas por padrão. A colisão visual opcional vem desativada e, quando habilitada, usa camada e máscara zero: não participa de consultas de simulação nem muda a caminhabilidade do backend.

## Uso no Godot

1. Abra o projeto `godot/project.godot` no Godot 4.4.
2. No painel FileSystem, abra `res://scenes/VegetationGallery3D.tscn` e pressione **F6** para executar essa cena.
3. A câmera inicia na inspeção livre. Use **W/A/S/D** para mover, **Q/E** para descer/subir, **Shift** para acelerar e segure o botão direito para olhar com o mouse.
4. Pressione **1** para a vista panorâmica e **2** para voltar à câmera de inspeção.
5. Para ver a composição no relevo, abra `res://scenes/WorldGeography3DVegetationPreview.tscn` e pressione **F6**. A cena principal `WorldGeography3D.tscn` continua disponível sem o agrupamento de teste.
6. Para compor manualmente, arraste uma cena `.tscn` de `res://scenes/natures/library/<categoria>/` para o nó `Vegetation` da cena que estiver editando. A árvore manual já existente no mundo principal foi preservada.

Para atualizar a biblioteca depois de adicionar FBX às pastas-fonte, execute na raiz do repositório:

```powershell
.\brain\.venv\Scripts\python.exe .\godot\tools\generate_vegetation_library.py
```

O gerador é idempotente: a validação criou zero cenas novas e pulou as 150 existentes. Ele não sobrescreve cenas configuradas manualmente.

## Composição experimental

O agrupamento contém quatro coníferas, duas árvores complementares, arbustos, plantas rasteiras, rochas, tronco com musgo e flores. As instâncias são alinhadas com `GeographyTerrain3D.height_at()`; a cena não altera o terreno, a malha de colisão, o manifesto ou o backend.

O agrupamento é apenas uma amostra visual, não é uma distribuição final para o mapa. Não foram adicionadas árvores automaticamente à clareira histórica nem preenchido o restante do mundo.

## Capturas gráficas

As imagens abaixo foram renderizadas pelo Godot 4.4 no renderer OpenGL Compatibility, em uma janela gráfica 1280 × 720. Não são montagens nem capturas headless.

### Galeria panorâmica

![Galeria de vegetação em vista panorâmica](assets/rap-world-003-galeria-panorama.png)

### Pinheiro da biblioteca

![Pinheiro individual da biblioteca](assets/rap-world-003-pinheiro-proximo.png)

### Composição experimental no terreno

![Composição de vegetação no terreno 3D](assets/rap-world-003-composicao-experimental.png)

### Vista aproximada à altura dos olhos da raposa

![Composição vista à altura da raposa](assets/rap-world-003-altura-raposa.png)

### Geografia panorâmica com vegetação

![Terreno, rio, lago e montanhas na vista panorâmica](assets/rap-world-003-terreno-panorama.png)

## Validação

Foram executados em uma cópia descartável do projeto, sem o Terrain3D ativo nessa cópia para evitar concorrência pela DLL enquanto o editor do usuário permanecia aberto:

- `validate_vegetation_003.gd`: 150 FBX mantidos, 150 cenas carregadas, materiais Birch herdados, dimensões, colisões de autoria isoladas, câmeras, galeria e alinhamento do agrupamento.
- `validate_world_geography_001b.gd`: terreno de 250 m, seed/regeneração, colisão, relevo, clareira caminhável, água, cenário externo e exportação do manifesto.
- `validate_water_002.gd`: níveis e superfícies do rio/lago, shader, separação, caminhabilidade e determinismo.
- Gerador da biblioteca: reexecução idempotente, `Created 0`, `skipped 150`.
- Inspeção gráfica: Godot 4.4, OpenGL 3.3 Compatibility, AMD Radeon RX 580 2048SP.

Os testes geográfico e hídrico concluíram com código 0. O teste de vegetação concluiu com código 0 e confirmou as cenas e a direção da luz. A validação gráfica foi feita num processo Godot separado usando uma cópia do projeto porque o editor aberto mantém a biblioteca nativa Terrain3D carregada.

## Limitações

- Não há samambaias nem cogumelos autônomos no conjunto fornecido; essas pastas existem vazias para manter a estrutura solicitada.
- A vista panorâmica da galeria mostra todos os modelos em escala reduzida; use a câmera livre para inspecionar cada grupo.
- O terreno de 2 m mantém a triangulação e o nível de detalhe geográfico atuais. Em uma câmera muito próxima pode aparecer aliasing/facetas no relevo; a resolução geográfica não foi reduzida nem remodelada nesta tarefa.
- O agrupamento não representa uma floresta final e os modelos não foram distribuídos por MultiMesh.
- Colisões de autoria são somente auxiliares visuais e não sincronizam com as regras autoritativas Python.

## Arquivos principais

- Iluminação: `godot/scripts/DayNightPreview3D.gd`, `godot/scenes/WorldGeography3D.tscn`.
- Biblioteca e gerador: `godot/scripts/VegetationAsset3D.gd`, `godot/tools/generate_vegetation_library.py`, `godot/scenes/natures/library/`.
- Galeria e câmeras: `godot/scripts/VegetationGallery3D.gd`, `godot/scripts/VegetationGalleryCameras3D.gd`, `godot/scripts/GalleryFlyCamera3D.gd`, `godot/scenes/VegetationGallery3D.tscn`.
- Prévia: `godot/scripts/VegetationPreviewPatch3D.gd`, `godot/scenes/VegetationExperimentalPatch3D.tscn`, `godot/scenes/WorldGeography3DVegetationPreview.tscn`.
- Testes: `godot/tests/validate_vegetation_003.gd`, atualização de direção da luz em `godot/tests/validate_world_geography_001b.gd`.
- Capturas: `docs/assets/rap-world-003-*.png`.
