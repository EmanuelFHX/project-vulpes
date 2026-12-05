# Project Vulpes V1.0 — existência contínua e Observatório Cognitivo

**Registro de implementação: 2026-12-03. Estado global: PARCIAL / NÃO APTO.**

Este complemento registra a implementação da existência contínua e do Observatório Cognitivo. Não substitui o relatório consolidado nem altera contratos históricos, operações reais encerradas ou bancos históricos.

## Implementação

- O novo contrato de vida contínua (`physiology_contract_version=3`) introduz estados determinísticos `normal`, `debilitated`, `exhausted`, `collapsed` e `recovering`. Os contratos fisiológicos anteriores permanecem selecionáveis para sessões históricas.
- Saúde zero causa colapso temporário, não morte definitiva. Durante a incapacidade, o runtime aplica intervalos virtuais limitados, não solicita inferência, não move a raposa e grava relógio, checkpoint e evento de ciclo de vida na transação persistente. O período em que o computador ficou desligado não avança o tempo.
- A estabilização emergencial é uma regra artificial configurável, não um modelo biológico: recuperação gradual por até quatro horas virtuais, sem consumo inventado e sem reposição total automática de atributos. A saída exige capacidade física mínima e estado estável; então objetivos podem ser reconsiderados.
- A idempotência mantém IDs de transições processadas no checkpoint e rejeita reutilização com conteúdo/ordenação conflitante. Isso evita aplicar recuperação duas vezes após retomada.
- O visualizador lê `life_status` do backend. Colapso/recuperação usa `Idle_2_HeadLow` como aproximação existente; não há nova animação, IK, deslocamento local ou estado inferido pelo Godot.
- O Cognitive Observatory (`brain/app/cognitive_observatory.html`) é uma página local separada com resumo, intenções, memórias, descobertas, diário e perfil. A API consulta a existência ativa em modo somente leitura, filtra memórias por sessão, não envia contexto privado do provider e não faz inferências adicionais. Intenções declaradas são separadas de ações e resultados autoritativos; raciocínio interno privado não é solicitado nem exibido.
- O launcher `run_world_010.py` abre o Observatório para modos de existência. O smoke offline usou banco descartável e porta 8129; uma decisão mock `approach` foi validada, persistida, avançou tick/tempo e atualizou a posição, com Godot 4.4 iniciado.

## Evidência e validação

- Testes direcionados: **50 passed**.
- Suíte completa final: **496 passed, 2.540 warnings, 54,36 s**. Testes direcionados após revisão: **84 passed**.
- `compileall`, `pip check`, `git diff --check`: aprovados.
- Godot 4.4 headless carregou `SimulationWorld3D.tscn` e encerrou com código 0.
- Smoke gráfico local: o launcher iniciou backend, Godot e abriu o Observatório; a inspeção de acessibilidade encontrou identidade, sessão, tick, relógio, fisiologia e estado pausado. Um ciclo offline executou uma aproximação autorizada e atualizou o mundo. **Não foi salva uma captura válida do viewport Godot**: a captura da UI disponível foi mapeada para outra janela. Portanto, a integração gráfica atual foi exercitada, mas a aparência final do viewport/pose colapsada não recebeu confirmação visual por captura.
- O launcher terminou após Ctrl+C. A porta experimental 8129 ficou sem listener; nenhum processo antigo de replay foi encerrado. Não houve chamada real à NVIDIA.
- Backup pré-alteração: `backups/project-vulpes-v1-continuous-observatory-pre-change-20261203/`.

## Revisão e limitações

A revisão independente identificou e levou à correção de: variável de postura ausente na atualização v3; estabilização que poderia elevar fome/sede abaixo do limite; replay de ID antigo; e mutabilidade do objeto de origem da recuperação. Há testes para cada correção. A revisão confirmou os quatro pontos resolvidos. Também confirmou `Cache-Control: no-store` e `Referrer-Policy: no-referrer` na página, snapshot, diário e endpoint de dados do Observatório. O subagente não executou pytest por indisponibilidade da dependência no ambiente dele; sua revisão foi estática.

Correção registrada em 2026-12-03: a API e o WebSocket exigem bearer efêmero do launcher; conhecer apenas o Session ID não autoriza consulta. Ver testes de autenticação no relatório complementar.

