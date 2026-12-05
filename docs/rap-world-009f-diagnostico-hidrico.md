# RAP-WORLD-009F — Diagnóstico do impedimento hídrico

**Data:** 2026-12-01
**Escopo:** diagnóstico geométrico e proposta; sem alteração permanente das fontes, terreno, água, caminhabilidade, escala da raposa ou contratos.

## Conclusão

Nas duas âncoras fluviais, há uma causa geométrica comprovada: o terreno ainda está na faixa rebaixada usada para formar o canal, embora a máscara classifique o apoio como caminhável. A superfície visual fica 0,98–1,09 m acima do terreno sob a raposa. No lago, foi medida separação entre focinho e superfície (0,26–0,46 m acima nas poses de cabeça baixa e 0,57–0,71 m horizontalmente), mas a causa entre posição de interação e postura não foi isolada. Nenhum clipe existente comprova uma postura de beber.

O diagnóstico sustenta uma incompatibilidade entre o perfil escavado do rio, a máscara de caminhabilidade e as âncoras fluviais medidas; não é um erro do consumo lógico. Para o lago, a causa de posicionamento/pose permanece indeterminada. A geometria atual não foi modificada. Não há ainda uma posição alternativa, dentro do alcance aprovado, certificada com o marcador anatômico e a malha real. Portanto, **a hidratação física permanece sem certificação e a RAP-WORLD-009F continua NÃO APTO operacionalmente**.

## Método e evidências

A bancada independente [WaterContactDiagnostic3D.tscn](../godot/scenes/WaterContactDiagnostic3D.tscn) instancia o mundo para diagnóstico, seleciona as três entidades e permite vistas transversal, ao nível da raposa e superior. `1`–`3` selecionam a fonte, `F1`–`F3` mudam a vista e `M` alterna o marcador do focinho. Nenhum dado é escrito no manifesto ou na cena de produção.

O script [WaterContactDiagnostic3D.gd](../godot/scripts/WaterContactDiagnostic3D.gd) amostra o perfil do `GeographyTerrain3D` em 49 pontos, a cada 0,25 m, de −6 a +6 m ao longo da linha fonte–apoio. Para cada pose, projeta em XZ cada triângulo das malhas de água renderizadas, seleciona a projeção horizontal mais próxima e interpola a altura nesse ponto. A distância 3D registrada é até esse ponto projetado; ela **não** é garantidamente o mínimo euclidiano global em triângulos inclinados. As componentes horizontal e vertical são registradas separadamente e sustentam a conclusão de separação. Não foi usado collider; a superfície não possui collider. O teste cobre 16 amostras em cada clipe `Idle`, `Idle_2`, `Idle_2_HeadLow` e `Eating` (64 por fonte; 192 no total).

Não há osso de boca/focinho. O marcador experimental `MouthContactPoint` segue, por skinning da superfície preta do nariz, os vértices mais dianteiros do focinho; seu erro de calibração medido foi 0 m. A estimativa presa somente ao osso `Head` desviou até 0,0286 m e não foi usada como medição principal. O marcador é um proxy geométrico da ponta do nariz, não uma definição anatômica de lábios ou prova de contato.

O apoio foi estimado pelas posições dos ossos dos pés/tornozelos contra o sampler do terreno e conferido nas imagens. Esses pontos são proxies, não contatos de sola por colisão. Não há collider de água nem foi adicionada física.

## Causa geométrica

O código de terreno define `river_bed_weight` com transição entre `half_width + 1 m` e `half_width + 11 m` e baixa o terreno em direção a `min(height − 2,8 m, river_level − 1,2 m)` (`GeographyTerrain3D.gd`, funções de altura e caminhabilidade). Já a máscara rejeita pontos apenas dentro de `half_width + 1,2 m`. Assim, uma posição pode ser classificada caminhável enquanto ainda está na longa transição da escavação do canal. Isso explica por que “caminhável” não significou “margem na cota da água”.

