# Project Vulpes V1.0 — confiabilidade cognitiva

## Operação 4 — planos estratégicos e eficiência (2026-12-06)

Auditoria somente leitura da operação `89f3af1c8aa54bebb03e2ced237b1414`, sessão `2f288330db254ae1aef7b54b2a6e9e20`, no banco V3. A operação reservou 4 chamadas, 20.648 tokens e 8 slots de ação; os tokens foram reportados e reconciliados. O relógio avançou do tick 6 (08:02:33) ao tick 12 (08:05:33), em seis ações de observação de 30 segundos.

| Métrica | Resultado recuperável |
|---|---:|
| Inferências | 4 |
| Decisões aceitas / rejeitadas | 2 / 2 |
| Planos iniciados / concluídos | 2 / 2 |
| Ações físicas concluídas | 6 observações |
| Etapas continuadas sem nova inferência | 4 (duas por plano) |
| Slots reservados sem ação concluída | 2 de 8 |
| Inferências por ação concluída | 0,667 |
| Ações concluídas por inferência | 1,5 no total; 3 por decisão aceita |
| Descobertas / evidências de aprendizado significativo | 0 / 0 |

As duas decisões rejeitadas aparecem como `StrategicPlanValidationError`, `finish_reason=stop` e mensagem genérica “Plano incompatível com as opções autorizadas.” O banco preserva somente um trecho inicial da resposta; não contém o plano completo, prompt, opções autorizadas ou código específico da regra violada. Não é possível distinguir retrospectivamente entre divergência da primeira etapa, etapa não autorizada pela percepção ou recurso não observado. As duas decisões aceitas iniciaram planos de três observações e ambos foram concluídos.

Os seis eventos foram observações em cinco orientações distintas (−180°, −135°, −90°, −45° e −135° repetido); os seis snapshots de percepção retornaram `visible_objects=[]`. A posição registrada permaneceu (0, −3). Houve registros episódicos/espaciais operacionais, mas nenhuma descoberta, nenhum conhecimento semântico/procedural novo e nenhuma experiência significativa de aprendizado. O ajuste de persistência 52→53 foi associado a seis evidências do objetivo concluído; não há evidência suficiente para afirmar que observações repetidas causaram o ajuste.

### Correções desta continuação

- Códigos sanitizados de rejeição (`plan-first-step-mismatch`, `plan-step-not-authorized`, `plan-resource-not-observed`) passam a acompanhar o ciclo e o snapshot e são explicados no Observatório.
- Erros de validação do plano deixam de contaminar o estado mutável do provider, evitando diagnóstico antigo em ciclo posterior aceito.
- A etapa executora de um plano não é publicada como nova justificativa do modelo; a intenção original é mantida enquanto o plano está ativo.
- Contexto recente de observações registra apenas direção e IDs percebidos, permitindo avaliar novidade sem oferecer entidades globais ou bloquear observações consecutivas.
- Projeção do ciclo retornado e snapshot ficaram consistentes quanto a intenção e diagnóstico.

As subcausas das duas rejeições históricas permanecem indeterminadas porque os dados necessários não foram persistidos. As correções melhoram o diagnóstico futuro e não reclassificam os registros antigos.

### Revisão e verificação

Revisão independente estática: sem achados de integridade no contrato de reason codes, ciclo inválido seguido de válido, projeção da intenção e estado de operação. Ressalva: a causa exibida para `limit_reached` é inferida dos contadores; quando uma nova reserva é recusada por tokens restantes menores que a reserva conservadora, mas `tokens_reserved < max_tokens`, a UI pode dizer “limite operacional” em vez de “limite de tokens”. Isso não afeta esta operação, que atingiu 8/8 slots de ação. O revisor também observou que não executou testes; a validação dinâmica foi executada separadamente nesta continuação.

Os testes direcionados passaram (73 antes do teste de persistência após retomada; a suíte completa abaixo inclui essa regressão). O teste Godot headless do Observatory passou. Suíte Python completa: 520 passed, 2.621 warnings. `compileall`, `pip check` e `git diff --check` passaram. Nenhuma inferência real foi realizada.

O banco não recebeu comandos de escrita nesta continuação. O hash consultado no encerramento foi `456dcc1114a69d471ccc54780132719c769eeeb87dc271d2f581a2155ad81292` (851.968 bytes), estável em duas leituras próximas. Há uma divergência em relação ao hash de 684.032 bytes anotado no checkpoint anterior desta conversa; portanto, não afirmo identidade binária entre aqueles dois checkpoints. Esta continuação não abriu o banco para escrita nem executou testes contra ele.

## Resultado

