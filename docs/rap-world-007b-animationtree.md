# RAP-WORLD-007B — AnimationTree e controle da raposa

**Data:** 29/11/2026  
**Estado:** implementação e validação técnica concluídas. Aprovação artística pelo operador não registrada.  
**Requisitos usados:** solicitação desta etapa (12 atividades) e contratos/limites de RAP-WORLD-007A. Nenhum arquivo de requisito mais detalhado da conversa original foi encontrado no workspace.

## Implementação

- `godot/scripts/FoxAnimationController3D.gd` cria um `AnimationTree` ligado ao `AnimationPlayer` do GLB e constrói uma `AnimationNodeStateMachine` com os 12 nomes importados. `Idle` é o estado hub; cada clipe tem transição de ida e volta com crossfade de 0,18 s.
- `godot/scenes/FoxAnimationControllerPreview3D.tscn` é uma bancada visual isolada, com iluminação, chão e câmera. Abrir a cena e executar com **F6**. Não altera cenas de mundo, vegetação, backend ou a origem `.blend`.
- A interface permite selecionar clipe, reproduzir/pausar, reiniciar, alternar loop e velocidade (0,1×–2×). Botão direito e arrasto orbitam; roda do mouse aproxima/afasta.
- O grafo anima poses do esqueleto. Nenhuma posição lógica, root motion de cena, colisão, física ou navegação foi adicionada; o backend continua autoridade sobre o estado simulado.

## Clipes e root motion

`godot/tests/validate_rap_world_007b_asset.py` verifica diretamente o GLB: 12 nomes esperados, canais animados presentes e zero canais de animação no nó raiz `AnimalArmature`. `Body` é filho direto do armature e tem canais de translação: a faixa vertical entre valores-chave é **1,292 unidades glTF (0,284 m)** em `Gallop_Jump` e `Jump_ToIdle`, após a escala 0,22 do armature. Portanto, há movimento no osso raiz do esqueleto nesses clipes, mas não canais de movimento no nó da cena nem código que aplique esse deslocamento à posição lógica da raposa. As faixas por clipe, nomes e SHA-256 estão em [asset-audit.json](assets/rap-world-007b/asset-audit.json).

O teste Godot também confirmou que os 12 clipes existem no `AnimationPlayer` importado; isso valida o recurso carregado no Godot 4.4, além da inspeção estática do GLB.

## Validação e evidências

Executados com Godot 4.4 stable:

- `godot/tests/validate_rap_world_007b_asset.py` — **PASS**: 12 clipes nomeados e sem canais no nó raiz.
- `godot --headless --path godot --script res://tests/validate_rap_world_007b.gd` — **PASS**: vínculo do AnimationTree/AnimationPlayer, nós dos 12 estados, travessia das transições, pause/resume, velocidade e loop.
- A cena gráfica foi renderizada no OpenGL Compatibility em 1280×720; cada captura amostra o clipe por volta de 48% de sua duração após o crossfade. Capturas dos 12 clipes: [Attack](assets/rap-world-007b/preview-Attack.png), [Death](assets/rap-world-007b/preview-Death.png), [Eating](assets/rap-world-007b/preview-Eating.png), [Gallop](assets/rap-world-007b/preview-Gallop.png), [Gallop_Jump](assets/rap-world-007b/preview-Gallop_Jump.png), [Idle](assets/rap-world-007b/preview-Idle.png), [Idle_2](assets/rap-world-007b/preview-Idle_2.png), [Idle_2_HeadLow](assets/rap-world-007b/preview-Idle_2_HeadLow.png), [Idle_HitReact_Left](assets/rap-world-007b/preview-Idle_HitReact_Left.png), [Idle_HitReact_Right](assets/rap-world-007b/preview-Idle_HitReact_Right.png), [Jump_ToIdle](assets/rap-world-007b/preview-Jump_ToIdle.png), [Walk](assets/rap-world-007b/preview-Walk.png). A amostra do crossfade `Idle` → `Gallop` está em [transition-Idle-to-Gallop.png](assets/rap-world-007b/transition-Idle-to-Gallop.png).
- Medição única após 2 s de aquecimento: **298 quadros em 4,965 s = 60,02 FPS**. GPU: AMD Radeon RX 580 2048SP; CPU: AMD Ryzen 5 5500; renderer Compatibility/OpenGL 3.3; resolução 1280×720. Dados em [benchmark.json](assets/rap-world-007b/benchmark.json). É uma amostra desta máquina/cena, sem baseline ou comparação de desempenho.

A inspeção das capturas confirma que a raposa, iluminação, sombra e controles são renderizados, e que poses diferentes aparecem para os clipes. Isso é evidência técnica visual, não aprovação artística. Uma execução inicial do editor 4.7.2 relatou a extensão nativa Terrain3D ausente; a validação final isolada foi feita com o Godot 4.4 do projeto e terminou sem erros na cena da raposa.

## Limites e continuidade

- As transições conectam todos os estados ao hub `Idle`; não há blend tree paramétrico nem classificação semântica além dos nomes originais. A inspeção registra as poses finais e uma amostra do crossfade, não uma aprovação artística da qualidade de cada transição.
- Clipes ausentes como sentar, dormir, farejar ou beber continuam ausentes; `Gallop_Jump` e `Eating` mantêm seus significados originais, sem substituições inferidas.
- Sem root motion lógico e sem integração ao backend. Nenhuma RAP-WORLD-007C foi iniciada ou autorizada por este relatório.
- Próxima etapa: nenhuma está autorizada nesta entrega; aguardar instrução do operador.
