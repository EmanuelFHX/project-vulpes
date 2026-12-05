# Project Vulpes V1.0 — implementação consolidada

**Estado em 2026-12-02: PARCIAL — NÃO APTO como existência artificial autônoma prolongada.**

Este documento registra o estado verificado nesta entrega. Relatórios RAP anteriores descrevem componentes e experimentos próprios; não significam que todos os requisitos V1 estejam integrados num runtime único.

## O que esta entrega acrescentou

- A navegação Python agora dispõe de A* sobre a grade do manifesto, com verificação de arestas caminháveis e prevenção de corte diagonal. O executor usa uma etapa curta da rota para `approach` quando a aproximação direta é bloqueada. O destino continua vindo de uma entidade visível ou de uma coordenada autorizada; o planejador não escolhe recursos ocultos.
- O schema SQLite passou a v15 com checkpoints de mundo por sessão: posição e heading da raposa, estados mutáveis dos objetos, inspeções, descobertas, fisiologia, tick e sequência de eventos. O hash de conteúdo cobre ambiente, manifesto, spawn, sensor, limites, configuração biológica e entidades estáticas.
- O resultado de uma ação, o avanço temporal existente e o checkpoint resultante são gravados na mesma transação. Falha de commit mantém o ciclo recuperável e não confirma parcialmente o checkpoint.
- A retomada é explícita (`resume_session=True`) e exige checkpoint, relógio, identidade de sessão/agente, ambiente e hash de conteúdo compatíveis. A restauração valida entidades, posição, recursos e descobertas antes de alterar o mundo em memória. Sessões históricas sem checkpoint são preservadas e recusadas como retomáveis.
- `ExperimentController.resume_session()` e `POST /experiments/sessions/{session_id}/resume` expõem a retomada protegida para o runtime experimental da clareira. Isso ainda não conecta a retomada ao launcher 3D RAP-WORLD-010 ou ao banco temporário do serviço live demo.

## Arquitetura que existe

O backend Python continua autoridade sobre decisões, validação, estado, eventos, memória e tempo. O Godot continua representando visualmente a sessão. O ciclo cognitivo existente recebe uma decisão e executa uma ação por ciclo; o provider mock é roteirizado e offline. Os controles operacionais existentes limitam execuções e mantêm providers reais sujeitos às salvaguardas de autorização.

Os módulos de fisiologia, motivações, objetivos, memória episódica/semântica/procedural/espacial, aprendizado e perfil comportamental continuam disponíveis em seus contratos atuais. O ecossistema 3D funcional tem 20 entidades e o relógio `simulation_time v1`. A integração visual da hidratação segue a decisão DEC-019, usando `Idle_2_HeadLow` provisoriamente.

## Retomada e dados históricos

Uma nova sessão inicia um checkpoint inicial. Cada ação autoritativa elegível confirma o checkpoint com o relógio e os eventos da ação. Para retomar pela API experimental, o operador informa o ID de sessão existente; não há descoberta automática de sessões para inicializar inferência. A abertura da sessão não concede autorização para provider real.

Sessões antigas sem o novo checkpoint não são migradas a partir de eventos ou timestamps. O checkpoint não transforma o serviço Live Demo em persistência: `brain/run_world_010.py --mode mock` ainda cria ambiente de demonstração temporário e limitado. Não se deve apresentar uma nova sessão como continuação de uma antiga.

Nenhum banco histórico foi usado pelos testes ou alterado durante esta entrega. As migrações e os testes do checkpoint usaram bancos temporários descartáveis.

## Cognição, planejamento e existência contínua

**Implementado anteriormente:** escolha de objetivos/motivações, ações validadas, memória, aprendizado e perfil adaptativo, sempre dentro dos contratos atuais.

**Implementado nesta entrega:** busca A* de caminho físico no manifesto e infraestrutura de checkpoint/retomada explícita.