`GeographyWaterPreview3D.gd` gera uma lâmina visual conforme o perfil longitudinal do rio, limitada a no máximo 1,2 m sobre o canal; os triângulos não têm deslocamento vertical pelo shader. O perfil medido confirma um canal quase plano abaixo da lâmina, seguido de terreno ascendente do lado do apoio. A diferença observada não é somente offset de renderização: o offset de renderização do rio é 0,025 m, muito menor que os deltas medidos.

No lago, o terreno usa uma bacia rebaixada e a superfície visual corresponde ao nível do lago mais o offset de 0,3 m. A diferença de −0,2275 m entre água e terreno no apoio aprovado é compatível com uma margem acima da superfície; a falha restante é alcance corporal/pose, não uma superfície elevada sobre o apoio.

## Fontes aprovadas — posição e medições

Coordenadas em Godot XYZ e, entre parênteses, Python XY v2. A âncora fica a 1,5 m da posição lógica em distância horizontal, conforme a proposta aprovada. “Vertical focinho–água” é focinho menos água: negativo significa focinho abaixo do plano da água.

| Fonte | Fonte lógica Godot (Python XY) | Apoio Godot | Água − terreno no apoio | `Idle_2_HeadLow`: distância até amostra XZ-projetada / horizontal / vertical | Apoio dos ossos do pé | Parecer |
|---|---|---|---:|---|---|---|
| `water-river-01` | (65,856; 0,338; −15,000) (65,856; 15,000) | (64,356; −0,754; −15,000) | +1,092 m | 1,076–1,300 / 0,770–0,874 / −0,962 a −0,743 m | folga dos pontos ósseos: +0,008 a +0,010 m | Não certificada: focinho abaixo da lâmina, mas lateralmente fora dela; degrau/perfil impede comprovar acesso corporal. |
| `water-river-02` | (78,985; 0,402; 25,000) (78,985; −25,000) | (77,485; −0,578; 25,000) | +0,980 m | 1,040–1,230 / 0,873–0,953 / −0,779 a −0,557 m | folga dos pontos ósseos: +0,016 a +0,017 m | Não certificada pela mesma incompatibilidade de perfil; o focinho está abaixo da lâmina e afastado horizontalmente. |
| `water-lake-01` | (48,880; 0,450; 95,006) (48,880; −95,006) | (47,445; 0,677; 95,441) | −0,228 m | 0,709–0,754 / 0,573–0,708 / +0,258 a +0,457 m | pontos ósseos: −0,075 a +0,142 m no conjunto amostrado | Não certificada: focinho acima e afastado; a causa entre âncora e pose continua indeterminada. Folgas ósseas não provam contato de sola, submersão ou flutuação. |

No clipe `Eating`, o menor afastamento medido foi 1,033 m no rio 1, 1,009 m no rio 2 e 0,702 m no lago. `Eating` não é um clipe de beber e não foi considerado solução. Não existe clipe dedicado de hidratação entre os 12 disponíveis.

O perfil visual e as imagens por fonte estão em `godot/screenshots/rap-world-009f-water-diagnosis/`:

- [Perfil do rio 1](../godot/screenshots/rap-world-009f-water-diagnosis/water-river-01-perfil-view.png), [raposa no rio 1](../godot/screenshots/rap-world-009f-water-diagnosis/water-river-01-Idle_2_HeadLow-pose.png).
- [Perfil do rio 2](../godot/screenshots/rap-world-009f-water-diagnosis/water-river-02-perfil-view.png), [raposa no rio 2](../godot/screenshots/rap-world-009f-water-diagnosis/water-river-02-Idle_2_HeadLow-pose.png).
- [Perfil do lago](../godot/screenshots/rap-world-009f-water-diagnosis/water-lake-01-perfil-view.png), [raposa no lago](../godot/screenshots/rap-world-009f-water-diagnosis/water-lake-01-Idle_2_HeadLow-pose.png).
- Para cada fonte também há vista superior, vista ao nível da raposa, pose `Eating` e a série completa em [measurements.json](../godot/screenshots/rap-world-009f-water-diagnosis/measurements.json).

As capturas mostram a água, o apoio da raposa, o marcador vermelho no nariz e o marcador azul da fonte. `measurements.json` registra coordenadas, nearest point nos triângulos da água, distâncias horizontal/vertical/3D, pontos de apoio e amostras de pose.

