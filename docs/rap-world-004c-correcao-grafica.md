# RAP-WORLD-004C — Diagnóstico e correção gráfica

## Resumo

Corrigidos dois defeitos gráficos sem reconstruir nem regenerar `WorldGeography3DDecorated.tscn`:

1. As faixas onduladas do terreno eram auto-sombras da malha triangulada. A cena de diagnóstico reproduziu o efeito com a configuração original e o removeu ao impedir que o terreno lançasse sombras sobre si. A malha continua recebendo sombras de árvores e outros objetos.
2. O perfil original do rio chegava a 17 m onde o relevo já estava baixo. A superfície era calculada a partir de um perfil longitudinal fixo, independente da altitude real do canal. O nível agora é limitado a 1,2 m acima do leito amostrado; a transição do lago permanece controlada pelo código anterior.

A vegetação pintada manualmente foi preservada. Não foram alterados modelos, posições, rotações, escalas, materiais persistentes, backend, manifesto ou renderer.

## Diagnóstico

### Terreno

- A cena decorada contém uma única malha de terreno e a colisão correspondente. O cenário externo é uma malha decorativa separada, iniciada no limite de 125 m; não havia uma segunda malha de terreno sobreposta no interior.
- A grade tem espaçamento de 2 m. Testes visuais temporários desligaram sombras, alteraram bias, esconderam vegetação e terreno, trocaram materiais e substituíram as normais. As faixas persistiam com a malha de terreno visível, mas sumiam quando o terreno deixava de lançar sombras. Isso identifica auto-sombreamento da própria malha; antialiasing e mudanças de resolução não eram a correção.
- A câmera oficial à altura da raposa estava 1,65 m acima da altura amostrada do solo. A vista muito baixa das capturas pode acentuar o padrão, mas não era a causa principal.

### Rio e lago

- As transformações locais/globais da superfície e do terreno coincidiam com erro inferior a 0,000002 m.
- O defeito vinha do nível de água longitudinal fixo, que podia ficar vários metros acima do terreno em trechos baixos. O clamp amostra o terreno no eixo do canal e limita a água a 1,2 m acima do leito. A superfície do lago continua horizontal; a diferença de até 7,233 m entre superfície e fundo amostrado ocorre dentro da bacia do lago, não no canal do rio.
- O ensaio gráfico após a correção mostra o rio dentro do corredor escavado e a ligação ao lago mantida. Não foi implementada física de água.

### Iluminação e vegetação

- O renderer permanece OpenGL Compatibility, em AMD Radeon RX 580 2048SP. A conversão de cor sRGB para linear do terreno passou no teste; não foi identificado erro de espaço de cor no terreno.
- Os materiais amostrados usam vertex color como albedo e `vertex_color_is_srgb=false`; os materiais têm `emission_energy_multiplier=0`. Neutralizar temporariamente o albedo deixou as folhas brancas, então essa alteração foi descartada. A iluminação neutra temporária também não justificou trocar a calibração persistente, que permanece em energia ambiente 1,06, valor já escolhido pelo responsável.
- A folhagem ainda tem contraste baixo em vistas distantes. Os valores de albedo originais são parte da paleta dos modelos. Não foram clareados em massa nem alterados os FBX, pois isso mudaria a aparência artística dos recursos originais sem uma calibração aprovada por espécie.

## Composição preservada e escala

O backup foi criado antes da alteração. `WorldGeography3DDecorated.tscn` continua byte a byte igual ao backup; as correções do terreno e da água ficam nos scripts compartilhados que geram essas geometrias.

Inventário de nós marcados `vegetation_painter_managed` na sessão de diagnóstico:

| Categoria | Instâncias |
|---|---:|
| Árvores | 1.345 |
| Arbustos | 371 |
| Gramíneas e cobertura baixa | 7.853 |
| Rochas | 381 |
| Troncos | 58 |
| **Total** | **10.008** |

Amostragem de altura mundial das árvores existentes:

| Modelo | Instâncias | Altura observada | Escala aplicada |
|---|---:|---:|---:|
| `pinetree_1` | 1.092 | 2,16–3,24 m | 0,80–1,20 |
| `birchtree_1` | 253 | 2,87–4,28 m | 0,80–1,20 |

Os dois modelos ficam abaixo das referências de árvores adultas de 8–15 m e se aproximam de vegetação jovem. A escala manual foi mantida. A cena também contém 18 instâncias com a marca histórica `rap_world_004b_generated`; a maior parte da composição atual é gerenciada pelo Painter e não usa essa marca.

