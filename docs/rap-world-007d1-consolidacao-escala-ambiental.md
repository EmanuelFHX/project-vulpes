# RAP-WORLD-007D.1 — Consolidação da escala ambiental

**Data:** 30 nov. 2026 · **Estado:** implementação e validação técnica concluídas; avaliação artística final continua com o responsável pelo projeto.

## Resultado

A consolidação foi aplicada à cena de autoria e regenerada na cena MultiMesh pelo baker já existente. A cena final mantém **10.009 instâncias**, seus identificadores, modelos, posições X/Z e rotações; não houve execução do gerador de composição. O backup preserva a versão anterior, e as escalas podem ser restauradas a partir dele.

| Recurso | Antes | Depois | Mudança |
|---|---:|---:|---|
| Raízes gerenciadas | 10.009 | 10.009 | nenhuma |
| Pinheiros | 1.092 | 1.092 | nenhuma |
| Bétulas | 253 | 253 | nenhuma |
| Gramíneas/flores | 7.853 | 7.853 | nenhuma |
| Arbustos, rochas e troncos | 811 | 811 | escalas preservadas |
| Baker | 112 lotes / 10.009 malhas | 112 lotes / 10.009 malhas | bake atualizado; zero incompatibilidades |

Os inventários completos estão em [antes](assets/rap-world-007d1/inventory-before.json) e [depois](assets/rap-world-007d1/inventory-after.json); a auditoria detalhada por instância está em [scale-consolidation.json](assets/rap-world-007d1/scale-consolidation.json).

## Escalas efetivas

As categorias foram atribuídas deterministicamente por nome/asset estável e hash; a altura alvo foi sorteada dentro da faixa usando o mesmo identificador. Assim, repetir o processo mantém a classe e a variação. Árvores têm escala uniforme. O tamanho foi limitado por espaçamento entre árvores, envelopes de estruturas naturais e amostragem do rio/lago. O limite de copas é uma aproximação conservadora de círculos em X/Z; não representa teste de colisão da geometria.

| Categoria | Faixa pedida | Alvo por proporção | Altura final observada | Proporção final |
|---|---:|---:|---:|---:|
| Mudas | 0,5–2 m | 67 (5%) | 67 | 5,0% |
| Jovens | 2–5 m | 269 (20%) | 278 | 20,7% |
| Adultas | 5–10 m | 673 (50%) | 944 | 70,2% |
| Grandes | 10–15 m | 269 (20%) | 56 | 4,2% |
| Dominantes | 15–20 m | 67 (5%) | 0 | 0% |

O mapa atual não comporta as cotas solicitadas de árvores grandes/dominantes sem ultrapassar os limites espaciais: a altura final foi restringida para não aumentar mais a sobreposição dos envelopes, entrar em água ou avançar sobre estruturas. Não reposicionei nem removi exemplares. Altura efetiva: **mín. 0,547 m, mediana 5,493 m, P95 9,507 m, máx. 14,639 m**. Dos 1.345 pares de árvores, 868 pares de envelopes circulares se sobrepõem; o maior quociente soma dos raios/distância é 1,250 e nenhum excede o cap de 1,25. Isso indica concentração de copas que merece avaliação visual; não prova interseção de troncos ou malhas. A clareira e a caverna foram verificadas em capturas. Não há checagem volumétrica exata de cada copa/entrada; o teste usa AABBs conservadores de estruturas e mantém posições originais.

Na vegetação rasteira, as faixas finais contam 3.926 baixas (50,0%), 2.749 comuns (35,0%), 942 altas (12,0%) e 236 muito altas (3,0%), em **7.853** instâncias. A geometria horizontal foi preservada; somente o eixo vertical da escala foi ajustado. A auditoria mostrou que os modelos de gramíneas são altos (por exemplo, `grass.tscn`: 1,013 m na escala original), com formas estreitas/facetadas, então reduzir a altura não lhes dá automaticamente uma silhueta larga de gramado baixo. A cobertura continua irregular e permite touceiras altas.