## Alcance lógico versus contato corporal

O backend usa `interaction_reach_m` do sensor (1,5 m no ambiente) e `distance_between` até `interaction_position`; a função calcula distância horizontal 2D (`brain/app/perception/sensor.py`). A ação também requer alvo percebido/visível, recurso disponível e quantidade positiva. `_path_is_clear` verifica o segmento caminhável do manifesto e obstáculos lógicos explícitos (`brain/app/simulation/world.py`). Nenhuma dessas verificações consulta os triângulos visuais da água, altura do focinho, pose corporal ou contato com a superfície. Portanto, `drink: succeeded` comprova as precondições lógicas atuais, não contato corporal.

## Alternativas avaliadas

| Alternativa | Resultado | Evidência e impacto |
|---|---|---|
| A — outro apoio mantendo a fonte e alcance | **Não comprovada** | A bancada mede as âncoras aprovadas, não fez uma busca exaustiva de todos os apoios possíveis no raio de 1,5 m com o focinho skinned. A amostragem anterior de 360 pontos do lago não melhorou materialmente o alinhamento e encontrou declive reportado de 40,2°. Isso não certifica as fontes fluviais nem exclui todos os apoios possíveis. Próximo teste seguro: varrer apoios dentro do raio lógico e filtrar sampler/caminhabilidade antes de medir o focinho com orientação para a água, sem gravar coordenadas. |
| B — pose/orientação já suportada | **Inviável com evidência atual** | `Idle_2_HeadLow` não alcança o plano nas três fontes. `Eating` também não encosta e não representa beber. Não há clipe dedicado, IK ou controle de focinho autorizado; deslocar o modelo visual em relação à posição autoritativa foi descartado. |
| C — corrigir geometria hídrica | **Causa identificada; correção permanente aguarda decisão** | No rio, o descompasso entre a faixa de escavação até `half_width + 11 m` e a exclusão de caminhabilidade até `half_width + 1,2 m` deixa uma faixa caminhável rebaixada em relação à água. Alternativas técnicas para aprovação conjunta: refinar o perfil de transição da margem e/ou alinhar a borda da máscara à faixa escavada, avaliando as consequências sobre geografia e navegabilidade. O lago não mostra o mesmo defeito de lâmina elevada; requer solução de posicionamento corporal/âncora ou revisão espacial. Nenhuma alteração foi aplicada. |
| D — reposicionar fontes | **Não recomendado sem nova aprovação** | O arquivo histórico de candidatos propõe deslocar as fontes do rio em cerca de 10,99 m e 20,36 m. Esses candidatos foram medidos com referência ao osso `Head`, não com o marcador do focinho desta bancada; também aproximam os dois pontos fluviais. A amostra alternativa do lago desloca fonte/apoio em cerca de 0,92/0,88 m, sem melhoria material e com declive de 40,2°. Nenhum candidato está certificado ou foi carregado em produção. |

### Recomendação para decisão conjunta

Manter as três fontes e todos os arquivos de produção intactos. Autorizar, em uma próxima rodada ainda diagnóstica, a busca de apoios caminháveis dentro do raio de 1,5 m com o marcador do focinho e as poses existentes; produzir um perfil transversal com coordenadas e capturas para os melhores pontos. Se não houver solução corporal nessa área, Engenharia e World Design deverão escolher entre uma correção localizada do perfil do rio/margem e uma revisão explícita das coordenadas de interação. A borda da máscara de caminhabilidade não deve ser estendida automaticamente: qualquer ajuste precisa revalidar conectividade e barreiras. Para o lago, a alternativa só passa se reduzir a distância focinho–superfície sem exceder declive/caminhabilidade. Não há autorização nesta tarefa para efetivar nenhuma dessas mudanças.

## Arquivos e preservação

Criados para o diagnóstico:

