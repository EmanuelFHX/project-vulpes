# RAP-WORLD-005 — Estruturas naturais

## Resultado

Foram adicionadas sete estruturas visuais independentes à cena de autoria e à cena otimizada. A caverna usa malhas próprias sobre o terreno existente; as duas tocas, os dois troncos ocos e os dois abrigos rochosos são cenas reutilizáveis geradas com recursos nativos do Godot. Nenhuma cavidade foi escavada na malha geográfica.

Os objetos ficam sob `NaturalStructuresRAP005`, fora da vegetação gerenciada pelo Vegetation Painter. Seus IDs e marcadores `Entrance`, `Interior`, `RestPoint` e `Exit` são apenas referências visuais. Não criam entidades de simulação.

## Estratégia da caverna

`GeographyTerrain3D` representa o solo por uma malha de alturas, sem cavidades volumétricas. A caverna foi composta como casca independente em arco facetado: trecho de passagem e câmara principal, cada qual com superfície externa e forro interno, piso de malha ajustado às alturas amostradas e pedras soltas. O eixo interno acompanha o terreno na direção da encosta. A formação em ferradura e a reserva noroeste foram mantidas; a entrada ficou deslocada para um trecho localmente menos inclinado dentro da reserva.

Essa solução mantém terreno, colisões geográficas, alturas e caminhabilidade coerentes. A câmera pode entrar e percorrer a geometria visual, mas o modelo do terreno continua intacto sob as malhas: não existe passagem física escavada para navegação de agentes.

## Inventário e coordenadas

Coordenadas em metros, no referencial do mundo (`x, y, z`). O posicionador consulta o heightfield existente e estabelece `y = altura do terreno + 0,1 m`; os valores abaixo são os registrados pela validação.

| ID | Cena/categoria | Dimensões aproximadas | Posição (x, y, z) |
|---|---|---:|---:|
| `cave-01` | Caverna | entrada 3,5 × 2,55 m; passagem 5,2 m; câmara 6,1 m de largura × 3,0 m de altura; profundidade total 11,1 m | (-89,000; 4,608; -69,000) |
| `burrow-01` | Toca variante 1 | 0,90 m de largura × 0,58 m de altura × 2,55 m de profundidade | (-78,000; 2,204; 28,000) |
| `burrow-02` | Toca variante 2 | 1,16 × 0,68 × 2,55 m | (-92,000; 3,225; 104,000) |
| `hollow-log-01` | Tronco oco variante 1 | 1,32 m de diâmetro × 4,50 m de comprimento | (-94,000; 2,273; 38,000) |
| `hollow-log-02` | Tronco oco variante 2 | 1,56 m de diâmetro × 5,10 m de comprimento | (23,000; 2,627; 84,000) |
| `rock-shelter-01` | Abrigo rochoso variante 1 | cobertura aprox. 3,63 × 2,10 m; altura visual máx. aprox. 1,25 m | (-53,000; 2,583; -44,000) |
| `rock-shelter-02` | Abrigo rochoso variante 2 | cobertura aprox. 4,63 × 2,10 m; altura visual máx. aprox. 1,40 m | (114,000; 2,622; 30,000) |

As dimensões são envelopes artísticos das malhas, não volumes de colisão. O teto dos abrigos é apoiado por rochas facetadas e deixa uma abertura frontal. Os troncos têm casca e superfície interna separadas, extremidade aberta e piso alinhado ao terreno.

## Cenas e implementação

- `godot/scenes/natures/structures/caves/cave.tscn`
- `godot/scenes/natures/structures/burrows/burrow.tscn`
- `godot/scenes/natures/structures/hollow_logs/hollow_log.tscn`
- `godot/scenes/natures/structures/rock_shelters/rock_shelter.tscn`
- `godot/scripts/NaturalStructureBuilder3D.gd` — malhas, materiais compartilhados e marcadores visuais.
- `godot/scripts/RAPWorld005Placement3D.gd` — posicionamento sobre as alturas já existentes.

As cenas de categoria expõem tipo, ID e variante no Inspector. Para personalizar uma instância, selecione o nó correspondente dentro de `NaturalStructuresRAP005`; para alterar uma família, edite sua cena reutilizável e os parâmetros do builder. Os meshes são reconstruídos deterministicamente ao carregar a cena.

## Preservação e bake

O backup pré-alteração da cena de autoria está em [backups/rap-world-005-prechange-20261127/WorldGeography3DDecorated.tscn](../backups/rap-world-005-prechange-20261127/WorldGeography3DDecorated.tscn). O inventário inicial com nomes, modelos e transforms está em [docs/assets/rap-world-005-vegetation-baseline.json](assets/rap-world-005-vegetation-baseline.json).