**Implementação parcial nesta continuação:** plano estratégico persistido de até oito passos, versionado em SQLite schema 18, estados terminais explícitos e cancelamento pelo operador. Cada passo executa sem nova chamada ao provider se permanecer autorizado pela percepção/opções atuais. O provider offline pode planejar aproximações repetidas limitadas seguidas de consumo para recursos visíveis. Mudança de motivação crítica ou etapa indisponível interrompe o plano e chama replanejamento.

**Ainda parcial como sistema V1:** interpretação de critérios narrativos arbitrários de pré-condição/conclusão/interrupção; novos planos, porém, usam predicados backend executáveis para disponibilidade, sucesso autoritativo, alvo indisponível, nova descoberta e mudança de motivação crítica. Permanecem pendentes executor motor contínuo com controle de trajetória, exploração orientada por conhecimento sem chamadas a cada passo, agendador por eventos, política offline prolongada, missão de sete dias e limites completos aplicados pelo backend. Cancelamento explícito de plano existe no runtime/API offline persistente.

A rota A* é uma ferramenta de movimentação, não um plano cognitivo nem evidência de autonomia. A navegação avalia a grade e obstáculos declarados; ela não certifica colisões contínuas com todas as 10.009 instâncias visuais de vegetação.

## Fisiologia e ecossistema

Atualização posterior desta continuação: existe agora o contrato experimental `biology_v2`, com metabolismo e efeitos de ação baseados na duração autoritativa, checkpoint versionado e integração ao runtime persistente. V1 permanece padrão/histórico. A V2 passou testes focados e regressão completa, mas parâmetros não são biologicamente validados e não houve campanha prolongada. Sono funcional, qualidade de abrigo, temperatura, chuva, clima e efeitos ambientais continuam pendentes.

Os recursos continuam finitos conforme o Ecossistema Inicial v1. Não há regeneração gradual nem ecossistema dinâmico. Não alterei taxas metabólicas, regras biológicas, quantidades permanentes, composição espacial ou manifestos.

## Persistência cognitiva e limites

SQLite persiste ciclos, eventos, memórias, perfil, relógio e agora o checkpoint do mundo. A V1 ainda não fornece uma recuperação integral única de todos os itens solicitados: objetivo/plano em execução e estado dinâmico do mundo 3D não foram integrados ao launcher de produção; condições ambientais dinâmicas e ecossistema também não existem. A recuperação do checkpoint foi validada para o runtime experimental com cenário compatível, não para todas as variantes de manifesto 3D.

## Execução local atual no Windows

Use o launcher operacional existente:

```powershell
rtk proxy powershell -NoProfile -Command "python brain/run_world_010.py --mode demo"
```

Modo mock com backend local, provider offline roteirizado e limite de até três ciclos:

```powershell
rtk proxy powershell -NoProfile -Command "python brain/run_world_010.py --mode mock --cycles 3"
```

O modo mock histórico exige confirmação no terminal e é limitado a três ciclos. Para a existência persistente offline, o launcher cria ou retoma explicitamente uma sessão e passa seu ID/porta ao Godot; o viewer conecta e reconcilia o snapshot automaticamente. O operador confirma uma operação limitada pelo terminal, sem confirmar cada ação. O modo real é reconhecido pelo launcher e recusado explicitamente; nenhuma credencial ou inferência é carregada.

Retomada do runtime experimental genérico, quando o serviço principal estiver ativo e houver sessão compatível com checkpoint:

```text
POST /experiments/sessions/{session_id}/resume
```

Esse endpoint não equivale a retomar a sessão 3D funcional do launcher atual. Sessão incompatível ou histórica sem checkpoint recebe conflito em vez de recriação silenciosa.

## Verificações desta entrega

