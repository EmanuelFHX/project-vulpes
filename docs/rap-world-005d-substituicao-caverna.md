# RAP-WORLD-005D — substituição da caverna principal

**Data:** 2026-11-28  
**Registro histórico:** as seções abaixo registram as etapas anteriores da substituição da caverna. O estado atual da fonte TRELLIS.2, da versão otimizada, das capturas e da validação está em [`rap-world-005d-caverna-trellis.md`](rap-world-005d-caverna-trellis.md). RAP-WORLD-006 não foi iniciado.

## Escopo e preservação

Foram feitos backups antes da pesquisa em `backups/RAP-WORLD-005D-pre-change/` e antes da integração aprovada em `backups/RAP-WORLD-005D-approved-integration/`. O segundo preserva o construtor e as cenas de autoria/execução anteriores à troca. Os candidatos ficaram em `godot/assets/external/cave_candidates/` e a galeria em `godot/scenes/galleries/CaveAssetApprovalGallery3D.tscn`.

A cena de autoria do mapa não foi editada; o visual de `cave-01` é instanciado pelo construtor atualizado. Tocas, abrigos, vegetação, terreno, água, manifesto, caminhabilidade e backend permaneceram preservados. A posição geral do nó da caverna também permaneceu `(-89, 4.60757, -69)`. Não houve compra, instalação de dependências, execução de scripts de terceiros, alteração do renderer global ou escavação do terreno.

## Diagnóstico da caverna atual

As capturas de referência da RAP-WORLD-005C mostram a caverna procedural como volumes escuros e angulares, com cobertura destacada e pouca leitura da passagem. O visual procedural foi trocado pelo kit aprovado, mantendo o nó e os identificadores de estrutura existentes.

## Pesquisa e seleção

Foram avaliadas as seis páginas especificadas. Os critérios principais foram licença declarada na página de origem, forma legível à altura baixa, cavidade modelada, possibilidade de composição modular e custo geométrico. Detalhes de autoria, licença, redistribuição e status de download ficam em [`LICENSES.md`](../godot/assets/external/cave_candidates/LICENSES.md).

| Plataforma / candidato | Resultado |
|---|---|
| Vinish — Cave Kit | Selecionado para galeria: quatro módulos GLB de baixo/médio porte; boca, túnel reto, fechamento e grotto permitem comparar uma passagem com cavidade real. CC BY 4.0. |
| OpenGameArt — Mines and Cave Set | Incluído como alternativa secundária: kit modular de mina com 178 objetos e cerca de 20.990 triângulos no conjunto descrito pela página; CC0. A linguagem visual é mais de mina construída do que caverna de floresta. |
| Kenney — Modular Cave Kit | CC0 e 40 peças conforme catálogo; download bloqueado pela plataforma/cliente, portanto não importado. |
| itch.io — Kynnelo Vyskenon | CC BY-SA 4.0, gratuito; o clique abriu a confirmação de download, mas o arquivo não foi localizado na pasta do projeto nem no diretório local acessível. Não incluído na galeria. |
| 3DAssets.dev — Cave and Crystal Networks | Descartado: a página identifica todos os 94 assets como gerados por IA, fora do perfil desta seleção. |
| Sketchfab — Small Cave Scene with Opening | Descartado por custo indicado de ~2,1 M triângulos / ~1,1 M vértices, inadequado ao alvo de tempo real sem redução substancial. |

## Candidatos importados

### Vinish Cave Kit

Arquivos GLB e mapas JPG permanecem em `godot/assets/external/cave_candidates/originals/`. A montagem reutilizável `VinishCaveModularAssembly.tscn` é usada pelo construtor da caverna; `VinishCaveGrotto.tscn` permanece como alternativa na galeria. Os arquivos de origem não foram editados.

O conjunto modular mostra entrada rochosa, superfície interna, piso e seção de túnel conectada a uma terminação. As capturas internas confirmam uma cavidade tridimensional, não apenas uma face escura. O grotto permanece uma alternativa de apresentação aberta, sem representar sozinho uma passagem fechada.

