# V1.0 — Cognitive Observatory nativo no Godot

Data: 2026-12-03
Estado: implementação conectada; validação visual integrada offline executada.

## Resultado

A experiência principal de observação foi integrada à janela `SimulationWorld3D` como UI nativa Godot (`CanvasLayer`/`Control`). O launcher offline não abre mais o Observatório HTML automaticamente. O backend continua sendo a fonte de snapshots, decisões, eventos, fisiologia, relógio e histórico.

O painel lateral direito usa cerca de 30% da largura disponível e apresenta identidade amigável, atividade, dia/hora, estado fisiológico e quatro barras compactas. As abas Pensamentos, Memórias, Descobertas, Diário e Perfil são acessíveis por F9–F13; há também botões de aba. O painel pode ser recolhido, redimensionado e ocultado/restaurado. F3 revela o diagnóstico técnico opcional; F8 alterna o painel do Observatório.

Pensamentos separa intenção declarada, objetivo, plano, ação solicitada e resultado. O evento `decision.accepted` é lido do envelope `payload`, incluindo `payload.action.kind`. O fluxo recente agrupa ciclos consecutivos idênticos para leitura; eventos persistidos continuam intactos. Memórias repetidas são agregadas na apresentação. Diário apresenta ciclos em português e agrupa deslocamentos contíguos; transições de objetivo usam o objetivo e lifecycle existentes, e registros sem tempo virtual mostram explicitamente que a data virtual não está informada.

O cabeçalho identifica `Offline` ou `IA supervisionada` junto do estado de conexão. O bearer efêmero fica em memória e segue somente no header HTTP; não é mostrado em controles nem colocado em URL. O HTML continua disponível como diagnóstico secundário.

## Sincronização e eventos

A divergência anterior entre HUD Live/Sync e o Observatório ocorreu enquanto o controlador principal não carregava por erro de script. Após corrigir esse parse, o adapter recebeu snapshot e eventos e o diagnóstico F3 passou a indicar `sync sincronizado`, coordenadas Python/Godot correspondentes e divergência vazia. O roteamento do ecossistema agora aplica mudança somente ao evento `environment.resource.consumed`; eventos comuns e descobertas não passam por esse handler. A conexão manual também configura a sessão ativa no painel.

Na sessão gráfica retomada, o diagnóstico mostrou sequência recebida, posição autoritativa e visual correspondentes, contrato temporal sincronizado e evento de recuperação temporal sem divergência espacial. Snapshots e eventos do observador são somente de apresentação; não produzem decisões ou avanço lógico.

## Arquivos desta alteração

- `godot/scripts/CognitiveObservatoryPanel3D.gd` — UI nativa, polling autenticado e apresentação das cinco abas.
- `godot/scripts/SimulationWorld3D.gd` — integração com snapshot/eventos, controles compactos, modo diagnóstico e conexão manual.
- `godot/scripts/SimulationLiveAdapter3D.gd` — sinais autoritativos e roteamento restrito de evento de consumo.
- `godot/project.godot` — nome da aplicação atualizado.
- `brain/run_world_010.py` — remove abertura automática do HTML para existência offline/real e propaga modo runtime.
- `brain/app/observability/existence_diary.py` — expõe objetivo já persistido na evidência de transição, sem alterar registros.
- `godot/tests/test_cognitive_observatory_tabs.gd`, `godot/tests/test_live_adapter_event_routing.gd`, `brain/tests/test_existence_diary.py`, `brain/tests/test_world_010_live_cli.py` — regressões.

## Validação

- Godot 4.4 gráfico real, renderer Compatibility/OpenGL AMD RX 580, resolução observada 1024×600.
- Launcher PowerShell offline, banco descartável `artifacts/project-vulpes/native-observatory-complete-20261203.sqlite3`, sessão `ccb23a6b5eb24f9788a83d1f7ce1fa2f`.
- 8 ciclos concluídos inicialmente e 2 na recuperação da mesma sessão: tick 10, posição visual reconciliada, tempo virtual avançado apenas pelas ações e operação pausada no limite solicitado.
- Capturas em tempo real do viewport foram inspecionadas para mundo/raposa em movimento, Pensamentos, Memórias, Descobertas, Diário e Perfil. O painel mostrou `Offline · sincronizado`; fluxo agrupou dez deslocamentos; F3 confirmou correspondência espacial/temporal.
- Testes Godot: `test_cognitive_observatory_tabs.gd` e `test_live_adapter_event_routing.gd` passaram; cena principal headless carregou.
- Testes Python: baseline 502; suíte completa após as alterações, **502 passed, 2.558 warnings**. Testes direcionados do launcher 15 passed; diário 3 passed.
- `compileall`, `pip check` (sem dependências quebradas) e `git diff --check` passaram; diff check reportou somente avisos preexistentes de normalização LF/CRLF.
- Revisão independente estática: **aprovada com ressalvas**. Confirmou a leitura de `payload.action.kind`, o diário estruturado, o dispatch restrito do evento de consumo e a configuração do painel na conexão manual. O revisor não executou testes. Uma ressalva P3 apontou cobertura incompleta de F9/F11/F12/F13; os testes agora percorrem F9–F13. A conexão manual não tem teste dedicado, mas foi inspecionada estaticamente.
- Nenhuma chamada NVIDIA, inferência real, uso de credenciais ou banco histórico. Bancos de smoke são descartáveis.