Banco original e ledger não foram modificados. A origem foi consultada somente para hash e como fonte somente leitura da migração em cópia; todos os testes usaram SQLite descartável. A aplicação ainda não foi aprovada como V1.0 completa: validação gráfica do colapso e requisitos prolongados do checklist permanecem pendentes.

## Continuação — validação do Observatório, segurança e migração V3 — 2026-12-03

- A tela principal foi reorganizada para priorizar objetivo, plano, relato declarado e última ação/resultado; fisiologia e relógio ficaram recolhidos. A atualização passou a suíte, mas esta versão final não foi inspecionada graficamente.
- O Observatório foi visto renderizado anteriormente, com tema escuro/natural e seções de intenções, memórias, descobertas, diário e perfil. A captura não foi arquivada e antecede a alteração final do painel principal.
- Revisão independente encontrou criação de existência sem bearer e possível perda de eventos durante leitura assíncrona do snapshot. Agora o middleware protege POST /v1/existences e snapshot captura a fronteira de sequência antes das leituras. Testes para ambos passaram. Re-revisão: APROVADO COM RESSALVAS, estática; corrida WebSocket ponta a ponta não revisada.
- Runtime offline descartável concluiu 25 ciclos; outro foi inicializado sem avançar ações. O CUA retornou imagem composta de outras janelas ao selecionar a janela Godot; sincronização visual do movimento e pose de colapso/recuperação não estão validadas. Processos desta validação foram encerrados; janelas/processos preexistentes não foram terminados.
- Migração V2→V3 validada somente na cópia artifacts/project-vulpes/real-first-existence-v3-migration-validation-20261203.sqlite3. Estado e duas operações reais/ledger permaneceram na cópia. Banco original não foi migrado nem usado para ações offline.
- Eficiência: reserva persistente conservadora pré-transporte e contabilização de tokens reportados; contexto limitado por cognition_context_max_chars (padrão 12.000), sem inventário global; etapas válidas de plano ativo podem executar sem inferência nova e são interrompidas por mudança crítica/descoberta. A sessão offline usou OfflinePolicyProvider e não comprova cognição por LLM.
- Direcionados: 66 passed. Suíte: 501 passed, 2.558 warnings. Compileall, pip check, git diff --check e validações Godot headless de vida contínua e ecossistema passaram (10.009 instâncias, 112 lotes, 4 arbustos, 6 referências, 7 estruturas).
- Zero chamadas NVIDIA. Permanecem pendentes captura gráfica confiável do Godot e da recuperação, captura arquivada do novo HTML, e teste concorrente WebSocket ponta a ponta. Estado V1.0: PARCIAL / NÃO APTO.


### Regressão de autenticação do launcher — 2026-12-03

- Causa: o launcher criava token efêmero e o propagava ao backend, Godot e Observatório, mas omitia o bearer na requisição autenticada `POST /v1/existences` para novas existências. A prontidão usa `/health` público; portanto o 401 ocorria especificamente na criação, antes da sessão nascer.
- Correção: bearer incluído na criação de existência nos modos offline e real. A autenticação do backend permanece obrigatória. Teste cobre a passagem do mesmo token para criação e início.
- Regressão manual PowerShell: o comando offline do operador iniciou backend e Godot 4.4, abriu Cognitive Observatory, criou session `c19731f1cba64b06b0206d4d4a7abc70` e completou 100 ciclos (tick 100; última ação approach/succeeded). O Observatório renderizado confirmou conexão, tick, objetivo, relato declarado e resultado autoritativo.
- Limite da evidência: o processo Godot foi aberto, mas a captura automatizada não identificou seu viewport; não se declara inspeção visual confirmada do mundo Godot.
- Testes: 22 testes direcionados passaram; suíte completa executada do diretório `brain`: 502 passed. A execução da suíte a partir da raiz não importou `run_world_010` por expectativa de diretório/PYTHONPATH; não é falha do launcher.
- Segurança: zero chamadas NVIDIA; banco da existência real não utilizado. A base indicada no comando foi criada como sessão offline de validação e deve ser preservada para inspeção.