### OpenGameArt — Mines and Cave Set

O ZIP original foi preservado. Foi extraído o GLB de catálogo e quatro mapas difusos, sem executar o `.blend`, scripts ou instaladores. Materiais locais do Godot vinculam os mapas às superfícies correspondentes. O conteúdo apresenta peças de mina, trilhos e madeira; serve de comparação modular, mas é menos coerente com uma caverna natural em floresta de coníferas.

## Galeria e evidências gráficas

A cena independente `godot/scenes/galleries/CaveAssetApprovalGallery3D.tscn` apresenta os candidatos em área neutra, com rótulos e referência de altura de 0,65 m. A captura foi feita no renderer OpenGL Compatibility numa janela gráfica real (Godot 4.4, Radeon RX 580), em 1600 × 900. A galeria não é uma captura headless.

### Vinish — boca e montagem modular

![Vinish — entrada exterior](../godot/screenshots/rap-world-005d/vinish-mouth-exterior.png)

![Vinish — vista lateral](../godot/screenshots/rap-world-005d/vinish-mouth-side.png)

![Vinish — interior do túnel](../godot/screenshots/rap-world-005d/vinish-interior.png)

### Vinish — grotto

![Vinish — exterior e corte aberto](../godot/screenshots/rap-world-005d/vinish-grotto-exterior.png)

![Vinish — formações internas](../godot/screenshots/rap-world-005d/vinish-grotto-interior.png)

### OpenGameArt — comparação de kit

![OpenGameArt — visão do kit](../godot/screenshots/rap-world-005d/oga-kit-overview.png)

![OpenGameArt — peças de caverna](../godot/screenshots/rap-world-005d/oga-kit-caves.png)

### Referência anterior do mapa

As capturas seguintes comparam a entrada procedural da RAP-WORLD-005C com a integração aprovada na cena de autoria e na cena otimizada.

![Antes — entrada da caverna procedural](assets/rap-world-005c/rap-world-005c-caverna-entrada.png)

## Registro histórico — integração Vinish (substituída)

Em 2026-11-28, o usuário aprovou **Vinish modular**. `NaturalStructureBuilder3D.gd` agora instancia a montagem GLB na estrutura existente `Cave01`, com rotação de 90° para alinhar o túnel ao trecho local de relevo mais suave. A posição global do nó e o ID `cave-01` foram mantidos. Os marcadores `Entrance`, `Interior`, `RestPoint` e `Exit` continuam com os mesmos nomes; suas posições locais foram alinhadas à orientação da montagem: entrada no lado -X, interior/rest point no sentido +X e saída próxima ao módulo final.

O trecho de túnel orientado ao longo da curva de nível varia aproximadamente 0,4 m de altura em 8 m. As capturas reais mostram a entrada, as paredes do túnel e o módulo de fundo. O heightfield não foi editado e não foi necessário abrir o terreno para esta composição visual. Há contato/interseção discreta do relevo no limite inferior distante do interior; não se criou colisão ou comportamento novo.

![Caverna Vinish integrada — entrada](assets/rap-world-005d/map-cave-entrance.png)

![Caverna Vinish integrada — lateral](assets/rap-world-005d/map-cave-side.png)

![Caverna Vinish integrada — interior à altura baixa](assets/rap-world-005d/map-cave-interior.png)

![Caverna Vinish integrada — contexto do relevo](assets/rap-world-005d/map-cave-context.png)

![Caverna Vinish na cena otimizada](assets/rap-world-005d/optimized-cave-entrance.png)

## Arquivos da integração Vinish anterior

