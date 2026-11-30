# RAP-WORLD-007E — Integração visual definitiva da raposa

**Estado: implementada e validada tecnicamente. Aprovação artística do operador pendente.** A cena standalone carrega no Godot 4.4/OpenGL Compatibility, as verificações A–E passam, capturas foram geradas numa execução gráfica real e o benchmark foi medido na RX 580 2048SP. A validação não integra nem altera a simulação Python.

## Arquitetura entregue

`SimulationWorld3D.tscn` instancia uma única `FoxWorldMovementPreview3D.tscn`. Essa prévia referencia uma vez `WorldGeography3DDecoratedOptimized.tscn` e uma raposa (`FoxVisual3D`). Reutiliza `FoxMovementController3D`, o controller corporal 007B/AnimationTree e o mundo MultiMesh. Não instancia `WorldAuthoring3D`, não inclui uma segunda geografia e não executa bake/gerador. A cena de autoria e as bancadas continuam independentes.

`SimulationWorld3D.gd` expõe `simulation_ready`, `visual_state_changed`, `set_authorized_position`, `set_target`, `set_visual_speed`, `set_orientation`, `request_action` (`wait`, `observe`, `approach`, `inspect`), `stop_movement`, `reset_visual`, `get_visual_state`, `set_day_fraction`, `set_camera_mode`, `set_camera_distance`, `set_camera_height` e `set_demo_enabled`. A leitura do alvo vem agora de `FoxMovementController3D.get_diagnostics()` por `alvo_local`, sem depender de campo privado. Os comandos de deslocamento mantêm o sampler geográfico e recusam destinos inválidos; o controller não escolhe rotas nem ações.

O painel em português exibe estado/animação, posição e alvo, yaw, velocidades, multiplicador, altura/inclinação do terreno, FPS, câmera e horário. Tem comandos das quatro ações, parada/reinício, modos de câmera, alternância da demonstração e slider de fração do dia. F8 alterna o painel de diagnóstico e o HUD de rotas 007C: apenas um CanvasLayer fica visível por vez. Isso corrige a sobreposição observada na primeira captura. O HUD de atmosfera pertencente à cena anterior é ocultado apenas nesta integração, pois o novo painel fornece controle de horário. O modo de demonstração desligado interrompe percursos e oculta os controles de rota; o estado visual continua aguardando comandos explícitos. A demonstração pode ser reativada pelo operador.

## Diagnóstico do timeout anterior

O timeout de 90 s não foi reproduzido com a cena atual: A–E completam em até ~1,4 s após o processo carregar o projeto. O teste antigo tinha busca recursiva ampla e caminhos de `assert` que podiam sair antes do `quit`; ambos eram riscos do harness e foram substituídos por consultas focadas/verificações não fatais. Como não há trace da execução que expirou, a causa exata daquele timeout permanece indeterminada; ele não constitui evidência de falha da cena. O teste isolado também encontrou e corrigiu acessos a labels nulos no preview 007C quando a demonstração está desligada. O UID antigo da referência ao mundo foi removido da cena 007C; o caminho textual continua igual.

Instrumentação no log `user://rap_world_007e_timing.log` separa carregamento do PackedScene, instanciação, entrada na árvore/`_ready` recursivo, sinal `simulation_ready`, primeiros quadros e resolução de geografia/terreno, vegetação, atmosfera, raposa, AnimationTree, movimento, câmera e painel. Uma execução headless Godot 4.4 registrou:

| Marco | Tempo observado |
|---|---:|
| `load(SimulationWorld3D.tscn)` | 586 ms |
| `PackedScene.instantiate()` | 21 ms |
| Entrada na árvore + `_ready` recursivo | 382 ms |
| Dois primeiros quadros | 160 ms |
| Sinal `simulation_ready` | emitido durante `_ready` |
| Cena completa até resolução dos componentes | ~1,35 s desde o início do processo de teste |