- Baseline previamente observada: 367 testes Python aprovados.
- Após A*, checkpoints, retomada e novos testes: suíte completa Python: **379 passed**.
- `compileall`: executado.
- `pip check`: executado, sem dependências quebradas.
- Teste de caminho A* com desvio de obstáculo: executado.
- Testes de checkpoint, rollback transacional, identidade, migração e retomada explícita: executados.
- Godot visual: não repetido nesta etapa; não houve alteração nos recursos Godot. Capturas e integração visual de 009F permanecem como evidência histórica, não como validação gráfica nova da V1.
- Provider real/NVIDIA: nenhuma chamada; nenhum crédito consumido.
- Revisão independente focada: aprovada após correção de validação de tipos no checkpoint. O revisor avaliou retomada, checkpoint, navegação e testes relacionados; não foi uma revisão integral do Project Vulpes V1 nem incluiu validação Godot.

## Próximos bloqueios para um veredito V1 apto

1. Integrar a retomada com ambiente funcional 3D e com o launcher persistente, sem reaproveitar o Live Demo temporário.
2. Definir e implementar plano estratégico limitado, executor e agendamento cognitivo sem transformar uma sequência roteirizada em autonomia.
3. Versionar e validar fisiologia por tempo simulado sem alterar a semântica histórica.
4. Implementar sono/descanso, clima simples, dinâmica de recursos e abrigos com isolamento ambiental versionado.
5. Construir diário, controles de pausa/retomada/encerramento e orçamento operacional persistente para execução prolongada.
6. Executar uma campanha mock prolongada e integrada ao Godot, testar retomada após processo, estabilidade por milhares de transições e obter revisão independente válida.

Não executar E-007, inferência real, publicação Web ou RAP-WORLD-010 como nova fase sem autorização específica.

## Continuidade da implementação — runtime persistente offline

Na continuação da mesma missão, foram acrescentados `PersistentWorld3DRuntime`, API loopback em `app.persistent_v1_app`, política local `OfflinePolicyProvider`, leitura do diário e modo `existence-offline` ao launcher existente. O runtime carrega o manifesto funcional `ecosystem_initial_v1.json`, cria um SQLite dedicado (fora dos bancos históricos), expõe snapshot pelo WebSocket v1 e só retoma quando recebe um `session_id` explícito. A política não instancia provider NVIDIA; launcher remove do processo filho variáveis com nome NVIDIA. Cada operação é limitada a 10.000 ciclos/uma hora; schema 16 também reserva um teto cumulativo por existência offline (100.000 por padrão, configurável ao criar até 1.000.000), persistido através de pausas e retomadas.

O snapshot persistente agora inclui `spatial.environment_id`, campo necessário para `SimulationLiveAdapter3D` aceitar o ambiente funcional. Teste de API inicia sessão, abre WebSocket, executa um ciclo, consulta diário, fecha a aplicação, abre outra e retoma explicitamente; compara posição, heading, biologia, recursos, tick, entidades, relógio e revisão do checkpoint. Corrigiu-se também a comparação do limite de deslocamento para acomodar erro de ponto flutuante de no máximo 1e-6 m em waypoints diagonais; o teste de regressão falhava antes da correção.

Uma revisão independente focada observou reset do contador de eventos ao reiniciar o processo. Mantido WebSocket schema v1, o envelope agora traz `stream_epoch` aditivo; IDs incorporam o epoch, e o `LiveSocketClient` aceita uma troca somente através de `session.snapshot`, exigindo correspondência nos eventos incrementais. Isso representa reinício do fluxo ao retomar e não continuidade numérica da sequência entre processos. O teste da API comprova novo epoch/ID para snapshot da sessão retomada. O revisor aprovou a correção de forma específica; não avaliou a V1 integral.

Comandos locais Windows (sem credenciais, inferência ou créditos):

```powershell
& .\brain\.venv\Scripts\python.exe .\brain\run_world_010.py --mode existence-offline --cycles 1000 --timeout-seconds 3600
& .\brain\.venv\Scripts\python.exe .\brain\run_world_010.py --mode existence-offline --resume-session <SESSION_ID> --cycles 1000 --timeout-seconds 3600
```