Arbustos, rochas e troncos mantiveram suas escalas. A escala de referência da raposa continuou em 0,577 m. Os arquivos de modelo fonte não foram editados. Os wrappers de cena de árvores/gramas receberam metadados de faixa artística para o Painter, separados das dimensões importadas. Dimensões amostradas: pinheiro 1 = 1,956 × 2,700 × 1,815 m; bétula 1 = 1,702 × 3,574 × 2,480 m; `grass.tscn` = 0,374 × 1,013 × 0,327 m. Assim, 15% da grama está acima de 0,30 m, incluindo a faixa muito alta até 1,00 m, que pode encobrir naturalmente a raposa. O backup original foi verificado por SHA-256: autoria `bb0d1681c51cc274840aeda6b44d66e5c2033aa3fdc15e3e5a2c06d92e776f8a`, otimizada `d5fc06991baa3961e7f42ab6bf6a37f596ac53c7d88d3b1e524bcddd05f1dbca`. SHA-256 atual: autoria `93ff449e8937e0600908b510b2a7e29a3d51f8b8f87d6c6e618c0b108d0ab746`, otimizada `b3610deedc6e126eec02277b206db083fd0276f11c07cad18fe8ec87bf07c022`.

## Painter e persistência

Os presets embutidos agora usam faixas coerentes com os modelos e o chão: floresta densa 1,0–3,8; aberta 0,75–3,0; sub-bosque e margem 0,15–0,65; rochas/troncos 0,8–1,2. O plugin cruza a seleção com os limites artísticos do wrapper, sem alterar biblioteca/importação, e aplica somente escala Y para gramíneas/flores. Faixa de interface: 0,05–8,0. Os presets são pontos de partida, não um distribuidor de percentis por altura nem um ajuste automático por folga local; árvores pintadas grandes ainda precisam de inspeção do espaço.

`WorldGeography3DDecorated.tscn` guarda a composição autoral e o baker produziu novamente `WorldGeography3DDecoratedOptimized.tscn`. O relatório do baker registra as quantidades por asset. A verificação comparou as 10.009 identidades, posições e rotações, alturas das gramíneas, escala uniforme das árvores e preservação das 811 outras escalas. O validador histórico 005C foi atualizado para ignorar somente escala ao comparar transforms com o baseline antigo; continua exigindo a mesma posição, orientação e o único tronco extra já documentado.

## Inspeção gráfica e artefatos de sombra

Capturas comparáveis em 1280×720 foram feitas com a cena otimizada de backup e o bake consolidado, usando as mesmas posições/câmeras. Há vistas da clareira, floresta, coníferas, sopé, caverna, rio e lago; a clareira inclui cinco ângulos e estados parada/em movimento. [Galeria de capturas](assets/rap-world-007d1/captures/). Exemplos: [floresta antes](assets/rap-world-007d1/captures/antes_floresta_parada.png), [floresta consolidada](assets/rap-world-007d1/captures/consolidada_floresta_parada.png), [clareira em movimento](assets/rap-world-007d1/captures/consolidada_clareira_caminhando.png). Nas panorâmicas do rio/lago a raposa fica pequena ou encoberta; a escala não elimina toda obstrução nas regiões densas.

O teste isolado desligou sombras nos 39 lotes de grama/flores apenas durante a captura. Os padrões escuros no close permaneceram visualmente quase iguais; portanto, esta amostra aponta mais para silhuetas facetadas/estreitas da própria cobertura do que para sombras da grama. Não foi possível distinguir bias de sombra/normal bias ou contribuição de outras geometrias por essa comparação. O terreno conserva `cast_shadow = OFF`, a correção de auto-sombreamento existente não foi alterada, e nenhum bias global foi ajustado. [Sombras ligadas](assets/rap-world-007d1/captures/consolidada_clareira_grama_sombras_on.png) e [desligadas só na grama](assets/rap-world-007d1/captures/consolidada_clareira_grama_sombras_off.png).

As capturas demonstram a reprodução técnica, mas não são aprovação artística. Na vista próxima, algumas touceiras continuam parecendo lâminas angulosas; correção de geometria/material é uma decisão artística separada. A vegetação não foi removida nem redistribuída.

## Benchmark

