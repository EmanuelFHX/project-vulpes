# Project Vulpes V1.0 — Controles de observação

Atualização da mesma missão V1.0; não abre nova RAP.

## Mudanças

- `FlyCamera3D` deixava o cursor capturado na inicialização/foco e tratava clique esquerdo como início de olhar. Agora inicia visível, só captura com botão direito não tratado sobre o cenário, libera ao soltar ou pressionar Esc e não toma eventos tratados pela interface.
- `SimulationCameraController3D` mantém cursor visível, ignora roda e botão direito sobre controles GUI, libera ao trocar o modo de câmera, e solta a captura ao sair da cena. Os oito modos foram preservados.
- O toolbar nativo ganhou o toggle **Repouso ×10**. A preferência é opcional; habilitada, acelera apenas o repouso persistente até 10×. Ao terminar/interromper, o backend volta à escala escolhida. Desligar o toggle durante o repouso restaura essa escala. Os intervalos continuam limitados a 60 s virtuais, persistidos atomicamente com fisiologia, relógio e checkpoint, e não reservam inferências ou slots de ação adicionais. O limite simulado e o prazo da operação continuam aplicados.
- Alterações de modo/ritmo usam o endpoint autenticado `/presentation`. O painel enfileira controles enquanto a requisição de histórico está ocupada e coalesce mudanças repetidas de apresentação para a última escolha. Eventos do backend atualizam o estado visual sem reenviar comando.
- O indicador de repouso mostra tempo transcorrido, máximo planejado, energia atual/meta, avanço fisiológico quando a origem está persistida e velocidade efetiva. Formatos exibem `h`/`min`; planos antigos sem `energy_start` mostram “recuperação não registrada”, sem inventar um valor.

## Existência real — leitura somente

Banco `artifacts/project-vulpes/real-first-existence-v3-20261204.sqlite3`, sessão `2f288330db254ae1aef7b54b2a6e9e20`:

- Integridade SQLite: `ok`; SHA-256 observado: `b80a87eb55c23b5c2e03cfd636b58ec62335c9679fbad1ce31f846d6cf404c99`.
- Checkpoint revision 88, tick 50; posição (-44.548, -47.548), saúde 100, energia 40.7924, fome 38.0828, sede 49.1104.
- Relógio: dia 2, 00:44:36. O plano de repouso continua `active`, máximo 8 h; havia transcorrido 38 min no checkpoint. A operação 8 (`3e2ef3360efe494c9d64ac6a9e66991e`) está `cancelled` por solicitação/encerramento do operador, com uma chamada, um slot e 3.980 tokens reservados.
- O plano histórico não contém energia inicial nem meta explicitadas na provenance. A UI não atribui um progresso fisiológico percentual a ele; fornece energia atual/meta e duração. O runtime retoma o plano e calcula a meta padrão atual sem reescrever o checkpoint.
- A leitura foi feita por SQLite `mode=ro`; não foi carregado o runtime, não houve ação offline nem alteração deliberada do banco/ledger.

## Validação

- Backend direcionado (runtime persistente e API): 76 testes aprovados, incluindo retomada durante repouso, ausência de nova inferência, velocidade automática temporária, retorno à escala selecionada, atualização autenticada da apresentação e ausência de publicação duplicada de `presentation.mode`.
- Godot 4.4 headless: `test_observation_mouse_controls.gd`, `test_cognitive_observatory_tabs.gd`, `test_live_adapter_event_routing.gd` e cena principal passaram. O teste de mouse verifica clique esquerdo, botão direito, soltura, Esc e troca de câmera; também confirma coalescência dos controles e dados de repouso.
- Suíte Python completa: **550 passed, 2.765 warnings** (`brain\.venv\Scripts\python.exe -m pytest tests -q` executado em `brain`). `compileall`, `pip check`, `git diff --check`, testes Godot listados acima e cena principal headless passaram. Uma primeira invocação da suíte a partir da raiz não encontrou o launcher histórico no `sys.path`; foi repetida do diretório correto.
- Revisão independente final: **aprovada com ressalvas**, 27 testes direcionados do revisor e dois scripts Godot headless. O revisor inicialmente encontrou um ciclo de eventos em `presentation.mode`; corrigido separando atualização visual de comando e publicando evento apenas em mudança. A revisão confirmou a correção. Não executou a suíte integral nem testes gráficos interativos.
- Acesso à automação de desktop local não está disponível nesta sessão. Portanto, não foram clicados os controles no Godot gráfico e não se afirma validação manual de hover, scroll, expansão, câmeras ou sensação do ritmo. Headless comprova os caminhos de script, não a usabilidade física do cursor.

Sem chamadas à NVIDIA. V1.0 permanece parcial; a retomada da existência real exige o fluxo de autorização pessoal já existente.