A auditoria comparou a cena atual com esse inventário: **10.008 de 10.008** elementos têm nome, modelo e transform idênticos; nenhum registro desapareceu ou foi adicionado. Nenhuma árvore ou escala de vegetação foi alterada para abrir espaço. A cena base, o terreno, água, câmeras, manifesto e backend não foram editados por esta etapa.

O bake existente preservou as estruturas não gerenciadas pelo Painter e produziu a cena otimizada com **112 lotes MultiMesh**, **10.008 instâncias processadas**, **zero raízes incompatíveis** e **265 nós**. A validação de integridade encontrou cada instância de vegetação renderizada uma única vez e preservou a árvore manual.

## Validação

- `validate_rap_world_005.gd`: passou nas cenas de autoria e otimizada; verificou sete IDs únicos em cada uma, malhas com superfícies, marcadores, alinhamento ao terreno, limites do mundo e permanência do rio e lago.
- `validate_world_004b.gd`: passou; confirmou as 10.008 instâncias gerenciadas e a composição manual.
- `validate_world_004d.gd`: passou; 10.008 raízes/instâncias, 112 lotes, zero incompatíveis e transforms do bake íntegros.
- `validate_water_002.gd`: passou; recursos, canal, lago, determinismo e caminhabilidade da água preservados.
- `bake_world_004d.gd`: passou após a inclusão das estruturas; relatório com `ok=true` e zero raízes incompatíveis.
- Inspeção gráfica: as sete estruturas foram renderizadas no OpenGL Compatibility e inspecionadas junto às capturas em nível do solo e panoramas. O panorama otimizado abaixo veio de uma captura gráfica standalone; a captura auxiliar por SubViewport produziu quadro preto ao trocar a cena otimizada.

### Desempenho

Benchmark standalone da cena otimizada: **31,05 FPS** (amostra repetida: 31,04), média de quadro 32,21 ms e P95 de 33,01 ms. Referência RAP-WORLD-004D: **31,60 FPS**. A diferença é de aproximadamente **−1,7%**, permanecendo acima de 30 FPS.

Condições medidas: Godot 4.4, OpenGL Compatibility, AMD Radeon RX 580 2048SP, janela 1280 × 720, câmera panorâmica fixa do benchmark 004D, 120 quadros de aquecimento e amostra de 20 segundos. A medição inicial feita dentro do editor foi descartada por incluir atividade do editor; os números acima são da execução standalone comparável à metodologia 004D.

## Capturas

As imagens estão em `docs/assets/`, em PNG 1440 × 900, exceto o panorama otimizado capturado na janela standalone do benchmark.

![Entrada da caverna](assets/rap-world-005-caverna-entrada.png)

![Interior da caverna](assets/rap-world-005-caverna-interior.png)

![Toca 01](assets/rap-world-005-toca-01.png)

![Toca 02](assets/rap-world-005-toca-02.png)

![Tronco oco 01](assets/rap-world-005-troncos-ocos.png)

![Tronco oco 02](assets/rap-world-005-tronco-oco-02.png)

![Abrigo rochoso 01](assets/rap-world-005-abrigos-rochosos.png)

![Abrigo rochoso 02](assets/rap-world-005-abrigo-rochoso-02.png)

![Estruturas à altura aproximada da raposa](assets/rap-world-005-altura-raposa.png)

![Panorama da cena de autoria](assets/rap-world-005-panorama-autoria.png)

![Panorama da cena otimizada](assets/rap-world-005-panorama-otimizada.png)

## Limitações conhecidas

- A caverna e as tocas são cascas visuais sobre um heightfield; o solo original ainda existe sob elas. A integração com navegação física exigirá uma etapa geográfica aprovada separadamente.
- Não foram adicionados colliders, regras de acesso ou comportamentos funcionais. Marcadores são referências visuais apenas.
- Os abrigos e tocas usam formas Low Poly geradas por malhas simples; alguns ângulos e vegetação próxima reduzem a leitura das entradas nas capturas. Nenhuma vegetação foi deslocada para melhorar enquadramento ou acomodação.
- A captura auxiliar do panorama otimizado por SubViewport fica preta ao substituir a cena em execução. O panorama entregue foi capturado pelo benchmark standalone da própria cena otimizada.

Esta entrega encerra RAP-WORLD-005. Não inicia RAP-WORLD-006.
