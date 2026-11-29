# RAP-WORLD-005C — Pesquisa e integração de assets externos

Data de aquisição e validação: 27/11/2026.

## Resultado

Foi feita aquisição local de três fontes CC0 e integração de dois modelos externos em cenas reutilizáveis: uma entrada de caverna e rochas modulares. Uma terceira peça de caverna foi convertida para GLB e incluída na composição. O backup pré-alteração está em `backups/rap-world-005c-prechange-20261127` (43 arquivos, cerca de 6,14 MB). Na confirmação de colocação no mapa, em 28/11, fiz também um backup localizado em `backups/rap-world-005c-map-replacement-20261128` antes de substituir a geometria serializada antiga.

O resultado é **parcial do ponto de vista artístico**. As capturas reais revelam que a caverna não tem uma câmara interna visualmente convincente, as duas tocas ainda parecem uma composição de blocos sobre o terreno e os modelos locais usados como troncos continuam sem cavidade interna verificável. Os abrigos receberam suporte mais próximo sob o teto, mas continuam com facetas grandes e composição simplificada. As imagens e o inventário registram essas limitações; a etapa não declara aprovação artística completa.

## Pesquisa, candidatos e decisões

Foram pesquisados Quaternius, Poly Pizza, Sketchfab, itch.io, Kenney, OpenGameArt, BlendSwap e Poly Haven, além de alternativas de troncos ocos. O inventário completo, com autoria, licença, formatos, modificações, atribuição e redistribuição, está em [`godot/assets/external/natural_structures/LICENSES.md`](../godot/assets/external/natural_structures/LICENSES.md).

| Fonte/asset | Resultado | Decisão |
|---|---|---|
| Quaternius — Stylized Nature MegaKit Standard | Três rochas médias GLTF, BIN e textura; CC0; pacote e licença preservados | Adquirido e usado como rocha modular na caverna, tocas e abrigos |
| OpenGameArt — Cave Entrance lowpoly, upload de zisongbr, créditos OrbitStudios/Fernando Ferreira | FBX em ZIP, CC0 declarado na página; original preservado | Adquirido, convertido localmente para GLB e usado nas entradas de caverna e tocas |
| OpenGameArt — Low poly cave assets, agdg reject | `cave_stone.obj`, 202 faces, CC0; MTL/textura não disponíveis no arquivo obtido | Adquirido e convertido para GLB com material neutro local; formação de fundo da caverna |
| Kenney — Modular Cave Kit | A página oficial descreve kit de 40 peças CC0; endpoint de download não gerou arquivo local verificável | Candidato adequado, mas não declarado adquirido |
| Poly Pizza — Cave, Danni Bittman | Publicação encontrada como parte 1 de 3, CC BY | Descartado: conjunto incompleto para passagem e câmara |
| Sketchfab — Modular Caves, ToxaGrom | Catálogo indicava CC BY; a página/download retornou 403 no ambiente | Não adquirido |
| BlendSwap — Abandoned Place Low Poly Scene | CC0 conforme a publicação, mas download exige autenticação | Não adquirido; conta externa não criada |
| Poly Haven — Dead Tree Trunk e Dead Tree Trunk 02 | CC0, modelos de 102 mil e 156 mil triângulos, sem cavidade oca | Descartados por custo geométrico e falta da cavidade necessária |
| Alenia Studios — Low Poly Trunks | Troncos com cavidade; página oficial vigente indicava US$5 | Excluído; nenhuma compra realizada |
| OpenGameArt — Wooden Logs, Mish7913 | CC0, porém as peças inspecionadas são troncos maciços | Descartado para a necessidade de tronco oco |
| KernelCAD — Hollow Log | CC0, paramétrico, autoria artística não verificável; rota de download falhou | Não integrado |
| Woshi Gang Studio Gaming — Free Lowpoly Forest 3D | Licença de redistribuição não explícita; publicação sinaliza assistência de IA | Excluído por procedência/licença insuficientes |