- `godot/scenes/WaterContactDiagnostic3D.tscn` — bancada independente.
- `godot/scripts/WaterContactDiagnostic3D.gd` — perfil, marcador do nariz, apoio e medição na malha renderizada.
- `godot/tests/diagnose_water_body_geometry.gd` — inspeção do esqueleto, skin e superfícies.
- `godot/tests/capture_water_contact_diagnostic.gd` — capturas e amostragem dos quatro clipes.
- `godot/screenshots/rap-world-009f-water-diagnosis/` — 15 PNGs e medições JSON.

`WaterContactDiagnostic3D.gd` recebeu também rótulos de cota e guias de fonte/apoio no gráfico após as capturas. Essa revisão visual não foi capturada novamente; as imagens vinculadas mostram a versão anterior do gráfico, e os números estão no JSON.

Backup pré-alteração: `backups/RAP-WORLD-009F-water-diagnosis-pre-change/`, com hashes em `SHA256SUMS.md`. O working tree já continha muitas mudanças e arquivos não rastreados das etapas anteriores; nenhum foi limpo ou revertido. Não foram editados manifestos, fontes oficiais, terreno, água de produção, máscara, backend, bancos, taxas biológicas, escala/GLB ou cena de produção.

## Validação e limites

- Captura gráfica real em Godot 4.4 Compatibility, com AMD Radeon RX 580 2048SP; as 3 fontes, 3 vistas e 2 poses por fonte foram renderizadas, além da série de 192 amostras.
- Inspeção do projeto em modo headless/editor terminou sem mensagem de erro, mas não substitui a validação gráfica nem executa o runner de varredura de âncoras.
- Uma tentativa de busca angular automática não produziu resultado utilizável; o runner auxiliar foi descartado, portanto não há busca angular comprovada.
- As distâncias são geométricas até a superfície triangular gerada; não medem dinâmica do fluido, deformação da boca ou colisão corporal.
- Os indicadores de apoio usam posições ósseas e observação de imagem, não contato de sola via física.
- Não foi executada uma nova sessão backend/WebSocket; a validação lógica de consumo aprovada previamente não foi repetida porque não resolve o impedimento corporal.
- Nenhuma chamada à NVIDIA, inferência real ou crédito foi utilizado.
- Revisão independente não disponível nesta execução.
- A captura das novas guias de eixo, a varredura exaustiva dos apoios e a revisão humana das imagens continuam pendentes.

## Revisão independente

O subagente testador revisou estaticamente o relatório, código, JSON e capturas. Classificou como **APROVADO COM RESSALVAS**. Apontou que a distância 3D é calculada após projeção XZ e não corresponde necessariamente à menor distância euclidiana para triângulos inclinados; isso foi explicitado acima e o parecer se apoia também nas componentes horizontal/vertical. Também recomendou restringir a causa ao que foi medido e deixar o lago indeterminado; o texto foi ajustado. A revisão não executou runtime, provider ou nova busca de posições.

**Parecer individual:** `water-river-01` — NÃO CERTIFICADA; `water-river-02` — NÃO CERTIFICADA; `water-lake-01` — NÃO CERTIFICADA. A etapa identifica a causa geométrica nas âncoras fluviais avaliadas e mantém o lago indeterminado; não prova impossibilidade em todo o raio de alcance, não aprova operacionalmente a RAP-WORLD-009F e não inicia RAP-WORLD-010.

## Busca sistemática de acessos — complemento — 2026-12-01

Esta busca substitui a afirmação anterior de que não havia varredura do raio: foi executada uma busca gráfica na bancada independente `WaterContactSearchRunner3D.tscn`, sem alterar manifestos ou âncoras oficiais. O centro da busca foi a **posição lógica da fonte**. Para separar geometria de alcance do contrato, cada posição também foi testada contra o anchor de interação atual; não se assumiu que o anchor fosse o centro da região pesquisável.

### Método e limites