O teto cumulativo padrão é 100.000 ciclos/inferências offline por existência. Para configurar um teto menor ou maior na criação, use `--max-total-cycles N` (1–1.000.000); a retomada preserva o orçamento inicial e não aceita renová-lo.

O launcher mostra o Session ID e a porta, abre o Godot, aguarda o operador conectar pelo HUD e solicitar a execução no terminal. Fechar o viewer encerra o servidor próprio. `POST /v1/existences/{id}/pause` pausa entre ciclos; `GET /v1/existences/{id}/diary` consulta o diário. Nova inicialização não retoma nem inicia execução automaticamente.

Verificação desta continuação: **399 testes passaram** após migration v16 (2.117 warnings de depreciação); 52 testes focados de SQLite/runtime/API/launcher e três finais de upgrade/reserva/resume passaram. `compileall`, `pip check` e `git diff --check` passaram. O teste de migração upgrade schema15 utilizou exclusivamente DB descartável e confirmou preservação de metadados da sessão antiga. Smoke com processo Uvicorn real local e SQLite descartável comprovou criação, execução de um ciclo, encerramento/reinício do processo e retomada explícita do mesmo checkpoint sem alteração de pose, biologia ou relógio. A migration v16 adiciona teto cumulativo de ciclos offline, coberto por testes de reserva monotônica e preservação após resume via API. A revisão independente aprovou a correção de epoch e realizou revisão estática focada do runtime/API/launcher sem achar falhas concretas; segunda revisão independente aprovou o backfill com ressalvas, não executou testes nem avaliou o fluxo gráfico completo. Godot headless não está disponível nesta sessão; validação anterior exit 0 permanece histórica. Não houve execução gráfica integrada do novo launcher, campanha prolongada, consumo de recurso com retomada, nem validação de sono, clima, regeneração ou planos; a política offline é heurística reativa curta e não inteligência autônoma. A checklist requisito a requisito é a fonte de continuidade e mantém o projeto **PARCIAL / NÃO APTO**.

### Continuação — segurança da retomada e replanejamento limitado (2026-12-02)

A revisão independente encontrou que a retomada aceitava novo ciclo enquanto havia intent próprio `started`/`execution_started`. O runtime agora bloqueia esse estado sem repetir ação. A inicialização de nova existência grava relógio, checkpoint e teto de ciclos na mesma transação. O runner offline continua após falhas pontuais, reinicia a sequência após sucesso e interrompe após cinco falhas consecutivas; a sequência é reconstruída dos ciclos persistidos ao retomar.

Testes adicionais cobrem intent ambíguo, rollback da inicialização e limite de falhas. Regressão completa em `brain/`: **402 passed, 2.144 warnings**. Revisão independente corretiva: **APROVADO COM RESSALVAS**, estática e sem executar testes; não encontrou falha concreta nos três patches, mas não reproduziu falhas reais de processo/SQLite. A missão segue **PARCIAL / NÃO APTO**; planos multi-etapas, fisiologia V2, ecossistema dinâmico, campanha prolongada e validação gráfica permanecem pendentes.

### Continuação — planos estratégicos persistidos (2026-12-02)

Migration SQLite schema 17 acrescenta armazenamento de plano atual e histórico revisionado por sessão; schema 18 permite estados `failed` e `cancelled` sem descartar o plano existente. A API local oferece cancelamento explícito, parando uma execução em curso antes de registrar o estado terminal. `CognitiveDecision` aceita plano opcional de 1–8 etapas; o orquestrador verifica os passos contra as opções atuais e dados perceptíveis antes de persistir. O consumo futuro só é aceito para recurso observado; cada passo seguinte é revalidado a cada ciclo. Etapa indisponível, descoberta nova ou motivação crítica divergente interrompe o plano e aciona reavaliação. O avanço do plano é gravado atomicamente com ciclo, relógio e checkpoint, e a retomada executa a etapa seguinte sem nova chamada do provider. A política offline propõe até sete aproximações seguidas por consumo, com limite total de oito passos.