Comparação do bake MultiMesh anterior ao novo bake, mesma câmera panorâmica de `benchmark_world_004d.gd` (`(6,58,92)` → `(15,2,-18)`), 120 quadros de aquecimento, 8 s de amostragem, 1280×720, Godot 4.4 / OpenGL Compatibility, AMD Ryzen 5 5500, RX 580 2048SP. VSync e limite de FPS foram desligados explicitamente; fração do ciclo atmosférico 0,43; sombras direcionais ligadas (`shadow_bias=0,1`, `normal_bias=2,0`).

| Cena | FPS médio | Quadro médio | P95 | Draw calls médios | Primitivas médias | Lotes / instâncias |
|---|---:|---:|---:|---:|---:|---:|
| Otimizada antes | 320,6 | 3,120 ms | 3,823 ms | 569 | 285.664 | 112 / 10.009 |
| Otimizada consolidada | 318,2 | 3,143 ms | 3,841 ms | 569 | 285.664 | 112 / 10.009 |

O delta foi −0,7% de FPS nesta amostra curta; não há aumento de batches, draw calls ou primitivos no monitor. O resultado não reproduz os 31,60 FPS da medição histórica 004D: aquela comparação incluía a cena autoral e a otimizada e usava 20 s de amostra; o estado de VSync não foi registrado pelo benchmark antigo. Este passe mediu apenas as duas cenas otimizadas, explicitamente sem VSync, e por 8 s. A discrepância permanece sem causa isolada; não prova regressão nem ganho comparável. Um A/B da autoria, VSync ligado/desligado e repetições longas ainda é necessário para atribuí-la. Dados completos: [benchmark.json](assets/rap-world-007d1/benchmark.json).

## Validação, arquivos e limites

- PASS: auditoria 007D.1, identidade/posição/rotação, envelope/cap de copa e bake (10.009; 112 lotes; 0 incompatibilidades).
- PASS: preservação 005C (10.008 itens históricos + o tronco extra preexistente).
- PASS: Painter 004A; controladores 007B/007C; cinco rotas geográficas da 007C; validação visual/estrutural 007D.
- PASS: sequências Idle/Walk/Gallop, parada, orientação, subida/descida e ausência de root motion lógico foram repetidas como regressão 007C.
- Inspeção gráfica comparativa e teste de sombras executados em renderer Compatibility; capturas salvas no diretório acima.
- As validações gráficas 005C e 004D terminaram com PASS, mas registraram respectivamente 2 e 6 avisos de textura GL ao encerrar. São avisos de teardown; não foram observadas falhas durante a inspeção, mas não houve teste de sessão prolongada para caracterizar o ciclo de vida desses recursos.

Arquivos principais alterados: `godot/scenes/WorldGeography3DDecorated.tscn`, `godot/scenes/WorldGeography3DDecoratedOptimized.tscn`; `godot/addons/vegetation_painter/vegetation_painter_dock.gd`, `vegetation_painter_plugin.gd`; `godot/scripts/VegetationAsset3D.gd`; wrappers `pinetree_1.tscn`, `birchtree_1.tscn` e cinco wrappers de grama/flor; teste histórico `validate_rap_world_005c_vegetation_preservation.gd`, teste do Painter e documentos da base de conhecimento. Criados: `godot/tools/consolidate_rap_world_007d1.gd`, `godot/tests/audit_rap_world_007d1.py`, `validate_rap_world_007d1.py`, `capture_rap_world_007d1.gd`, `benchmark_rap_world_007d1.gd`, inventários, benchmark e capturas em `docs/assets/rap-world-007d1/`. Modelos fonte, controladores da raposa, backend Python, manifesto, caminhabilidade, geografia, água, estruturas, atmosfera e distribuição horizontal permaneceram preservados. Alterações preexistentes no working tree foram mantidas.

Limites: não há validação artística humana desta composição específica; nenhuma IK foi introduzida; a geometria dos envelopes de copa é conservadora; a distribuição efetiva não atingiu as cotas grandes/dominantes por falta de folga; o diagnóstico de padrões no solo sugere geometria, mas não isolou bias e outros objetos. Não foi produzido vídeo. A revisão independente via subagente não ocorreu: a ferramenta encerrou com resposta alheia ao escopo, então os resultados acima são validações locais, não uma revisão independente.

**Próxima etapa:** aguardar decisão artística sobre esta consolidação. Não iniciar RAP-WORLD-007E sem solicitação/autorização própria.