Fontes primárias: [Quaternius MegaKit](https://quaternius.com/packs/stylizednaturemegakit), [Cave Entrance no OpenGameArt](https://opengameart.org/content/lowpoly-cave-entrance), [Low poly cave assets no OpenGameArt](https://opengameart.org/content/low-poly-cave-assets), [Kenney Modular Cave Kit](https://kenney.nl/assets/modular-cave-kit), [Poly Pizza Cave](https://poly.pizza/m/8LxPY0LFPb), [Sketchfab Modular Caves](https://sketchfab.com/3d-models/modular-caves-2b73a44c8f91480eb79e4581d9a71d09), [BlendSwap Abandoned Place](https://www.blendswap.com/blend/30342), [Poly Haven Dead Tree Trunk](https://polyhaven.com/a/dead_tree_trunk), [Alenia Low Poly Trunks](https://alenia-studios.itch.io/low-poly-trunks), [OpenGameArt Wooden Logs](https://opengameart.org/content/wooden-logs).

Não houve pagamento, criação de conta, instalação, execução de código fornecido com assets, uso de IA externa ou download de arquivos sem licença declarada. O Blender 5.3 já instalado foi usado somente como conversor local.

## Correções por estrutura

- **Caverna principal (`cave-01`)**: entrada CC0, três variantes de rochas Quaternius em arranjo modular, piso/câmara da cena anterior e uma formação `cave_stone` no fundo. O teto e as paredes continuam sendo segmentos de rocha, não um kit modular de caverna completo. A captura interna mostra pouco detalhe legível; a cavidade não atende ainda ao padrão visual solicitado.
- **Tocas (`burrow-01`, `burrow-02`)**: entradas externas reduzidas e montículos de rocha com tonalidades terrosas e variação local entre as duas cenas. As capturas ainda revelam aparência fragmentada e escura no vão. Não houve alteração de heightfield ou de caminhabilidade.
- **Troncos (`hollow-log-01`, `hollow-log-02`)**: mantidas as cenas reutilizáveis e os modelos Quaternius locais `woodlog`/`woodlog_moss`, com pedras de contato. Não foi adquirido tronco oco: a inspeção gráfica não confirma cavidade real nos modelos disponíveis. Esse requisito permanece aberto.
- **Abrigos (`rock-shelter-01`, `rock-shelter-02`)**: teto rebaixado, apoios laterais ampliados e próximos, parede posterior e variação entre variantes. O registro visual mostra contato melhor entre teto e apoios; ainda há sombras escuras e uma silhueta muito facetada, que requerem revisão artística adicional.

Os identificadores das sete estruturas e os marcadores `Entrance`, `Interior`, `RestPoint` e `Exit` foram preservados. As quatro cenas reutilizáveis continuam separadas por tipo; as implementações anteriores foram mantidas em `godot/scenes/natures/structures/procedural_archive/` e o builder anterior em `godot/scripts/NaturalStructureBuilder3DProceduralArchive.gd`. As composições externas são instanciadas no grupo `NaturalStructuresRAP005` do mapa, e não somente na galeria.

## Organização e arquivos

- Originais/licenças: `godot/assets/external/natural_structures/originals/`.
- Cópias importáveis/conversões: `godot/assets/external/natural_structures/imported/`.
- Inventário: [`godot/assets/external/natural_structures/LICENSES.md`](../godot/assets/external/natural_structures/LICENSES.md).
- Galeria: [`godot/scenes/VegetationStructureGallery3D.tscn`](../godot/scenes/VegetationStructureGallery3D.tscn), montada pelo script correspondente. Contém comparação com as cenas RAP-WORLD-005B, escala de raposa, referências de 1 m e prateleira de assets. A luz neutra está limitada à galeria.
- Conversão repetível da peça cave stone: `godot/tools/convert_005c_cave_stone.py`.
- Capturas gráficas OGL Compatibility: `docs/assets/rap-world-005c/`.

O backup pré-alteração é a recuperação das estruturas e cenas fonte. A cena `WorldGeography3DDecorated.tscn` foi preservada como fonte de autoria; os assets externos e a galeria ficam fora da composição MultiMesh de vegetação.

## Evidências visuais

As capturas foram produzidas pelo Godot 4.4 no renderer OpenGL Compatibility, 1440×900, em AMD Radeon RX 580 2048SP. São imagens do jogo renderizado, não imagens geradas.

| Inspeção | Captura |
|---|---|
| Entrada e rochas da caverna | ![Caverna, entrada](assets/rap-world-005c/rap-world-005c-caverna-entrada.png) |
| Caverna por dentro — limitação visível | ![Caverna, interior](assets/rap-world-005c/rap-world-005c-caverna-interior.png) |
| Toca 1 | ![Toca 1](assets/rap-world-005c/rap-world-005c-toca-01.png) |
| Toca 2 | ![Toca 2](assets/rap-world-005c/rap-world-005c-toca-02.png) |
| Troncos disponíveis — sem oco confirmado | ![Troncos](assets/rap-world-005c/rap-world-005c-troncos-ocos.png) |
| Abrigo 1 | ![Abrigo rochoso 1](assets/rap-world-005c/rap-world-005c-abrigo-rochoso-01.png) |
| Abrigo 2 | ![Abrigo rochoso 2](assets/rap-world-005c/rap-world-005c-abrigo-rochoso-02.png) |
| Comparação RAP-WORLD-005B e composição externa — abrigo | ![Galeria comparativa](assets/rap-world-005c/gallery-abrigos.png) |
| Mundo de autoria | ![Panorama de autoria](assets/rap-world-005c/rap-world-005c-panorama-autoria.png) |
| Mundo otimizado após bake | ![Panorama otimizado](assets/rap-world-005c/rap-world-005c-panorama-otimizada.png) |

## Validação técnica

- `validate_rap_world_005.gd`: passou; sete IDs na cena de autoria e na otimizada, marcadores, alinhamento e limites, rio e lago preservados.
- `validate_rap_world_005c_gallery.gd`: passou; cenas de comparação, assets externos, escala e câmeras presentes.
- `validate_world_geography_001b.gd`: passou; relevo, malha, caminhabilidade, água e limites verificados.
- `validate_water_002.gd`: passou; canal, lake, normais e caminhabilidade verificados.
- `validate_world_004b.gd`: passou; 10.009 raízes gerenciadas no mapa atual, incluindo 1.345 árvores, 371 arbustos, 7.853 coberturas de solo e 440 detalhes; todos os 10.008 modelos/transforms do baseline foram comparados separadamente e preservados.
- `validate_rap_world_005c_vegetation_preservation.gd`: os 10.008 modelos/transforms do baseline RAP-WORLD-005 estão presentes sem divergências. A cena de autoria do backup prévio também continha um item gerenciado extra (`woodlog_699025`, em `(29.336, 2.09649, -27.7923)`) que não consta no baseline; foi preservado sem alteração, sem remover vegetação preexistente.
- `validate_vegetation_painter_004a.gd` e `validate_vegetation_003.gd`: passaram.
- `validate_world_004d.gd`: após o bake gráfico, reportou integridade com 10.009 raízes gerenciadas, 10.009 malhas, 112 lotes e zero raízes incompatíveis. O processo em OpenGL imprimiu avisos de RIDs/recursos ainda usados ao encerrar.
- `bake_world_004d.gd`: sucesso no renderer gráfico; 10.009 instâncias processadas, 112 lotes, 350 nós, saída `WorldGeography3DDecoratedOptimized.tscn`. A tentativa headless foi corretamente recusada porque o renderer dummy não preserva transformações MultiMesh.
- Capturas: doze imagens de inspeção do mundo salvas em `docs/assets/rap-world-005c/`. Corrigi o script para renderizar o mapa otimizado dentro do `SubViewport`; os panoramas de autoria e otimizado agora mostram a mesma cena. Os processos ainda reportam alguns RIDs/recursos gráficos em uso ao encerrar; as métricas e PNGs foram gerados.

## Preservação e desempenho

Antes da substituição do mapa, a cena de autoria tinha SHA-256 `97b3bd47680f2c65655519b5d427e8cba3ba12abc3490e5aa3a5cbefb03b33ba`, igual ao backup pré-alteração. A troca removeu somente 96 filhos visuais serializados sob as sete estruturas; preservou os sete nós instanciados, transformações, marcadores e os blocos de vegetação. A comparação transform a transform confirmou os 10.008 itens do baseline e o item extra preexistente acima. O benchmark otimizado usa OpenGL Compatibility, 1280×720, AMD Radeon RX 580 2048SP, 120 quadros de aquecimento e janela de amostragem de 20 segundos:

| Referência | FPS médio | Tempo médio por quadro |
|---|---:|---:|
| Referência anterior | 31,24 | 32,01 ms |
| Após substituição no mapa e bake | 30,99 | 32,27 ms |
| Diferença | −0,25 FPS (−0,8%) | +0,26 ms |

O bake conserva 112 lotes MultiMesh. O benchmark de autoria foi 23,94 FPS (15.441 draw calls), mas não é comparável à referência otimizada; a comparação válida acima usa o modo `optimized`. O benchmark otimizado atual mediu 804 draw calls e 212.078 primitivas médias.

## Limitações e próximos passos

1. Os serviços/fontes acessíveis não forneceram um asset CC0 ou CC BY, de qualidade suficiente e baixável sem login, para tronco verdadeiramente oco. A página de Kenney é o candidato mais promissor, mas o download não foi obtido.
2. O modelo de entrada de caverna e as rochas adquiridas não constituem um kit de interior completo. As imagens mostram que iluminação ambiente e blocos existentes não resolvem a câmara interna; não foi usada superfície preta como substituto.
3. A composição de tocas e abrigos melhorou em escala/apoio, porém a inspeção gráfica ainda mostra aparência simplificada e sombras de contato muito escuras. Não declarar aprovação artística final.
4. A medição final está 0,3% abaixo da referência informada, dentro de uma variação pequena, sem regressão de ordem relevante observada.
5. A próxima ação indicada é obter autorização/arquivo acessível para um kit de caverna e um tronco oco de qualidade, ou fazer nova rodada artística com assets licenciados. Não foi iniciado o RAP-WORLD-006.