- Lattice cartesiano de 0,10 m dentro do disco de 1,50 m da fonte: 709 posições por fonte. Três melhores posições coarse receberam refinamento em lattice de 0,025 m, raio de 0,10 m, novamente limitado ao disco da fonte.
- Em cada apoio aceito pela máscara e pela componente conectada ao spawn, foram avaliadas 16 orientações de yaw e 16 amostras corporais: `Idle`, `Idle_2`, `Idle_2_HeadLow` e `Eating`, cada uma em quatro fases (0,10; 0,35; 0,60; 0,85). O anchor atual foi avaliado separadamente com a mesma amostragem.
- A consulta geométrica usa os triângulos das malhas efetivamente instanciadas `RiverSurface`/`LakeSurface`, com ponto mais próximo 3D em triângulos e índice espacial local. O campo `mouth_projection_inside_water_mesh` informa se a projeção XZ do focinho está sobre a superfície. Nenhuma das melhores amostras ficou sobre a malha pela projeção vertical.
- A tolerância de 0,002 m no JSON é apenas uma verificação numérica de coincidência entre ponto e triângulo; não é tolerância anatômica nem critério de aprovação. Não foi estabelecido um limiar arbitrário para “beber”.
- Os pontos ósseos de pés/tornozelos aproximam apoio, não medem solas ou forças de contato. A grade e a conectividade não detectam colisão com cada instância decorativa. A busca não simula deformação da água, dinâmica de fluido, contato de boca nem uma pose de hidratação inexistente. Os melhores candidatos são, portanto, **mínimos geométricos amostrados**, não prova de postura funcional.

### Resultados

As coordenadas de apoio estão em Godot XYZ; Python XY v2 é `(X, −Z)`. “Delta vertical” é focinho Y menos Y do ponto mais próximo na malha aquática: negativo significa focinho abaixo desse ponto. A distância 3D refere-se ao ponto mais próximo calculado sobre os triângulos; distância horizontal e delta vertical são também apresentados separadamente.

| Fonte | Lattice coarse / refinado | Apoios caminháveis e conectados avaliados* | Anchor atual: menor distância focinho–malha | Melhor candidato amostrado | Alcance atual | Resultado geométrico |
|---|---:|---:|---|---|---|---|
| `water-river-01` | 709 / 180 | 139 conjuntos posição/orientação/pose | 1,051 m | root `(64,456; −0,771; −15,500)`, Python `(64,456; 15,500)`; focinho–malha 0,899 m; horizontal 0,458 m; delta −0,773 m; ponto mais próximo `(65,484; 0,343; −15,958)`; `Idle` fase 0,60; yaw 111,6°; declive 8,7° | 0,510 m do anchor; dentro de 1,5 m | projeção do focinho fora da malha; sem contato mensurável |
| `water-river-02` | 709 / 138 | 117 conjuntos posição/orientação/pose | 1,055 m | root `(77,810; −0,598; 24,725)`, Python `(77,810; −24,725)`; focinho–malha 0,816 m; horizontal 0,590 m; delta −0,564 m; ponto mais próximo `(79,013; 0,376; 24,661)`; `Idle` fase 0,10; yaw 95,7°; declive 4,2° | 0,426 m do anchor; dentro de 1,5 m | projeção do focinho fora da malha; sem contato mensurável |
| `water-lake-01` | 709 / 65 | 27 conjuntos posição/orientação/pose | 0,737 m | root `(47,530; 0,623; 95,581)`, Python `(47,530; −95,581)`; focinho–malha 0,656 m; horizontal 0,521 m; delta +0,398 m; ponto mais próximo `(48,732; 0,450; 95,318)`; `Eating` fase 0,85; yaw 103,6°; declive 38,0° | 0,164 m do anchor; dentro de 1,5 m | projeção do focinho fora da malha; apoio corporal não comprovado |

\* A contagem da tabela é derivada do total de avaliações dividido por 256 (16 yaws × 16 amostras por pose), incluindo coarse e refinamento. Para as malhas de origem foram enumerados 709 pontos coarse em cada disco. O JSON registra ainda, após deduplicação de resultados, 138, 117 e 27 configurações que permanecem no alcance do anchor atual, respectivamente; esses números não são contagens de posições únicas.