Testes focados SQLite/runtime/API após schema 18: **61 passed**. A suíte completa: **417 passed, 2.270 warnings**. Revisão independente: **APROVADO COM RESSALVAS**; sugeriu teste HTTP para cancelamento retomado, coberto depois; a concorrência de cancelamento também recebeu teste local. Não houve execução Godot gráfica, campanha de sete dias ou provider externo; zero chamadas NVIDIA e nenhum banco histórico foi alterado.

### Continuação — fisiologia temporal V2 e retomada versionada (2026-12-02)

Adicionado o contrato experimental `biology_v2`: metabolismo basal por duração simulada, custo de deslocamento, custos de observação/inspeção, recuperação durante `rest`, fome/sede, consumo por quantidade autoritativa e exposição crítica à saúde. A transição usa sequência monotônica e fica no mesmo resultado/checkpoint confirmado com o relógio. O mundo rejeita checkpoints da outra fisiologia; os parâmetros V2 integram o fingerprint. Uma revisão V2 não converte nem modifica o contrato V1.

O runtime persistente permite criar explicitamente uma existência V2 sob Environment ID próprio; a retomada identifica a versão pelo checkpoint. V1 continua o default. Testes focados: **127 passed**; suíte `brain/`: **439 passed, 2.306 warnings**. Revisão independente adicional não concluída por limite de uso do subagente. Não houve chamada real, campanha de sete dias, execução gráfica, nem validação biológica dos parâmetros. Ecossistema dinâmico, sono funcional, clima/abrigos, limites completos e campanha continuam pendentes; estado **PARCIAL / NÃO APTO**. Use a checklist como fonte atual requisito a requisito.

### Continuação — controles de inferência e diagnóstico prolongado (2026-12-02)

SQLite schema v19 acrescenta reserva cumulativa de inferências separada do limite de ciclos; o runtime, API e launcher aplicam o teto antes do provider e preservam a contagem ao retomar. `wait`/`rest` agora avançam as durações padrão do relógio. A política offline reativa a escolha de necessidades críticas e a exploração prioriza deslocamento alinhado ao rumo, com destinos filtrados pelo executor A*.

Validação: **447 testes passaram, 2.360 warnings**; `compileall`, `pip check`, `git diff --check` e Godot 4.4 headless passaram. Revisão independente focada: **APROVADO COM RESSALVAS**, não integral. Campanha offline descartável chegou ao dia virtual 7, porém terminou no dia 9 incapacitada, sem consumo de água/alimento; isso é falha da autonomia prolongada, não sucesso. O contexto de exploração permanece restrito à percepção atual. A missão segue **PARCIAL / NÃO APTO**; ver a checklist de implementação para pendências e evidências detalhadas.

### Continuação — aproximação por memória e campanha reativa (2026-12-02)

A campanha descartável instrumentada mostrou que a raposa podia alcançar o ponto memorizado do arbusto pelo lado que o deixava fora do campo visual. A aproximação por memória agora termina 1 cm dentro do alcance lógico e só é oferecida se o executor confirmar uma etapa caminhável por linha direta ou A*. Um teste integrado posiciona a raposa antes de `food-berries-01` e confirma orientação, percepção e disponibilidade de `eat`; a política ainda não recebe a posição global do objeto.

O `OfflinePolicyProvider` deixou de montar planos dinâmicos com distância, alcance ou passo ausentes/não finitos; usa a etapa autorizada disponível e aguarda nova percepção. O runtime encerra antes de reservar outro ciclo/inferência quando a fisiologia declara incapacidade. Uma execução V2 temporária de 600 ciclos terminou no dia 9 por incapacidade: consumiu as cinco unidades de `food-berries-01` (cinco ações `eat` autoritativas), mas não localizou água. Portanto a campanha continua reprovada e não comprova sobrevivência por sete dias.