Os marcos internos após `_ready` são verificações de disponibilidade, não medidas isoladas do tempo gasto por cada subsistema. A parcela de inicialização da geografia, MultiMesh, AnimationTree e demais filhos está contida nos 382 ms de `_ready` recursivo; não atribuí tempos inventados a eles.

## Testes executados

Todos com Godot 4.4 stable e `--headless`, exceto o benchmark/capturas explicitamente gráficos:

| Cenário | Resultado | Tempo aproximado |
|---|---|---:|
| A — mundo otimizado sem raposa | passou; um mundo, sem raposa, 112 lotes, 10.009 instâncias MultiMesh | 1.14 s |
| B — raposa/controladores sem mundo | passou; AnimationTree ativo e 12 clipes | 18 ms |
| C — mundo + raposa, demonstração/UI de rotas desligada | passou; inclui desativação depois de iniciar sem controles, sem erros de UI | 1.17 s |
| D — mundo + raposa + câmera | passou; câmera ativa e deslocamento panorâmico observável | 1.14 s |
| E — SimulationWorld3D completa | passou; uma raposa/mundo, 112 lotes/10.009 instâncias, quatro ações, ambiente, câmeras, toggle e rejeições inválidas | 1.38 s até o último marcador |

O caso E também verificou os efeitos de `wait`/`Idle`, `observe`/`Idle_2`, `inspect`/`Idle_2_HeadLow` e alvo de `approach`, rejeição de ação desconhecida e ponto fora da caminhabilidade, mudança horária, movimento da câmera panorâmica e estabilidade após desacoplá-la. A auditoria 007B permanece a evidência de integridade das 12 animações e root motion; esta etapa não alterou o asset nem seus clipes.

O teste E também valida a exclusão mútua dos HUDs: diagnóstico aberto esconde o HUD de rotas; ocultar diagnóstico revela rotas; reabrir diagnóstico volta a ocultá-las.

`godot --headless --editor --path godot --quit-after 6` terminou com código 0 e sem erros de parse da cena 007E. Ao encerrar, o editor imprimiu avisos de tarefas `ProgressDialog` canceladas, cinco mensagens de regeneração do relevo por script `@tool` e um UID inválido resolvido pelo caminho textual numa cena antiga (`FoxWorldPreview3D.tscn`). A cena otimizada não mudou em relação ao hash arquivado no backup 007E; não executei o gerador de vegetação.

## Capturas e revisão visual

Capturas reais da execução gráfica em [docs/assets/rap-world-007e](assets/rap-world-007e/):

- [Panorâmica — meio-dia](assets/rap-world-007e/panoramica_meio-dia.png)
- [Panorâmica — entardecer](assets/rap-world-007e/panoramica_entardecer.png)
- [Panorâmica — noite](assets/rap-world-007e/panoramica_noite.png)
- [Raposa parada, câmera de acompanhamento](assets/rap-world-007e/parada_acompanhamento.png)
- [Raposa caminhando, câmera de acompanhamento](assets/rap-world-007e/raposa_caminhando.png)
- [Raposa ao meio-dia](assets/rap-world-007e/raposa_meio-dia.png)
- [HUD de diagnóstico sem sobreposição](assets/rap-world-007e/hud-diagnostico-sem-sobreposicao.png)
- [HUD de rotas, alternado pelo F8](assets/rap-world-007e/hud-rotas-sem-sobreposicao.png)

A inspeção das imagens confirma que a cena renderiza, a raposa está na clareira e o rio/montanhas aparecem na panorâmica. A vegetação baixa ainda se sobrepõe às patas e ocupa muito do enquadramento próximo da raposa, limitação herdada da composição/escala 007D.1. Isso fica registrado para avaliação artística; não alterei distribuição ou escala ambiental nesta integração. A revisão independente estática de acompanhamento aprovou com ressalvas: confirmou que A–D são testes isolados e E cobre a cena integrada, e apontou lacunas de efeitos/câmera/estado privado, que foram cobertas. As duas ressalvas finais de baixa severidade (leitura privada da câmera no teste D e falta de guarda headless no runner gráfico) foram corrigidas depois dessa revisão. Uma proteção adicional na desativação da demonstração sem UI foi seguida por nova execução A–E; não houve outra revisão independente após essas correções finais. O revisor não executou Godot; os testes e a inspeção gráfica foram executados separadamente por esta tarefa. **Aprovação artística do operador continua pendente.**