## Desempenho e estabilidade

Medição de uma execução gráfica no equipamento acima, após o carregamento e durante a inspeção:

- Memória estática reportada pelo Godot: aproximadamente 171 MiB.
- Objetos reportados: aproximadamente 31.565.
- Chamadas de desenho no quadro amostrado: aproximadamente 24.358.
- `TIME_FPS` reportado durante essa passagem: 2 FPS.
- O teste gráfico terminou normalmente, sem SIGSEGV ou erros de transformação registrados.

Esses números são uma amostra de uma passagem de diagnóstico, não um benchmark sustentado. O número elevado de chamadas e o FPS baixo são limitações reais da cena com mais de dez mil instâncias; não removi vegetação nem converti os dados para MultiMesh.

## Arquivos alterados e evidências

- `godot/scripts/GeographyTerrain3D.gd`: desativa o lançamento de sombras pela própria malha do heightfield. O terreno continua recebendo sombras.
- `godot/scripts/GeographyWaterPreview3D.gd`: limita o perfil do rio pela altura real amostrada do leito, com folga visual configurável por constante de 1,2 m.
- `godot/tests/validate_world_geography_001b.gd`: verifica a política contra auto-sombreamento e atualiza a expectativa de iluminação ambiente para 1,06 já adotada na cena.
- `godot/tests/validate_water_002.gd`: verifica a folga do canal entre 0,75 e 1,25 m, além das validações anteriores.
- `godot/tests/diagnose_world_004c.gd`: diagnóstico reproduzível, inventário, amostragem de escalas, métricas e capturas gráficas.
- Backup anterior à correção: `backups/rap-world-004c-before/WorldGeography3DDecorated.tscn`, acompanhado de cópias dos scripts e testes afetados.

Capturas gráficas reais em 1280 × 720:

| Antes | Depois |
|---|---|
| ![Vista panorâmica antes](assets/rap-world-004c-before-panorama.png) | ![Vista panorâmica depois](assets/rap-world-004c-after-panorama.png) |

![Vista à altura da raposa](assets/rap-world-004c-after-fox-eye.png)

![Margem do rio](assets/rap-world-004c-after-river-bank.png)

![Margem do lago](assets/rap-world-004c-after-lake-bank.png)

![Teste isolado sem sombras lançadas pelo terreno](assets/rap-world-004c-isolation-terrain-no-shadow-cast.png)

## Validações

Passaram no Godot 4.4:

- `validate_world_geography_001b.gd`: dimensões, seed, malha, colisão, caminhabilidade, água, cenário externo e exportação do manifesto.
- `validate_water_002.gd`: materiais/shader, encaixe no canal, normais, separação rio/lago, determinismo e caminhabilidade; folga do canal amostrada em 1,200 m.
- `validate_vegetation_003.gd`: 150 modelos, cenas reutilizáveis, galeria, composição de exemplo, materiais herdados e iluminação.
- `validate_vegetation_painter_004a.gd`: presets, pintura/remoção, seleção gerenciada, proteção de árvore manual e callbacks.
- Diagnóstico gráfico `diagnose_world_004c.gd`: cena carregada, uma malha de terreno, colisão presente, composição contada, amostragem de alturas e capturas.

`validate_world_004b.gd` foi executado, mas não passou no primeiro critério de contagem: espera pelo menos 150 instâncias ainda marcadas como geradas pela passada 004B. A cena atual contém 18 com essa marca e 10.008 instâncias do Painter; isso é compatível com a composição manual posterior e não indica perda ou redistribuição nesta tarefa. O teste histórico não foi alterado nem relaxado e o gerador não foi executado.

Não houve chamada externa de IA. A cena decorada e os bancos não foram modificados.

## Limitações restantes

- A folhagem dos modelos `pinetree_1` e `birchtree_1` permanece escura em distância. O teste não apontou falha no espaço de cor nem emissão ativa; uma correção mais forte exige calibrar a paleta por superfície/modelo e comparar com a preferência artística do responsável.
- A passagem das árvores adultas ainda não foi feita: os recursos atualmente distribuídos medem cerca de 2,16–4,28 m.
- O grande número de instâncias limita o desempenho. Esta etapa preservou a composição e não fez otimização irreversível.
- O cenário externo continua decorativo. A vista do lago pode mostrar a malha d'água ocupando grande parte do enquadramento por causa da posição próxima da câmera; isso não representa uma nova alteração de geometria.
