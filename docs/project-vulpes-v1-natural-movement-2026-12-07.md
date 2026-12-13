# Project Vulpes V1.0 — movimentação natural

Data: 2026-12-07. Escopo: reproduzir visualmente deslocamentos autoritativos no Godot; provider offline e bancos descartáveis. Nenhum dado da existência real foi usado em execução.

## Diagnóstico da operação 5

Consulta somente leitura do banco `artifacts/project-vulpes/real-first-existence-v3-20261204.sqlite3`, com `PRAGMA integrity_check = ok`:

- A ocorrência `StrategicPlanValidationError` foi `exploration-direction-not-authorized`. A decisão indicou `explore`, direção 180° (sul); o contexto daquela decisão autorizava a rota de fronteira a 225° (sudoeste). A rejeição preservou a validação e não executou a ação.
- A operação foi encerrada por `simulation_time_limit`, não pelos limites de chamadas, tokens, ações ou tempo real. Foram reservados 9/20 chamadas, 45.027/120.000 tokens, 13/60 slots e 46,334/1.200 s reais. O limite simulado era 21.600.000.000 µs; foram usados 18.018.000.000 µs, restando 3.582.000.000 µs (59 min 42 s). A próxima ação `rest` exigia 3.600.000.000 µs (1 h), excedendo o saldo em 18 s. O backend registrou `simulation_time_limit` e que a ação não começou.
- O backend executou nove aproximações de 3 m, chegando aproximadamente de (0, −3) a (−12,73, −15,73). A origem dessas coordenadas são segmentos `from`/`to` das etapas `approach` realmente executadas pelo A*.

## Causa do salto visual

Antes da correção, `action.completed` comunicava a pose final e o Godot atualizava repetidamente o alvo do controlador. O backend não enviava os segmentos de rota percorridos; a interpolação perseguia o destino mais recente, portanto destinos sucessivos podiam substituir os anteriores e uma linha direta podia cortar curvas do A*.

O backend agora inclui em `action.completed.movement_path` apenas os segmentos `approach` presentes nos eventos autoritativos daquela ação. O adapter converte cada ponto pela convenção espacial v2 e os coloca em ordem numa fila visual. O controlador caminha segmento por segmento, suaviza orientação, acelera/freia e valida cada trecho pela mesma máscara/sampler geográfico do mundo. Poses recebidas durante reprodução atualizam a posição autoritativa sem apagar a fila.

Snapshots válidos de inicialização/recuperação reconciliam imediatamente. A fila é limitada a 128 ações pendentes no total (incluindo a ação em reprodução) e 32 segmentos por ação. Se atingir o limite, o viewer limpa o backlog e reconcilia para a última pose autoritativa, sinalizando a recuperação; se a pose não for caminhável ou o trajeto for descontínuo/inválido, a sincronização é bloqueada em vez de inventar um caminho.

## Ritmo e sincronização

- Ritmo padrão: 0,75 m/s de apresentação a 1×; controles 0,5×, 1×, 1,5× e 2×.
- Pausa da reprodução visual é independente da pausa/continuação da simulação. Ela não muda relógio, fisiologia ou eventos do backend.
- Observatório e toolbar informam estado de apresentação e número de ações pendentes separadamente da operação autoritativa. A ação já concluída no backend é apresentada como reprodução pendente, não como ainda em execução lógica.
- O backend pode avançar antes de o viewer terminar. A fila é limitada; em sobrecarga extrema há reconciliação visível, e não contrapressão do backend. Os limites operacionais atuais (até 60 ações reais e até 10.000 ciclos offline por operação) ficam abaixo/acima da capacidade dependendo da duração e podem exigir reconciliação em sessões offline longas.

## Descanso, diário e operação

`rest` permanece apresentado por 4 s com `Idle_2_HeadLow`, e depois volta a `Idle`. A raposa não possui clipe deitada/sono entre as 12 animações disponíveis; não foi usado o clipe `Death` nem alterados esqueleto, modelo ou ativos. A postura continua em pé e é uma aproximação provisória, portanto o requisito de repouso deitado não está validado.

