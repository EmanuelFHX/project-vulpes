# RAP-WORLD-005D — Caverna TRELLIS.2

**Data:** 2026-11-28  
**Estado:** integração visual concluída e validada no Godot 4.4. O GLB original foi preservado; a caverna ativa usa uma cópia otimizada separada com 40.000 triângulos. RAP-WORLD-006 não foi iniciado.

## Importação

O arquivo previsto `godot/assets/external/natural_structures/caves/cave_entrance_trellis.glb` foi preservado sem alteração. O GLB tem 12.239.944 bytes, uma malha, um material, 235.380 vértices, 281.885 triângulos e dimensões locais aproximadas de 0,995 × 0,648 × 1,001 m. Usa `EXT_texture_webp` como extensão requerida e contém dois mapas WebP de 2048 × 2048.

O Godot 4.4 importou o arquivo e extraiu os dois mapas. A inspeção da cena carregada confirmou textura base color e mapa metallic/roughness, material com metallic 1.0 e roughness 1.0, superfície de um lado e normais presentes. Nenhuma conversão foi necessária para a fonte. A cópia exportada otimizada também mantém as duas texturas WebP incorporadas.

O arquivo fornecido é byte a byte igual ao GLB que já estava em `user_cave/sample_2026-11-28T155330.554.glb` (SHA-256 `ff3e598c73e76ab6dd7c7370cbdf348386e0dcc80eefd956bc1f36f3295db790`). As duas cópias foram mantidas; o nome `cave_entrance_trellis.glb` agora identifica a fonte canônica.

## Otimização

O Blender 5.3 já instalado foi usado com Decimate Collapse, sem instalação de dependências. A fonte continua intacta; a cópia `cave_entrance_trellis_optimized.glb` tem 40.000 triângulos e 48.886 vértices, contra 281.885 e 235.380 na fonte. A redução de triângulos é de 85,8%; o arquivo caiu de 12,24 MB para 3,13 MB. O mapeamento UV, as normais, o material PBR e os dois mapas foram mantidos.

A comparação gráfica frontal e oblíqua mostrou a mesma silhueta geral, abertura, rochas e musgo. A versão otimizada tem alterações pequenas em algumas facetas, sem mudança visual dominante. A versão original continua disponível na cena reutilizável sem o sufixo `_optimized`.

![Comparação frontal da fonte à esquerda e da cópia otimizada à direita](assets/rap-world-005d/trellis-original-vs-optimized-front.png)

![Comparação oblíqua da fonte à esquerda e da cópia otimizada à direita](assets/rap-world-005d/trellis-original-vs-optimized-quarter.png)

## Integração ao mundo

A reserva visual existente de `cave-01` foi preservada na posição global `(-89, 4,60757, -69)`. A instância começa na escala uniforme 8, sem alterar o heightfield. O arquivo de origem aponta a entrada para −Z; na reserva, a instância recebe rotação Y de 180° para apresentar a boca para +Z, na descida acessível da encosta. A base foi alinhada ao terreno amostrado; a cena otimizada serializada usa o mesmo assentamento.

A integração ativa usa `cave_entrance_trellis_optimized.tscn`. A cena de autoria continua instanciando a caverna pelo construtor existente, e `WorldGeography3DDecoratedOptimized.tscn` foi atualizada para referenciar a mesma versão otimizada. As outras seis estruturas naturais permanecem nos mesmos lugares.

![Entrada no mapa](assets/rap-world-005d/trellis-map-front.png)

![Vista lateral e contato com a encosta](assets/rap-world-005d/trellis-map-side.png)

![Contexto panorâmico no sopé da montanha](assets/rap-world-005d/trellis-map-panorama.png)

![Vista à altura aproximada da raposa](assets/rap-world-005d/trellis-map-fox-height.png)

## Interior

A inspeção frontal mostra uma abertura real entre as formações, com piso e superfícies rochosas internas. Na captura próxima, a cavidade escurece poucos metros depois da boca e há volumes rochosos próximos ao lado direito. Raios simples na malha, no eixo da entrada e em várias alturas, encontram múltiplas superfícies. No raio central, as interseções se estendem por cerca de 0,30 m de profundidade local, aproximadamente 2,4 m na escala 8; isso descreve a extensão superficial vista por esse raio e não demonstra um corredor livre.

Não há uma seção de túnel ou uma câmara interna independente verificável nesta malha. O visual escuro atrás das rochas não foi tratado como passagem transitável. Os marcadores `Entrance`, `Interior`, `RestPoint` e `Exit` seguem apenas visuais. Nenhuma geometria foi escavada ou editada e nenhuma navegação/colisão foi adicionada.