Validação: **453 passed, 2.405 warnings** na suíte `brain/`; teste de chegada ao alimento e teste de desvio A* de waypoint lembrado passaram. `compileall`, `pip check` e `git diff --check` passaram após os patches. Revisão independente estática: **APROVADO**; confirmou que o executor usa o `movement_target` de `_approach_step` e o teste demonstra o desvio A* sem atravessar o obstáculo. Não executou testes. Godot gráfico/headless não executado nesta continuação; não há captura atual do runtime persistente.

Zero chamadas reais à NVIDIA; campanha e testes usaram arquivos SQLite temporários descartáveis, sem escrita em bancos históricos. A missão permanece **PARCIAL / NÃO APTO**: água e exploração reativa prolongada, ecossistema dinâmico, sono/abrigos/clima, reinicialização e retomada gráfica, validação visual integrada e revisão independente abrangente continuam pendentes.

### Continuidade de integração gráfica — 2026-12-02

O Godot agora aceita `--vulpes-session=<id>` e `--vulpes-port=<port>` após os argumentos do usuário; no startup da `SimulationWorld3D`, o viewer preenche os controles e conecta por `LiveSocketClient` sem exigir digitação do operador. O launcher offline fornece esses argumentos. Testes cobrem o repasse CLI e o bloqueio do modo `existence-real` antes de qualquer carregamento de credenciais/provider.

Validação gráfica atual com backend local, provider offline e banco descartável: sessão `8becfb2ae5384969845706a12c894299`, ambiente `rap-world-001-geography-v2-ecosystem-v1`, porta 8123. Snapshot sincronizado em (0,0)/06:00; uma ação autoritativa `approach` atualizou Python e Godot para (3,0), heading/yaw 0°/90° e animação Walk; relógio avançou 3.000.000 µs. Após interromper o processo e invocar `--resume-session`, o snapshot restaurou posição (3,0), relógio 3 s e orçamento já reservado, sem ação automática; a segunda operação limitada chegou a (6,0)/6 s. A captura foi observada na janela gráfica, mas não foi gravada como PNG no diretório de artifacts.

O resultado mais recente da suíte é **466 passed, 2.441 warnings**. A primeira execução completa após a alteração de exploração apresentou 13 falhas por excesso do contexto cognitivo; a causa foi o número expandido de opções disponíveis e campos biológicos duplicados. O adaptador de contexto agora remove primeiro opções indisponíveis e reduz scans/waypoints redundantes somente sob limite, preservando opções válidas e o resultado autoritativo. Testes regressivos foram adicionados; suíte completa final passou. `compileall`, `pip check`, Godot 4.4 headless e `git diff --check` também passaram.

As campanhas r7/r8/r9 permanecem evidências negativas da política offline: r9 percorreu 441,95 m e 27 células, consumiu cinco unidades de alimento, não encontrou água e terminou incapacitada no dia 9. Isso não é tratado como prova contra o futuro LLM. Não houve novas campanhas. Revisão independente desta continuação não ocorreu porque o sistema recusou nova thread por limite de agentes ativos.

**Provider real — status do checkpoint anterior:** naquele registro, o runtime persistente ainda não estava integrado ao NIM e nenhuma chamada havia ocorrido. A integração posterior e a primeira operação real estão documentadas na atualização logo abaixo e no [relatório operacional do provider](project-vulpes-v1-real-provider.md); esse trecho anterior é histórico.

### Diagnóstico da primeira operação real — 2026-12-02