- Alterado: `godot/scripts/NaturalStructureBuilder3D.gd` — instancia Vinish na caverna e mantém os marcadores alinhados à nova orientação.
- Regenerado pelo baker: `godot/scenes/WorldGeography3DDecoratedOptimized.tscn`.
- Mantido sem alteração: `godot/scenes/WorldGeography3DDecorated.tscn` — SHA-256 igual ao backup.
- Asset reutilizável: `godot/assets/external/cave_candidates/imported/VinishCaveModularAssembly.tscn` e GLBs originais sob `godot/assets/external/cave_candidates/originals/`.
- Evidência e regressão visual: `godot/tests/capture_rap_world_005d_cave.gd`; benchmark comparativo em `godot/tests/benchmark_rap_world_005d.gd` e `godot/tests/benchmark_rap_world_005d_baseline.gd`.
- Backup recuperável da geometria e cenas anteriores: `backups/RAP-WORLD-005D-approved-integration/`.

## Preservação e baker

A cena de autoria `WorldGeography3DDecorated.tscn` tem SHA-256 idêntico ao backup pré-integração. Assim, os 10.008 elementos do baseline RAP-WORLD-005 permanecem idênticos; o item gerenciado extra já existente (`woodlog_699025`) também foi preservado. O baker informou 10.009 raízes processadas, 112 lotes MultiMesh, zero incompatibilidades e zero raízes recusadas. A cena `WorldGeography3DDecoratedOptimized.tscn` foi regenerada por `bake_world_004d.gd`.

## Validação técnica e desempenho

- `validate_rap_world_005.gd`: passou; sete estruturas, IDs, marcadores, limites, alinhamento ao terreno e superfícies de água presentes nas cenas de autoria e otimizada.
- `bake_world_004d.gd`: sucesso em janela gráfica/OpenGL Compatibility; 10.009 raízes gerenciadas, 112 lotes e zero incompatibilidades.
- `validate_world_004d.gd`: a validação completa de transformações falhou em `grass_2/Model/Grass_2`. A mesma divergência aparece ao validar a cena otimizada preservada no backup anterior à integração; não foi introduzida pela caverna. A validação das sete estruturas e a contagem/ausência de perdas do baker passaram.
- Capturas de entrada, lateral e interior foram feitas em Godot 4.4, OpenGL Compatibility, AMD Radeon RX 580. As capturas do mapa e da cena otimizada estão em `docs/assets/rap-world-005d/`.
- Benchmark otimizado a 1280×720, mesma GPU e janela de 20 s: três medições da cena nova foram 30,89, 30,93 e 30,93 FPS (média 30,92). Duas medições da cena otimizada salva no backup foram 37,15 e 30,89 FPS; a variação entre execuções do baseline mostra ruído de medição. Na repetição pareada, a diferença foi +0,04 FPS para a cena nova. A média da cena nova fica 0,32 FPS (~1,0%) abaixo da referência registrada de 31,24 FPS; não houve impacto consistente atribuível à caverna.
- Os scripts gráficos encerraram com avisos de RIDs/recursos ainda ativos no Godot; as capturas, bake e verificações terminaram e os processos retornaram código zero.

## Decisão artística anterior (substituída)

O usuário havia escolhido **Vinish modular**, depois forneceu seu próprio GLB e pediu que fosse implementado. A atualização posterior no fim deste documento registra a substituição atual. A opção Grotto e o kit OpenGameArt continuam apenas como histórico comparativo.

RAP-WORLD-006 não foi iniciado.

## Atualização: caverna GLB fornecida pelo responsável

O arquivo `sample_2026-11-28T155330.554.glb`, recebido em `C:/Users/User/Downloads/`, foi copiado sem alteração para `godot/assets/external/natural_structures/user_cave/`. É GLB 2.0 com uma malha, um material, duas imagens WebP embutidas e 235.380 posições de vértice. A caixa local mede aproximadamente 0,995 × 0,648 × 1,001 m. O material importado usa a textura original e rugosidade 1.0. Não foram executados scripts do arquivo.

Uma prévia gráfica neutra em três ângulos indicou uma abertura sob um balanço na face local +X; frente e traseira não mostram abertura evidente. A cena usa escala uniforme 4,3 (cerca de 4,3 × 2,8 × 4,3 m) e deslocamento vertical local de 1,42 m para apoiar o limite inferior no terreno. A referência de entrada foi movida para +X; os marcadores `Interior`, `RestPoint` e `Exit` mantêm seus nomes e continuam exclusivamente visuais. O ID estável `cave-01` não mudou.