A operação `43ab1ced63f541c6b7bfaf7ffc4ee6ec` não falhou por limite de saída ou JSON malformado. As cinco respostas tinham JSON parseável, `finish_reason=stop` e uma decisão principal `observe` coerente com as opções disponíveis. O erro ocorreu ao validar as quatro etapas de plano: o modelo usou cada etapa no formato direto `{kind, parameters}`, enquanto `ProposedPlanStep` aceitava somente `{action: {kind, parameters}}`. O prompt pedia que a primeira etapa repetisse `action`, mas não definia a forma do objeto da etapa. O schema rejeitou cada plano antes do executor e, sem alteração do estado, a operação pediu nova decisão até o limite de cinco falhas.

O contrato agora aceita as duas representações equivalentes de etapa. A forma direta emitida pelo modelo é normalizada para a forma interna existente; campos desconhecidos, combinações ambíguas e ações/parâmetros/alvos não autorizados continuam sendo rejeitados. O prompt agora declara a forma direta que o modelo já produziu. Não foi adicionado fallback para ações inválidas, retry de transporte, ou suporte a ações fora das opções disponíveis.

## Registro das tentativas

Os ciclos estão em `cognitive_cycles` e as reservas em `persistent_real_attempts` no banco original, consultado em modo somente leitura. Os cinco registros mostram o mesmo conjunto de campos rejeitados: `plan.0` a `plan.3`, cada um com `action` ausente e `kind`/`parameters` extras. `reasoning_content_present=false` em todos.

| Tentativa | Tokens entrada/saída/total | Saída (caracteres) | `finish_reason` | Decisão e trecho sanitizado persistido |
|---|---:|---:|---|---|
| 1 | 5206 / 134 / 5340 | 472 | `stop` | `observe`, heading −45°. Objetivo: obter informação visual; intenção: “Quero observar melhor esta área.” Excerpt começa `"plan":[{"kind":"ob...` |
| 2 | 5086 / 132 / 5218 | 475 | `stop` | `observe`, heading −180°. Intenção de observar em direções diferentes; excerpt começa com plano em forma direta. |
| 3 | 5086 / 122 / 5208 | 443 | `stop` | `observe`, heading −180°. Objetivo de explorar; excerpt começa `"plan":[{"kind":"ob...` |
| 4 | 5086 / 142 / 5228 | 522 | `stop` | `observe`, heading −135°. Intenção de observar outra direção; excerpt começa com plano em forma direta. |
| 5 | 5086 / 129 / 5215 | 469 | `stop` | `observe`, heading −135°. Intenção de mapear a área; excerpt começa com plano em forma direta. |

As cinco usaram 26.209 tokens totais reportados e reservados; não houve divergência de reconciliação. O teto de saída era 768 tokens, as respostas tiveram 122–142 tokens de completion e terminaram com `stop`, portanto truncamento não explica a falha. O formato do plano é comprovado também pelos 12 caminhos de validação persistidos por ciclo. O conteúdo final completo e o prompt/contexto não foram armazenados; os excertos limitam-se a 256 caracteres. Não é possível recuperar o restante das etapas, nem atribuir uma versão de prompt ou SHA de build à operação. Nenhum raciocínio privado foi persistido.

## Comparação com a operação 2

A operação `3ba281953c1c461ca11165a54021c46d`, no mesmo session ID, usou o ambiente com sufixo `physiology-v2`: nove chamadas, seis ações executadas, duas saídas `InvalidJSON` e uma tentativa com alvo indisponível. A operação 3 usou o ambiente de existência contínua com fisiologia V3 e não executou ação alguma. Ambas tiveram teto de saída de 768 tokens. A causa observada na operação 3 é posterior ao parsing JSON, na validação de `CognitiveDecision.plan`; não é uma falha de token ledger nem de comunicação NIM.

O banco não registra a versão do código, SHA do commit ou versão do prompt de cada operação. Assim, a diferença de ambiente está comprovada, mas não é possível provar que a fisiologia V3 causou o problema. A causa concreta é a incompatibilidade entre o formato direto das etapas produzido pelo modelo e o schema aninhado, agravada pela ausência de exemplo/formato explícito para `plan` no prompt. O executor não foi responsável e corretamente não aplicou nenhuma ação.

## Contrato e limites de confiança

- `ProposedPlanStep` normaliza `{kind, parameters}` para o modelo interno e continua aceitando `{action: {...}}`, usado por providers e planos existentes.
- A primeira etapa ainda precisa corresponder exatamente à ação principal. Cada etapa precisa estar disponível ou ser uma aproximação futura expressamente permitida pelo contrato; consumo continua exigindo recurso observado e disponível. O limite permanece em oito etapas.
- Testes cobrem as sete ações existentes no formato plano direto, parse NIM simulado, plano multi-ação com retomada sem chamada adicional, campos desconhecidos/conflitantes e rejeição segura de alvo futuro não percebido, sem tick ou ação.
- Objetivo, intenção declarada, estratégia/plano, ação e resultado permanecem separados. Nenhum campo de justificativa foi convertido em intenção.