Atualização posterior: a primeira operação real supervisionada foi de fato executada e encerrou `failed` após 5 falhas. Isso não alterou o checkpoint da existência: spawn `(0,0)`, tick 0, relógio dia 1 às 08:00, saúde/energia 100, fome 20, sede 25 e recursos em quantidades iniciais. Três respostas tinham ação `observe` com `heading_degrees` aninhado incorretamente em `target`; as causas das duas primeiras respostas não são recuperáveis porque conteúdo bruto e prompt/contexto não foram persistidos. As cinco respostas terminaram `stop` e não atingiram o limite de 384 tokens. Correções posteriores: prompt com schema inequívoco, validação local do tipo de ação, diagnóstico sanitizado e contador de falhas por nova operação. O limite de saída local é agora 768, mas não altera orçamento total nem a operação encerrada. Correções foram validadas com mocks: 479 testes passaram; zero novas chamadas NVIDIA. O relatório detalhado é [diagnóstico da operação](project-vulpes-v1-first-real-operation-diagnosis.md). A V1 continua PARCIAL/NÃO APTO.

Comandos Windows (raiz do repositório; início seguro offline e retomada explícita):

```powershell
& .\brain\.venv\Scripts\python.exe .\brain\run_world_010.py --mode existence-offline --cycles 1000 --timeout-seconds 3600 --max-total-cycles 100000 --max-total-inferences 10000
& .\brain\.venv\Scripts\python.exe .\brain\run_world_010.py --mode existence-offline --resume-session <SESSION_ID> --cycles 1000 --timeout-seconds 3600
```

O ID e o banco usados nesta verificação são descartáveis e não devem ser tratados como uma existência do operador. Campanha offline sustentável, fisiologia/ecossistema de longa duração, sono, clima, abrigos, ledger completo de provider real e painel de operação continuam pendentes; a V1 segue **PARCIAL / NÃO APTO**.

### Continuação — provider estratégico supervisionado — 2026-12-02

O runtime persistente agora pode usar o `NvidiaNimProvider` existente dentro de uma operação supervisionada, sem pedir confirmação por ação. SQLite schema 20 persiste o escopo vinculado a sessão/agente/ambiente/modelo/endpoint e limites; cada inferência reserva chamada/tokens antes do transporte, registra o resultado sem reembolso e não faz retry. Mutex do sistema operacional impede duas operações reais no projeto. Após pausa, a mesma autorização/ledger pode continuar no processo atual; reinício marca a autorização interrompida e exige uma nova operação e confirmação.

`existence-real` no launcher cria ou recupera a existência, inicia backend/viewer, apresenta limites e solicita confirmação TTY específica. Controles do launcher: `p` pausa entre ações, `r` retoma a mesma operação pausada, `x` cancela; Ctrl+C/fechamento do viewer encerra sem renovar autorização. API key só é carregada depois da confirmação. Ver instruções e limites em [provider supervisionado](project-vulpes-v1-real-provider.md).

Verificação: **473 passed, 2.468 warnings**; compileall, pip check, Godot 4.4 headless e diff check passaram. Uma operação estratégica do percurso API de autorização/reserva/admissão foi simulada com `httpx.MockTransport` e resposta estruturada; testes adicionais cobrem TTY ausente, restart e limite de tempo simulado antes do commit. Nenhuma chamada real à NVIDIA.

Um smoke offline pelo launcher, com SQLite descartável `artifacts/project-vulpes/real-provider-integration-smoke.sqlite3`, executou três ciclos; snapshot/resultado registrou posição (9,0), relógio +9 s e uma aproximação autoritativa. Renderer Compatibility inicializou na AMD RX 580. A nova janela do Godot não foi encontrada pela enumeração visual desta sessão, então a conexão/sincronização gráfica desse smoke não está validada. Revisão independente não obtida por limite de threads ativos.

A política offline continua sem prova de sobrevivência prolongada (r9 terminou incapacitada sem água); isso não é usado como bloqueio isolado para preparar a cognição real. Fisiologia e ecossistema de longa duração, sono, clima, abrigo funcional, observatório completo e campanha integrada prolongada permanecem pendentes no checklist. Estado: **PARCIAL / NÃO APTO**.