![Vista interna a partir da boca, usada para avaliar obstruções](assets/rap-world-005d/trellis-map-interior-depth.png)

Uma abertura mais profunda, conexão de túnel ou câmara exigiria uma proposta separada de edição da malha e eventual abertura do terreno, com revisão visual e de caminhabilidade antes de qualquer alteração.

## Preservação

- Backup criado antes desta integração em `backups/RAP-WORLD-005D-trellis-pre-change/`.
- `WorldGeography3DDecorated.tscn` permanece byte a byte igual ao backup RAP-WORLD-005D, SHA-256 `a57053e51a191734be2d56506746a4a3e96d0e36f406a7aebf501e254420d308`. Isso preserva os 10.008 elementos vegetais do baseline e o elemento gerenciado adicional que já existia.
- Vegetation Painter, MultiMesh, tocas, troncos ocos, abrigos, terreno, rio, lago, manifesto, caminhabilidade e backend Python não foram alterados.
- `validate_rap_world_005.gd` passou nas cenas de autoria e otimizada: sete estruturas, IDs e marcadores, alinhamento ao heightfield, limites do mundo, rio e lago.

## Validação e desempenho

As capturas gráficas foram geradas em Godot 4.4, renderer OpenGL Compatibility, AMD Radeon RX 580, 1440 × 900. Incluem comparação fonte/otimizada, vistas frontal e lateral, panorama, altura da raposa e interior. As cenas carregam o GLB, texturas e material. O processo termina com código 0; ao encerrar, o renderer também registra avisos de recursos RID ainda ativos e um aviso de cenário nulo ao trocar o `SubViewport`, sem impedir as capturas.

| Condição | FPS médio | Primitivas médias | Resolução / duração |
|---|---:|---:|---|
| Mundo atual com a caverna otimizada | 31,23 | 287.622 | 1280 × 720, 20 s, VSync ativo |
| Mundo salvo como baseline anterior | 31,19 | 287.622 | 1280 × 720, 20 s, VSync ativo |
| Referência histórica RAP-WORLD-004D | 31,14 | — | referência fornecida |
| Asset isolado, original | 2.472,15 | 281.887 | 1280 × 720, 10 s, VSync desativado |
| Asset isolado, otimizado | 3.579,76 | 40.002 | 1280 × 720, 10 s, VSync desativado |

No benchmark do mundo, a diferença entre a cena atual e o baseline é +0,04 FPS; a atual fica +0,09 FPS sobre a referência histórica. A câmera panorâmica do benchmark mantém a caverna pequena no quadro, por isso esses valores não isolam o custo da malha. No teste dedicado da caverna, a cópia de 40 mil triângulos rendeu cerca de 44,8% mais FPS e reduziu as primitivas médias em 85,8% nas condições medidas. Os resultados são específicos desta GPU e destas câmeras.

## Origem e uso

O modelo foi fornecido pelo responsável e informado como gerado pelo Microsoft TRELLIS.2 a partir de referência artística personalizada. Não foi apresentada uma licença pública. A solicitação autoriza seu uso dentro deste projeto; os termos para redistribuição independente permanecem não especificados. O inventário está em `godot/assets/external/natural_structures/LICENSES.md`.

## Arquivos

- Fonte preservada: `godot/assets/external/natural_structures/caves/cave_entrance_trellis.glb`.
- Cópia otimizada: `godot/assets/external/natural_structures/caves/cave_entrance_trellis_optimized.glb`.
- Cenas reutilizáveis: `godot/scenes/natures/structures/caves/cave_entrance_trellis.tscn` e `cave_entrance_trellis_optimized.tscn`.
- Construtor e cena otimizada do mundo: `godot/scripts/NaturalStructureBuilder3D.gd` e `godot/scenes/WorldGeography3DDecoratedOptimized.tscn`.
- Comparação/importação: `godot/tests/inspect_user_cave_asset.gd`.
- Capturas e regressão estrutural: `godot/tests/capture_rap_world_005d_cave.gd` e `godot/tests/validate_rap_world_005.gd`.
- Benchmarks: `godot/tests/benchmark_trellis_cave.gd`, `godot/tests/benchmark_rap_world_005d.gd` e `godot/tests/benchmark_rap_world_005d_baseline.gd`.
- Ferramentas locais: `godot/tools/optimize_trellis_cave.py` e `godot/tools/inspect_trellis_cave_geometry.py`.

RAP-WORLD-006 não foi iniciado.