No melhor candidato por distância, as folgas verticais dos quatro pontos ósseos de pé foram: rio 1 `[0,002; 0,024; 0,005; 0,029] m`; rio 2 `[0,016; 0,014; 0,017; 0,015] m`; lago `[0,138; 0,144; −0,077; −0,070] m`. No lago, além de haver dois pontos caminháveis/conectados no lattice coarse, o melhor candidato refinado está em declive de 37,99° frente ao limite configurado de 38° e tem dois pontos ósseos abaixo da amostra do terreno. Isso não certifica apoio de patas.

Em relação ao melhor resultado amostrado no anchor, houve redução aproximada de 14,5% (rio 1), 22,6% (rio 2) e 11,0% (lago) na distância 3D focinho–malha. A redução não resolveu o contato: nos três melhores candidatos o focinho permaneceu fora da projeção da malha; nos rios também ficou abaixo da lâmina e lateralmente separado, e no lago ficou acima da água. Todos esses candidatos permanecem a menos de 1,5 m do anchor atual segundo a distância horizontal testada pelo backend. Portanto, não foi necessário propor deslocamento do anchor para explicar estes resultados — mas tampouco se obteve uma postura de hidratação plausível.

O runner testa um melhor resultado por posição/orientação entre as amostras corporais e grava os resultados resumidos no JSON. `orientation_pose_evaluations` é o número de combinações de pose/orientação executadas; não é o número de contatos. A ordem de ranking minimiza a distância geométrica e não pondera apoio, obstáculos decorativos ou plausibilidade comportamental. O estado do modelo e das capturas também limita qualquer conclusão anatômica.

### Capturas da busca

As vistas superiores mostram o disco centrado na fonte (ciano), o anchor atual (amarelo), candidatos dentro do alcance do anchor, candidatos que exigiriam mover o anchor e pontos desconectados. As capturas do melhor candidato permitem inspecionar a pose escolhida; a captura lateral de `water-river-01` mostra duplicação visual/ghost da raposa e não deve ser usada para afirmar apoio ou contato. As vistas superiores e de perfil permanecem evidência da região amostrada, não de colisão física.

- `water-river-01`: [mapa da busca](../godot/screenshots/rap-world-009f-water-diagnosis/water-river-01-busca-superior.png), [perfil](../godot/screenshots/rap-world-009f-water-diagnosis/water-river-01-busca-perfil.png), [candidato lateral — artefato duplicado](../godot/screenshots/rap-world-009f-water-diagnosis/water-river-01-melhor-candidato-lateral.png), [dados](../godot/screenshots/rap-world-009f-water-diagnosis/systematic-search.json).
- `water-river-02`: [mapa da busca](../godot/screenshots/rap-world-009f-water-diagnosis/water-river-02-busca-superior.png), [perfil](../godot/screenshots/rap-world-009f-water-diagnosis/water-river-02-busca-perfil.png), [candidato lateral](../godot/screenshots/rap-world-009f-water-diagnosis/water-river-02-melhor-candidato-lateral.png), [candidato superior](../godot/screenshots/rap-world-009f-water-diagnosis/water-river-02-melhor-candidato-superior.png).
- `water-lake-01`: [mapa da busca](../godot/screenshots/rap-world-009f-water-diagnosis/water-lake-01-busca-superior.png), [perfil](../godot/screenshots/rap-world-009f-water-diagnosis/water-lake-01-busca-perfil.png), [candidato lateral](../godot/screenshots/rap-world-009f-water-diagnosis/water-lake-01-melhor-candidato-lateral.png), [candidato superior](../godot/screenshots/rap-world-009f-water-diagnosis/water-lake-01-melhor-candidato-superior.png).

### Mínimos por clipe — execução gráfica final

O runner foi complementado e reexecutado graficamente para reter, em vez de apenas avaliar, o menor resultado de cada clipe em toda a busca coarse/refinada. Estes mínimos continuam sendo distância geométrica amostrada, não avaliação de uma animação de beber:

| Fonte | Idle | Idle_2 | Idle_2_HeadLow | Eating |
|---|---:|---:|---:|---:|
| `water-river-01` | 0,899 m | 0,899 m | 0,899 m | 0,900 m |
| `water-river-02` | 0,816 m | 0,817 m | 0,818 m | 0,818 m |
| `water-lake-01` | 0,658 m | 0,657 m | 0,656 m | 0,655 m |

