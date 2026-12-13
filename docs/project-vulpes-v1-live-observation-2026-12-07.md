# Project Vulpes — contrapressão da observação ao vivo

Data: 2026-12-07. Continuação da implementação V1.0; nenhum provider real foi usado.

## Implementação

O Godot envia pelo WebSocket autenticado apenas `{"type":"viewer.playback","pending_actions":N}` a cada 250 ms enquanto sessão e snapshot estão sincronizados. O servidor valida o formato estrito, o inteiro entre 0 e 128 e a associação à conexão autenticada. O protocolo continua rejeitando mensagens de ação e controle. Telemetria não autoriza inferências nem altera estado da raposa.

**Atualização temporal de 2026-12-07:** o critério de watermark 8 descrito no relatório inicial foi substituído. No modo **ao vivo**, um ciclo só é liberado com viewer recente quando a fila de ações e a duração virtual pendente chegam a zero. Cada ciclo liberado reserva um espaço até o próximo heartbeat reconciliar a fila, evitando reutilizar telemetria antiga. O modo acelerado continua pulando somente a espera de apresentação.

Um report expira após 3 s; a desconexão remove-o e libera o runtime. O deadline da execução e o evento de pausa interrompem a espera. Assim, queda do viewer não prende a existência. O modo **acelerado** pula somente essa espera de apresentação e mantém os limites e validações normais. O tempo virtual nunca deriva de FPS, polling ou heartbeat.

O estado distingue pausa da apresentação e pausa cognitiva. Quando o backlog realmente bloqueia um ciclo, o backend publica `presentation.backpressure`; o Observatório informa que o próximo ciclo está aguardando espaço visual. A seleção do modo faz parte da operação offline visível no status. A pausa visual pode deixar o backend avançar até o watermark; a pausa da existência continua sendo o controle para interromper a execução.

Os controles de apresentação permanecem em 0,5×, 1×, 1,5× e 2× e afetam somente a reprodução. A ação de descanso recebe uma apresentação curta de 4 s usando `Idle_2_HeadLow`; o modelo não possui animação deitada. A duração do descanso, fisiologia e relógio são concluídos pelo backend e não são escalados pela animação.

## Validação

- Testes focados da API/runtime, hub WebSocket e persistência: **86 passed**.
- Suíte completa: **538 passed, 2.684 warnings** em 298,30 s.
- Godot headless: regressão de ações/trajetórias e tabs do Observatório aprovadas; roteamento de eventos passou.
- Launcher real do projeto, Godot 4.4, Compatibility renderer / AMD Radeon RX 580, porta 8146, provider offline, banco descartável `artifacts/project-vulpes/live-backpressure-final-20261207.sqlite3`: **9 ciclos concluídos**, `presentation_mode=live`, `stop_reason=cycles`. A janela Godot permaneceu aberta para reproduzir as ações pendentes; duas capturas separadas por 3 s mostram a câmera/raposa seguindo o cenário e o indicador de fila pendente desaparecendo.
- Capturas atuais: [frame 00](../artifacts/project-vulpes/diagnostics/live-backpressure-frame-00-20261207.png) e [frame 01](../artifacts/project-vulpes/diagnostics/live-backpressure-frame-01-20261207.png).
- Uma execução diagnóstica offline de 30 ciclos atingiu o timeout do launcher de 180 s antes de concluir. Não foi mascarada como sucesso; ela motivou a reserva de créditos entre heartbeats. O teste integrado com WebSocket confirma que live fica aguardando com 8 pendentes, retoma ao reportar 0, acelerado ignora o gate e desconectar libera a espera.
- A tentativa diagnóstica deixou o arquivo descartável `artifacts/project-vulpe` e seus sidecars SQLite. O arquivo contém uma sessão/65 ciclos, `integrity_check=ok`, e foi preservado como evidência; não é o banco da existência real nem foi usado para retomar uma sessão.
- Nenhum banco real/histórico foi aberto para escrita; nenhuma chamada NVIDIA.

## Limitações e semântica

O viewer é quem informa sua profundidade; só conexões locais autenticadas podem reportá-la. Reportar uma fila falsa pode afetar o ritmo, mas não concede autoridade sobre decisões, ações, posição ou orçamento. Sem um viewer que envie telemetria, o runtime segue sem contrapressão. Uma fila saturada da própria reprodução visual ainda usa a reconciliação de emergência já documentada. Descanso mantém a pose `Idle_2_HeadLow`; não existe clipe deitado.

## Revisão independente

Parecer estático final: **APROVADO COM RESSALVAS**. A revisão confirmou autenticação, formato telemetry-only, expiração, liberação ao desconectar, pausa/deadline e bypass explícito em modo acelerado. Ressalva: um viewer local autenticado ainda pode declarar profundidade falsa e alterar o ritmo; isso não concede ação, repetição ou autorização cognitiva, mas o gate não é atestado de renderização contra cliente comprometido. O revisor não executou testes, GUI, provider ou banco; as evidências dinâmicas são do agente principal.

Na revisão estática inicial, heartbeats poderiam ser reutilizados enquanto o viewer ainda não enviara atualização. Isso foi corrigido com reserva de um espaço por ciclo liberado e reconciliação no heartbeat seguinte; os testes cobrem a fronteira.