## Limitações

- A interface foi visualmente observada por capturas de janela do computador, mas as imagens não foram arquivadas como PNG no repositório.
- Resolução visual diretamente inspecionada: 1024×600; o redimensionamento por viewport está ligado a `size_changed`, mas não foi feita inspeção gráfica em múltiplas resoluções.
- Alternância real das abas foi confirmada com F9–F13. A automação por clique moveu/realçou o ponteiro, mas não foi conclusiva para ativar o conteúdo; o teste automatizado verifica os sinais dos botões e atalhos. Interação de mouse deve ser confirmada pelo operador.
- Não se validou visualmente colapso/recuperação fisiológica nesta sessão. A integração do painel/adapter foi verificada pelo código e testes; essa demonstração continua separada.
- O fechamento do Godot continua emitindo dois avisos conhecidos de texture GL leak (IDs variáveis, 21.844 bytes cada); impacto em execução contínua não foi determinado.
- O launcher permanece no título de aplicação Godot com sufixo `(DEBUG)` fornecido pelo build; o título não mostra mais `E-003 Replay`.

## Próximo estado

Checklist V1.0 atualizado com validação gráfica nativa; V1.0 continua parcial. A revisão independente e a confirmação humana de cliques do mouse/múltiplas resoluções permanecem pendentes. Modo real continua sujeito à autorização pessoal específica; esta entrega não realizou chamadas externas.

### Refinamento visual — 2026-12-03

- Criado Theme Godot dedicado com a paleta verde escura, superfícies, bordas, cores fisiológicas, tipografia do sistema com fallback e estilos para controles nativos.
- Refinados painel lateral, cabeçalho compacto, indicadores fisiológicos em grade 2×2, abas horizontais, card de intenção, timeline e barra flutuante inferior. O fluxo agrupa ciclos contíguos equivalentes sem alterar os registros do backend.
- Corrigidos campos nulos que apareciam como `<null>` em cabeçalho/objetivo. O título da janela é aplicado após a cena terminar a inicialização.
- Sequenciamento visual agora repassa a sequência do snapshot do LiveAdapter ao Observatório e ignora eventos com sequência anterior ou igual. A correspondência histórica por `cycle_id` segue como fallback quando não há sequência.
- Revisor independente identificou também o caso de evento atrasado após snapshot e viewport estreita; ambos foram corrigidos e cobertos por teste. Na re-revisão estática, o testador aprovou as correções, observando que sua revisão não executou testes e que snapshots sem sequência dependem do fallback por `cycle_id`.
- Testes executados após os ajustes: `test_cognitive_observatory_tabs.gd` passou, incluindo viewports 280, 320, 1280, 1600 e 1920 px; `test_live_adapter_event_routing.gd` passou; cena principal headless carregou; `git diff --check` passou com aviso de normalização LF/CRLF em arquivo já modificado.
- Sessão gráfica offline descartável no Godot 4.4, 1024×600, renderer Compatibility/OpenGL, banco `artifacts/project-vulpes/ui-polish-final-20261203.sqlite3`, porta 8151, completou 18 ciclos e mostrou movimento, sincronização, painel nativo e timeline compactada. A captura gráfica foi inspecionada ao vivo. O operador voltou a interagir com a área de trabalho durante a captura; por isso, nenhuma imagem final desta rodada foi arquivada e não continuei a automação da janela.
- Uma captura PNG preexistente em `artifacts/ui-polish/current/2026-12-03T17-49-34-pensamentos-1280x720.png` foi preservada; ela antecede o agrupamento final e não é usada como prova visual dessa correção.
- Não houve mudanças no backend, contratos cognitivos, banco real ou composição do mundo. Nenhuma inferência ou chamada NVIDIA ocorreu.

Limites desta rodada: visualização interativa foi confirmada somente a 1024×600; geometrias lógicas 1280×720, 1600×900 e 1920×1080 foram testadas, não inspecionadas graficamente. A interação de mouse e uma nova captura PNG final ficaram sem confirmação por causa da entrada manual detectada. A V1.0 permanece parcial.