Os valores e a configuração de cada mínimo (posição, fase, yaw, focinho, ponto na água, apoio e alcance) estão em `systematic-search.json`, nos campos `best_sample_per_clip` e `anchor_best_sample_per_clip`. A execução final mediu, no anchor atual, 1,0509 m, 1,0544 m e 0,7361 m para rio 1, rio 2 e lago; os melhores resultados foram 0,8987 m, 0,8157 m e 0,6549 m. Isso reduz a distância geométrica, mas nenhuma amostra vencedora dos clipes teve projeção do focinho dentro da malha.

### Parecer por fonte e decisão

- `water-river-01` — **REQUER AJUSTE GEOGRÁFICO** para a interação corporal, caso se exija que o focinho alcance a lâmina: a busca no raio não encontrou focinho projetado sobre a malha; os apoios válidos estão no perfil baixo do canal. Não autoriza alteração nesta etapa.
- `water-river-02` — **REQUER AJUSTE GEOGRÁFICO** pelo mesmo padrão, embora a menor separação amostrada seja menor que na fonte 1. O apoio fica em uma área caminhável/conectada, mas o focinho segue fora da água.
- `water-lake-01` — **REQUER REFINAMENTO CORPORAL** ou uma nova inspeção de apoio/interação: a menor separação ainda é 0,656 m, projeção fora da superfície, declive no limite de 38° e discrepância dos pontos ósseos de patas. A busca não separa de forma conclusiva insuficiência de pose de limitações do apoio discretizado.

Esses rótulos são recomendações diagnósticas, não aprovação para mudar a distribuição ou o contrato. Não foi feita alteração permanente de fonte, anchor, terreno, margem, água, caminhabilidade, escala, modelo ou contrato. Os manifestos e cinco recursos amostrados (manifesto geográfico v2, manifesto funcional, `GeographyTerrain3D.gd`, `GeographyWaterPreview3D.gd`, `FoxVisual3D.tscn`) tiveram SHA-256 idêntico ao backup específico da busca; hashes foram registrados também em `backups/RAP-WORLD-009F-water-search-pre-change/SHA256SUMS-verified.txt`. O backup original não foi sobrescrito.

**Conclusão atualizada:** foi pesquisado sistematicamente o disco de 1,5 m em torno de cada fonte, com refinamento e orientação/pose amostradas. A busca não encontrou um acesso corporal certificado sem alterações. `water-river-01` e `water-river-02` requerem avaliação/aprovação de ajuste geográfico da margem ou de interação; `water-lake-01` requer refinamento corporal e avaliação física adicional. A RAP-WORLD-009F permanece **NÃO APTO operacionalmente**. Nenhuma chamada à NVIDIA, inferência real ou crédito foi utilizado; RAP-WORLD-010 não iniciada.

### Contagem completa e projeção na malha — execução final

A execução gráfica final testou também, para todas as combinações, se a projeção vertical do `MouthContactPoint` caía dentro da malha aquática triangular realmente instanciada. Foram indexados 2.256 triângulos em cada trecho fluvial e 1.408 no lago. Nas três fontes, o resultado foi: zero projeções do focinho dentro da malha, zero contatos numéricos dentro de 2 mm e zero projeções no anchor atual. `closest_projected_sample` ficou vazio. Assim, nenhum contato potencial foi omitido pela tabela de mínimos por clipe.

| Fonte | Pontos coarse no disco de 1,5 m | Coarse caminháveis/conectados | Pontos refinados considerados | Configurações corporais completas¹ | Focinho projetado dentro da malha | Contato ≤ 2 mm |
|---|---:|---:|---:|---:|---:|---:|
| `water-river-01` | 709 | 55 | 180 | 139 | 0 | 0 |
| `water-river-02` | 709 | 36 | 138 | 117 | 0 | 0 |
| `water-lake-01` | 709 | 2 | 65 | 27 | 0 | 0 |