## Benchmark gráfico

Script: `godot/tests/capture_benchmark_rap_world_007e.gd`; standalone com janela, Compatibility, resolução 1280×720, VSync desligado, FPS máximo 0, 120 quadros de aquecimento e 5 s de amostra por condição. GPU AMD Radeon RX 580 2048SP; CPU AMD Ryzen 5 5500; horário visual 12:00; cenas com a vegetação e atmosfera integradas. O runner registra draw calls e primitivas médias por quadro.

| Condição | FPS médio | Quadro médio / máximo | Draw calls médios | Primitivas médias |
|---|---:|---:|---:|---:|
| Parada, panorâmica | 295.61 | 3.38 / 8.91 ms | 458.6 | 228.401 |
| Parada, acompanhamento | 340.63 | 2.94 / 8.18 ms | 115.7 | 106.226 |
| Caminhando, acompanhamento | 378.53 | 2.64 / 8.02 ms | 93.7 | 95.399 |

O custo varia principalmente pelo enquadramento e objetos visíveis. Essas amostras curtas e com VSync desligado não são uma comparação direta com o benchmark histórico de 31,23 FPS: a configuração e a câmera históricas não foram reproduzidas com precisão suficiente para uma comparação controlada. No encerramento, Godot reportou duas texturas GL vazadas de 21.844 bytes cada; o processo terminou com código 0. Não medi memória/performance prolongada nem fiz análise de GPU fora dos contadores do Godot.

## Backup, preservação e arquivos

O backup específico `backups/RAP-WORLD-007E-pre-change/manifest.json` permanece disponível, com SHA-256 e tamanho dos dez recursos de base. Não limpei working tree, não rodei gerador/bake, não editei backend, manifesto ou caminhabilidade e não alterei o modelo ou animações da raposa. A cena otimizada foi verificada em runtime com 112 lotes e 10.009 instâncias; autoria permanece uma cena separada.

Criados: `godot/scenes/SimulationWorld3D.tscn`, `godot/scripts/SimulationWorld3D.gd`, `godot/tests/validate_rap_world_007e.gd`, `godot/tests/validate_rap_world_007e_isolated.gd`, `godot/tests/benchmark_rap_world_007e.gd`, `godot/tests/capture_benchmark_rap_world_007e.gd` e capturas citadas. Modificados: `godot/scripts/FoxWorldMovementPreview3D.gd`, `godot/scripts/FoxMovementController3D.gd`, referência textual ao mundo em `godot/scenes/FoxWorldMovementPreview3D.tscn`, além deste relatório e estado/roadmap da base de conhecimento.

## Execução e limitações

No Godot: abrir `res://scenes/SimulationWorld3D.tscn` ou executar o benchmark/capturas standalone com `res://tests/capture_benchmark_rap_world_007e.gd`. A API exige comandos externos explícitos; a demonstração existente é rotulada como demonstração visual. Nenhum WebSocket, cognição, navegação autônoma, física ou contrato novo do backend foi adicionado.

Limitações: aprovação artística não recebida; vegetação encobre parte da raposa; o painel foi verificado estruturalmente, mas sua disposição e interação por mouse não foram revisadas; os testes de animação desta integração confirmam os estados principais, não repetem todas as 12 transições ou verificam deformação quadro a quadro; o benchmark é curto e não serve como garantia de 30 FPS em todo hardware. O interior da caverna não foi tocado. RAP-WORLD-008 não foi iniciada.