### Respostas estruturadas NVIDIA

A documentação geral do NVIDIA NIM para geração estruturada descreve JSON Schema por `nvext.guided_json` e recomenda esse caminho em vez de `response_format={"type":"json_object"}`. Isso documenta a capacidade geral dos servidores NIM. A referência oficial do endpoint específico `nvidia/nemotron-3-ultra-550b-a55b` não confirma nessa documentação a compatibilidade de `nvext.guided_json` com o endpoint hospedado configurado pelo projeto. Portanto o provider permanece sem `response_format`/`guided_json`; não foi enviado parâmetro potencialmente incompatível nem feita inferência para testar suporte.

Fontes consultadas: [NVIDIA NIM structured generation](https://docs.nvidia.com/nim/large-language-models/1.12.0/structured-generation.html) e [referência do endpoint Nemotron 3 Ultra](https://docs.api.nvidia.com/nim/reference/nvidia-nemotron-3-ultra-550b-a55b-infer). A compatibilidade específica deve ser confirmada documentalmente antes de habilitar geração constrangida.

## Diagnóstico e Observatório

O ciclo agora registra mensagem sanitizada específica quando a validação falha em `plan.*`. O snapshot do runtime inclui `result_error`; o Observatório distingue conexão ativa de operação cognitiva ativa, indica operação encerrada por resposta rejeitada e mostra uma explicação legível no fluxo. Não expõe trecho bruto, credencial, reasoning, prompt ou IDs internos no texto principal.

Os registros já persistidos de operação 3 continuam inalterados. A interface corrigida só se aplica aos novos snapshots/eventos; nenhuma tentativa foi reclassificada retroativamente.

## Integridade da existência e ledger

A sessão segue em tick 6, dia 1 às 08:02:33 (153.000.000 µs), aproximadamente em `(0, -3)`, com saúde 100, energia 88,9847, fome 20,0459 e sede 25,0612. As tentativas inválidas não produziram eventos de ação, avanço temporal, alteração fisiológica, consumo ou plano executado. A identidade, descobertas, memórias, perfil, recursos e os três ledgers permanecem como registrados. O checkpoint V3 e o banco foram apenas consultados em modo somente leitura durante o diagnóstico; SHA-256 observado: `4e7781a6bbe55f48c1ee09aa186872b3cffb97a630a7bd5bb345b2f3884f8451` (684.032 bytes). A operação 3 continua `failed`, cinco chamadas/tentativas, 26.209 tokens reservados e reportados, cinco slots de ação reservados. Não foi reiniciada nem reutilizada.

## Validação desta correção

- Testes direcionados cognitivos, runtime persistente, diagnóstico NIM e ledger: **98 passed**.
- Suíte completa do projeto (`brain/tests`, executada a partir de `brain`): **516 passed, 2.612 warnings**. `compileall`, `pip check` e `git diff --check` passaram. Os warnings são os avisos existentes de depreciação Starlette/pytest-asyncio.
- Godot 4.4 headless: `test_cognitive_observatory_tabs.gd` passou após adicionar diagnóstico de resposta rejeitada; as fixtures agora distinguem intenção declarada de justificativa.
- O teste usa provider/SQLite mock e confirma plano plano de duas ações, persistência e retomada sem nova inferência. Caso negativo com alvo oculto é rejeitado sem ação nem avanço de tick.
- Revisão independente: o primeiro passe encontrou dois defeitos reais na UI (ciclo inválido confundido com operação encerrada e diagnóstico procurando campos ausentes do payload). Ambos foram corrigidos. O revisor aprovou estaticamente o follow-up, confirmando que `running + invalid_response` continua ativo, `failed + provider_error` indica falha do provedor e a UI lê o `result_error` efetivamente enviado por `safe_cycles`. O revisor não executou testes; o teste Godot headless local passou.
- Não foi feita execução gráfica interativa nesta correção; a validação da apresentação é headless e limitada ao estado/texto do painel.
- Zero chamadas NVIDIA e zero créditos nesta correção. Nenhum banco histórico ou ledger foi alterado.

## Estado e próximo passo

A causa desta falha está corrigida e validada offline; isso não certifica outras respostas reais nem torna a V1.0 concluída. Não há autorização atual para nova operação. A próxima operação real permanece bloqueada até nova autorização pessoal específica, após revisar o escopo e os resultados da suíte final. A existência V3 pode ser recuperada na mesma sessão, mas a operação `43ab...` permanece encerrada.

## Continuação — percepção e exploração (2026-12-06)

### Resultado da quarta operação

Leitura somente leitura do banco V3 confirmou que a operação `89f3af1c8aa54bebb03e2ced237b1414` executou seis `observe` em cinco direções, com `visible_objects=[]`, sem deslocamento ou descoberta. No ponto `(0,-3)`, a entidade funcional mais próxima era `food-berries-01`, a 18,06 m. O sensor mede até 8 m, com campo de visão de 120°; portanto, a ausência observada é legítima por distância, não evidência de defeito. Além disso, backend percebe objetos registrados funcionalmente e aprovados por distância, FOV, oclusão e terreno. Elementos meramente visuais do Godot sem referência no registry funcional não são alvos cognitivos. As cinco direções documentam setores observados do ponto fixo; como não houve deslocamento, isso não mapeou as regiões ao redor. Células não visitadas não viraram conhecimento espacial e permanecem desconhecidas para a raposa.

### Contrato estratégico e exploração

O orquestrador agora aceita, além do contrato legado, uma escolha compacta versionada (`strategic-choice-v1`, prompt `persistent-world-strategy-v3`): estratégia de alto nível, intenção/objetivo e direção ou alvo apenas quando autorizados. O backend converte essa escolha em operação existente; não delega posição, fisiologia, relógio nem resultado ao modelo. As estratégias incluem explorar, observar, investigar, buscar água/alimento, retornar a lugar conhecido, descansar e reconsiderar.

Quando não há objeto visível, o contexto oferece direções de exploração, não IDs ou posições de recursos ocultos. Um plano de exploração tem três etapas limitadas. Cada continuação calcula uma aproximação segura com A*, revalida percepção e interrompe se uma entidade nova entrar no alcance; o conhecimento espacial é atualizado somente após percepção. A escolha explícita de observação sem varredura autorizada é rejeitada com `observation-direction-not-authorized`, nunca substituída silenciosamente. A direção absoluta coincidente com a orientação atual usa a ação frontal genérica já autorizada; isso corrige a ausência de heading zero na lista de varreduras laterais. Decisões por ação legadas seguem aceitas para compatibilidade.

### Demonstração offline reproduzível

Em SQLite descartável, a sessão iniciou no spawn oficial `(0,0)` sem objetos visíveis, e o prompt não continha ID do alimento. Uma decisão simulada `explore` selecionou rumo permitido; uma inferência iniciou plano de três aproximações, executadas pelo executor em três ações físicas, sem inferências por etapa. Ao alcançar o alcance do registry, a fruta entrou na percepção e memória espacial; a decisão seguinte recebeu a nova percepção. O cenário verifica capacidade da infraestrutura e percepção legítima, não qualidade de decisões reais. Nenhuma sequência roteirizada usou coordenadas de recursos no contexto cognitivo.

### Diagnósticos e Observatório

Rejeições novas persistem trecho final sanitizado limitado a 2.048 caracteres, versão de contrato e prompt, operação, código específico da regra, caminhos de validação, parâmetros rejeitados permitidos e opções autorizadas relevantes. Credenciais, reasoning privado e estado global oculto não são registrados. Diagnósticos são projetados no snapshot; texto do executor continua distinto da intenção original e resultados observados continuam distintos de hipóteses.

### Verificação, revisão e estado real

Revisão independente identificou uma direção explícita de `observe` inválida que era substituída pela varredura de menor rank. A correção rejeita essa direção e tem teste de regressão. O follow-up estático confirmou a resolução, sem achado impeditivo; o revisor não executou testes. A primeira suíte completa encontrou que uma direção frontal válida não correspondia a nenhuma varredura lateral; o resolver agora usa a observação frontal autorizada. `tests/test_persistent_world3d_runtime.py`: 60 passed após a correção. Suíte Python completa após os ajustes: **534 passed, 2.657 warnings**. `compileall`, `pip check`, `git diff --check` e Godot 4.4 headless (`test_cognitive_observatory_tabs.gd`) passaram. O revisor fez revisão estática do follow-up, não executou testes.

O banco original V3 foi aberto apenas para leitura; `integrity_check=ok`, contém os quatro registros de operação e a sessão está encerrada. Ações inválidas da operação 4 não mudaram posição, tick, fisiologia ou descoberta. Baseline de arquivo consultada nesta continuação: SHA-256 `456dcc1114a69d471ccc54780132719c769eeeb87dc271d2f581a2155ad81292`, 851.968 bytes; WAL 0 bytes e SHM 32.768 bytes no momento da leitura. O hash anterior de 684.032 bytes pertence a outro checkpoint, portanto a diferença não foi tratada como corrupção. Não foi executado checkpoint, escrita ou ação offline nesse banco. Um processo do editor Godot permanece aberto e não foi encerrado por não ser processo runtime desta validação.

Zero chamadas NVIDIA. A existência real foi preservada e a próxima operação segue sem autorização. A V1.0 permanece parcial.