¹ Uma configuração corporal reúne 16 orientações × 4 clipes × 4 fases (256 amostras). Os totais efetivamente executados foram 35.584, 29.952 e 6.912 amostras, respectivamente (72.448 no total). Os 709 pontos são a enumeração coarse a 0,10 m. O refinamento usou passos de 0,025 m, raio de 0,10 m em torno de três regiões promissoras; “refinados considerados” inclui pontos posteriormente descartados. As configurações completas correspondem a `orientation_pose_evaluations / 256`; não são o total de células enumeradas. `walkable_connected` contabiliza os pontos coarse aprovados. O JSON é a fonte para as contagens e filtros por ponto.

Os mínimos finais de distância 3D focinho–malha foram: rio 1 **0,8987 m**, rio 2 **0,8145 m** e lago **0,6577 m**; nos anchors atuais, **1,0509 m**, **1,0538 m** e **0,7390 m**. As orientações vencedoras foram amostradas sobre os clipes existentes; isso não equivale a uma postura de beber. No melhor candidato do lago, o declive é 37,99° diante do limite configurado de 38°, e as folgas dos quatro pontos ósseos de pé são +0,138, +0,144, −0,076 e −0,069 m. Esses ossos não representam a sola nem comprovam colisão/apoio. Nos rios o focinho está abaixo da lâmina e lateralmente fora do recorte; no lago permanece acima e afastado.

As capturas da seção anterior são da execução gráfica atual. A lateral de `water-river-01` tem duplicação/ghost da raposa e não prova contato ou apoio; mapas e perfis mostram amostragem da região, não colisão física, e parte da legenda do painel diagnóstico está cortada no enquadramento. A malha aquática foi amostrada por triângulos renderizados, não por plano infinito. A água não tem collider e nenhuma física hidrodinâmica foi inferida.

### Parecer final da busca por fonte

- `water-river-01` — **REQUER AJUSTE GEOGRÁFICO** ou decisão conjunta sobre o critério de interação: nenhuma pose/configuração testada projetou o focinho para dentro da malha; mínimo de 0,8987 m. Nada foi alterado permanentemente.
- `water-river-02` — **REQUER AJUSTE GEOGRÁFICO** ou decisão conjunta sobre o critério: nenhuma projeção na malha; mínimo de 0,8145 m. Nada foi alterado permanentemente.
- `water-lake-01` — **REQUER REFINAMENTO CORPORAL** e nova validação de apoio: mínimo de 0,6577 m, declive quase no limite e folgas dos pontos ósseos inconsistentes. Nada foi alterado permanentemente.

Esta busca sistemática foi concluída sem encontrar acesso corporal certificado nas condições permitidas. Os anchors, coordenadas funcionais, terreno, água, composição, caminhabilidade, escala/modelo e contratos permaneceram intactos. O resultado não autoriza ajustes permanentes; a RAP-WORLD-009F segue **NÃO APTO operacionalmente** até decisão conjunta e nova validação. Zero inferências, chamadas reais à NVIDIA ou créditos; RAP-WORLD-010 não iniciada.

## Revisão do critério pelo responsável — 2026-12-02

O responsável pelo Project Vulpes decidiu que o contato anatômico exato entre focinho e água não é impeditivo para a versão inicial. Esta decisão substitui somente o critério de aceitação operacional; não altera nem reinterpreta os resultados geométricos acima. A busca de 72.448 amostras, as capturas e os pareceres negativos por fonte permanecem intactos como registro histórico e limitação visual conhecida.

Não foi realizada nova busca corporal, nem houve alterações permanentes. Os anchors e as três fontes preservam suas coordenadas. O adaptador de ações associa `drink` a `Idle_2_HeadLow` apenas após `action.started` autoritativo, com indicação explícita de caráter provisório e sem afirmar contato físico.

Com o critério revisto, as provas operacionais existentes de consumo backend→WebSocket→Godot nas três fontes continuam aplicáveis. Consulte a seção “Revisão do critério de hidratação” no [relatório integrado RAP-WORLD-009F](rap-world-009f-experimento-integrado.md) para resultados, testes finais e veredito. A ausência de contato anatômico comprovado deixa de ser falha impeditiva, mas continua uma oportunidade de refinamento corporal futuro.
