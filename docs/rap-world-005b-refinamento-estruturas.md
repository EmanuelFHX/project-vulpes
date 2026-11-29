# RAP-WORLD-005B — Refinamento artístico das estruturas naturais

## Diagnóstico

As capturas de referência mostravam cascas de arco com perfil regular e pouca variação, malhas de piso com contorno retangular, normais direcionadas para cima também nas faces verticais e rochas com silhueta uniforme. Nas tocas, os volumes laterais encobriam parte da entrada. Nos abrigos, o teto largo e os apoios pouco ajustados ao relevo davam impressão de suspensão.

## Correções

As quatro categorias continuam sendo construídas pela cena reutilizável e pelo `NaturalStructureBuilder3D`; a geometria permanece fora do conjunto gerenciado pelo Painter.

- **Caverna:** arco e câmara com mais segmentos, casca interna com espessura mantida, ombreiras de tamanhos desiguais, crista rochosa, detritos laterais e fechamento irregular ao fundo. Os pisos passaram a ter contornos radiais irregulares e seguem as amostras do heightfield existente. A paleta interna foi clareada; o material continua difuso, sem emissão.
- **Tocas:** entrada e forro com parede mais espessa em proporção à abertura. Os volumes de terra foram reduzidos e deslocados para os lados e para trás, com variações entre as variantes. As peças de contato ajustam a altura ao terreno.
- **Troncos ocos:** superfícies internas e externas mantidas como cascas separadas; piso de contorno orgânico alinhado ao terreno. Extremidades abertas e raízes visuais continuam presentes.
- **Abrigos rochosos:** rochas facetadas com orientação explícita das normais, variação cromática sutil e apoio amostrado no relevo. O teto foi elevado para abrir a cavidade, mantendo sobreposição com os apoios laterais. Sombras próprias das peças pequenas foram desligadas para evitar artefatos nas facetas.

## Preservação e backup

O snapshot anterior à alteração está em `backups/rap-world-005b-prechange-20261127/`, incluindo o construtor, as cenas decorada e otimizada e as capturas originais. A cena de autoria permaneceu byte a byte igual ao snapshot. O posicionador, o terreno, as cenas individuais reutilizáveis, o manifesto e a composição manual não foram editados.

A validação confirmou os sete IDs estáveis, os quatro marcadores por estrutura, as sete instâncias nas duas cenas e as posições originais sobre o heightfield. A compatibilidade 004B confirmou **10.008 elementos gerenciados**: 1.345 árvores, 371 arbustos, 7.853 elementos rasteiros e 439 detalhes, incluindo a árvore manual. A auditoria gráfica 004D encontrou **10.008 transforms de malha**, 112 lotes MultiMesh e zero raízes incompatíveis.

## Testes e desempenho

- `validate_rap_world_005.gd` — passou para autoria e otimizada; IDs, marcadores, malhas, posição, limites e água presentes.
- `validate_world_004b.gd` — passou; composição de 10.008 elementos preservada.
- `validate_world_004d.gd` — passou com renderer gráfico; 10.008 transforms presentes uma única vez, 112 lotes, zero incompatíveis.
- `validate_water_002.gd` — passou; canal, lago, determinismo e caminhabilidade preservados.
- `bake_world_004d.gd` — passou pelo fluxo existente; 10.008 instâncias processadas, 112 lotes e zero raízes incompatíveis. A cena otimizada foi regenerada.

Benchmark otimizado, Godot 4.4, OpenGL Compatibility, RX 580 2048SP, 1280×720, câmara fixa 004D, 120 quadros de aquecimento e 20 s de amostra:

| Referência 004D | Após RAP-WORLD-005B | Variação |
|---:|---:|---:|
| 31,04 FPS | 31,24 FPS | +0,20 FPS (+0,64%) |

A amostra final registrou 32,01 ms por quadro em média, P95 de 32,95 ms e 756 draw calls médios. A diferença é pequena e permanece dentro da variação esperada entre amostras nas mesmas condições.

O teste de integridade MultiMesh usa o renderer gráfico: em modo headless o renderer dummy retorna transforms identidade, portanto esse modo não serve para aprovar a fidelidade do bake.

## Capturas antes e depois

As imagens “antes” foram preservadas no snapshot de backup; as imagens “depois” foram capturadas em OpenGL Compatibility, 1440×900. O panorama otimizado é a captura standalone do benchmark 004D, em 1280×720.

### Caverna

| Antes | Depois |
|---|---|
| ![Caverna antes](../backups/rap-world-005b-prechange-20261127/rap-world-005-caverna-entrada.png) | ![Caverna depois](assets/rap-world-005-caverna-entrada.png) |

![Interior da caverna depois](assets/rap-world-005-caverna-interior.png)

### Tocas

| Antes — toca 1 | Depois — toca 1 |
|---|---|
| ![Toca 1 antes](../backups/rap-world-005b-prechange-20261127/rap-world-005-toca-01.png) | ![Toca 1 depois](assets/rap-world-005-toca-01.png) |

![Toca 2 depois](assets/rap-world-005-toca-02.png)

### Troncos ocos

| Antes | Depois |
|---|---|
| ![Troncos antes](../backups/rap-world-005b-prechange-20261127/rap-world-005-troncos-ocos.png) | ![Troncos depois](assets/rap-world-005-troncos-ocos.png) |

![Segundo tronco oco depois](assets/rap-world-005-tronco-oco-02.png)

### Abrigos rochosos

| Antes | Depois |
|---|---|
| ![Abrigos antes](../backups/rap-world-005b-prechange-20261127/rap-world-005-abrigos-rochosos.png) | ![Abrigos depois](assets/rap-world-005-abrigos-rochosos.png) |

![Segundo abrigo depois](assets/rap-world-005-abrigo-rochoso-02.png)

![Inspeção à altura da raposa](assets/rap-world-005-altura-raposa.png)

![Panorama otimizado](assets/rap-world-005-panorama-otimizada.png)

## Limitações conhecidas

- A caverna continua sendo uma casca visual apoiada sobre o heightfield intacto; a passagem é visual e não escava o relevo. A vista frontal ainda conserva uma leitura de arco alongado. A câmara fica em sombra acentuada com a iluminação global existente, apesar de usar material cinza difuso e geometria interna real.
- As imagens atuais mostram as rochas facetadas com leitura mais clara, mas o abrigo ainda tem um teto largo e baixo-poligonal. Uma composição adicional de pedras menores poderia quebrar mais essa silhueta.
- A vegetação próxima pode sobrepor visualmente algumas estruturas nas câmeras panorâmicas e na toca 2. A composição manual foi preservada conforme o escopo.
- A captura auxiliar em SubViewport registra um aviso do renderer ao trocar para a cena otimizada; por isso o panorama otimizado neste relatório vem do benchmark standalone. As capturas individuais foram feitas com a cena de autoria.

Esta entrega não inicia RAP-WORLD-006.