O construtor agora instancia o GLB do responsável e remove a montagem Vinish antiga no rebuild. A referência ao GLB e uma transformação estática equivalente também foram gravadas na cena otimizada; isso não substitui uma execução do baker. A cena de autoria do mapa permanece byte a byte idêntica ao backup e continua apontando para o construtor, que cria a nova aparência durante a execução. Seu SHA-256 (`a57053e51a191734be2d56506746a4a3e96d0e36f406a7aebf501e254420d308`) coincide com o backup pré-alteração. A inspeção textual conta 10.009 raízes gerenciadas, incluindo o objeto extra preexistente além da composição-base de 10.008; nenhuma transformação vegetal foi regravada. Nenhum heightfield, água, vegetation painter, abrigo, toca, caminhabilidade, manifesto ou backend foi alterado. Não foi aberto o terreno.

### Verificação e limites

- O editor/importador headless do Godot 4.4 retornou código 0 e importou o GLB. Ao iniciar uma execução, inclusive com uma árvore de cena mínima, o Godot terminou com `-1073741819` (violação de acesso / signal 11). Portanto, a captura da caverna integrada, o validador de estruturas, o baker e o benchmark não foram executados nesta revisão.
- A imagem `user-cave-preview-side.png` é uma captura real do asset em um chão neutro, não uma captura do mapa. Ela mostra a face com o balanço e a sombra da cavidade; a avaliação de entrada livre, contato no relevo e aparência final à altura da raposa ainda depende de uma execução gráfica estável.
- A transformação foi calculada pela caixa importada para que o fundo nominal encoste no relevo amostrado. Não há validação visual final contra a inclinação local; se surgir necessidade de escavação, será apresentada uma proposta separada antes de qualquer alteração geográfica.
- Os 235 mil vértices são de uma única peça e podem ter custo superior ao kit modular Vinish. Sem benchmark não há resultado de FPS para a nova caverna; a referência anterior de 31,24 FPS não é apresentada como medição desta versão.
- Backup anterior às alterações: `backups/RAP-WORLD-005D-user-cave-pre-change/`.
- O arquivo `user-cave-preview-front.png` e os ângulos laterais/reversos documentam o modelo antes da integração; as capturas antigas `map-cave-*` continuam sendo apenas evidência histórica do Vinish e não devem ser interpretadas como o resultado atual.

### Arquivos desta atualização

- Asset GLB e arquivos importados: `godot/assets/external/natural_structures/user_cave/`.
- Construtor: `godot/scripts/NaturalStructureBuilder3D.gd`.
- Cena otimizada atualizada manualmente para refletir a instância: `godot/scenes/WorldGeography3DDecoratedOptimized.tscn`.
- Cena de autoria: sem alteração, SHA-256 igual ao backup pré-alteração.
- Captura do asset em vista lateral: `docs/assets/rap-world-005d/user-cave-preview-side.png`.
- Registro de origem e condições de uso: `godot/assets/external/natural_structures/LICENSES.md`.

## Limitações conhecidas

- O download do Kenney foi bloqueado; o do itch.io não foi encontrado no local de trabalho após o navegador confirmar o início. Nenhum deles foi declarado como adquirido.
- O pacote OGA é de mina, não uma caverna florestal pronta.
- A integração é apenas visual. Não adiciona colisão, navegabilidade, navmesh ou comportamento funcional.
- A captura do grotto mostra a peça aberta para inspeção, portanto não se deve inferir que ela, sozinha, fecha uma câmara utilizável.
- A textura do kit é mais detalhada e granulada do que a linguagem Low Poly do restante do mapa; essa diferença continua visível nas capturas integradas.
- A comparação completa de transforms do baker permanece com a divergência histórica da instância `grass_2`; consulte o backup e o resultado descritos acima.