O diário gera descrições curtas a partir da ação e do resultado confirmados (por exemplo, descanso concluído), preservando o tempo virtual somente quando presente nos eventos. Não altera registros históricos nem usa UTC para inventar horário virtual.

## Validação gráfica e evidências

Foi iniciada a aplicação gráfica pelo launcher Windows com backend local, Godot 4.4 / Compatibility / AMD Radeon RX 580, monitor 1536×864 (janela capturada 1217×723), porta 8142, fisiologia V3, provider offline e banco descartável `artifacts/project-vulpes/movement-visual-capture-20261207.sqlite3`. Foram executados 30 ciclos limitados; o viewer conectou, recebeu snapshot e mostrou raposa e Observatório nativo. `PRAGMA integrity_check=ok` no banco descartável, incluindo seu WAL; launcher, Godot e porta foram encerrados/liberados. A barra inferior ficou parcialmente cortada no limite inferior da janela capturada.

Durante aproximadamente 30 s de reprodução foram capturadas 16 imagens a cada 2 s. Entre as amostras, o HUD caiu de 24 para 17 ações pendentes enquanto a câmera acompanhava a raposa e a cena mudava gradualmente. Quatro capturas recortadas ao Godot estão arquivadas:

- [início da reprodução — 24 pendentes](../artifacts/project-vulpes/diagnostics/movement-sequence-20261207/godot-frame-00.png)
- [10 s — 22 pendentes](../artifacts/project-vulpes/diagnostics/movement-sequence-20261207/godot-frame-05.png)
- [20 s — 20 pendentes](../artifacts/project-vulpes/diagnostics/movement-sequence-20261207/godot-frame-10.png)
- [30 s — 17 pendentes](../artifacts/project-vulpes/diagnostics/movement-sequence-20261207/godot-frame-15.png)

A reprodução ao vivo demonstrou movimento contínuo e redução da fila, sem saltar para o destino final enquanto havia ações pendentes. `ffmpeg` não está instalado, então não foi produzido vídeo. A captura não certifica colisão contra cada malha decorativa: o viewer verifica a caminhabilidade geográfica; o backend permanece autoridade e não possui colisão global das 10.009 instâncias naturais.

Testes: suíte Python **535 passed**; `compileall`, `pip check`, `git diff --check`, `validate_rap_world_009c_actions.gd`, `test_cognitive_observatory_tabs.gd` e `test_live_adapter_event_routing.gd` passaram. O teste de ações verifica rota em curva com três segmentos, pose em trânsito, yaw intermediário e final, descanso, 128 ações contando 1 em reprodução + 127 na fila, e reconciliação da 129ª. Revisão independente estática: aprovada com ressalvas; a revisão inicial identificou off-by-one do limite e falta de asserção intermediária do yaw; ambos foram corrigidos, e o teste Godot foi repetido após a correção. O revisor não executou os testes; o primeiro não recebeu o caminho do banco para conferir operação 5, que foi auditada separadamente em leitura somente.

## Preservação e limites

SHA-256 do banco V3 original após a tarefa: `28cea742c857eb48d749701c1c9d012a6c0d703f5cb00a6563fdfc85d53c05df`, igual ao hash inicial desta sessão. `integrity_check=ok`; não houve migração nem ação offline nele. WAL estava vazio. Nenhuma chamada à NVIDIA foi realizada.

Validação gráfica cobriu caminhada/exploração offline contínua. O teste de cena headless cobriu descanso e fila sobrecarregada; colapso/recuperação não foram observados nesta execução gráfica. O trajeto ao vivo percorreu as rotas dadas pelo backend, mas as capturas não demonstram que um collider decorativo específico tenha sido contornado. A postura de descanso continua em pé. O viewer foi encerrado por interrupção do processo do launcher após a coleta; o log de encerramento imprimiu avisos BUG de strings estáticas do Godot, cuja relação com encerramento forçado versus defeito do engine não foi determinada. A operação real permanece sem autorização e sem execução.
