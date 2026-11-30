# RAP-WORLD-007C — Movimentação visual, orientação e alinhamento ao terreno

**Data:** 30/11/2026  
**Estado:** implementação e validação técnica concluídas; aprovação artística humana não registrada.  
**Escopo:** controlador e prévias locais; sem alteração do backend, WebSocket, cenas principais, geografia, vegetação, animações de origem ou renderer global. RAP-WORLD-007D não foi iniciada.

## Arquitetura e autoridade

`FoxMovementController3D.gd` controla somente o pivô visual da raposa. O nó de movimento mantém posição/direção horizontal; `SurfaceTilt` recebe a inclinação suavizada e `FoxVisual3D` contém o modelo/skinned mesh. A AnimationTree anima o esqueleto. A translação do osso `Body` não é lida nem somada ao pivô, e clipes de salto não alteram a posição lógica ou o nó de movimento.

O controlador não escolhe destino, não cria desvio, não calcula rota nem altera backend. `set_authorized_target()` aceita somente a linha reta solicitada e rejeita o comando inteiro se alguma amostra falhar. A bancada do mundo avança uma lista fixa de pontos demonstrativos já validada; não é navegação da raposa. Não há física de personagem, colisão da raposa, IK ou salto funcional.

### API

- `set_reference_position(local_position)` fixa a referência visual em coordenadas locais X/Z do terreno.
- `set_authorized_target(local_target) -> bool` valida o segmento e executa a interpolação na velocidade visual atual.
- `set_direction(Vector2)` altera o alvo de observação/orientação sem deslocar.
- `observe_direction(direction, inspect_ground=false)` interrompe movimento e comanda `Idle_2` ou `Idle_2_HeadLow`.
- `set_visual_speed(meters_per_second)` define velocidade em m/s; zero interrompe.
- `stop_movement()` cancela o alvo e retorna a `Idle`.
- `reset_visual_state()` restaura pose, direção e referência inicial da cena.
- `set_position_immediate(local_position) -> bool` só teleporta quando o ponto passa `is_walkable_at`.
- `get_diagnostics()` expõe estado, animação, velocidade, posição amostrada, altura e rejeição atual.

O controlador pode receber destinos futuros de uma fonte externa autorizada. Nesta etapa, apenas os botões/rotas de demonstração fazem chamadas; não há integração de rede. Velocidades em metros pressupõem coordenadas Godot X/Z e escala espacial coerente com metros. Conversões de posição, direção, inclinação normal e velocidade consideram a transformação do nó de terreno.

## Animação e calibração de passada

O controller 007B foi preservado e recebeu API pública `set_locomotion()`/`get_current_animation()`, opção de ocultar seus controles e opção de não controlar a câmera da prévia. A máquina conserva `Idle` como hub e mantém crossfade de 0,18 s; `Walk` ↔ `Gallop` ganhou ligações diretas com o mesmo blend para evitar passar por `Idle`. A bancada escolhe `Idle`, `Walk`, `Gallop`, `Idle_2` e `Idle_2_HeadLow` pelos comandos locais.

`audit_rap_world_007c_gait.py` leu os canais IK do GLB sem modificar o asset:

| Clipe | Duração importada | Excursão longitudinal dos alvos IK dianteiros, após fator 0,22 | Referência de velocidade |
|---|---:|---:|---:|
| Walk | 1,0667 s | ~0,244 m | 0,23 m/s |
| Gallop | 0,5667 s | ~0,404 m | 0,71 m/s |

As referências resultam de excursão/duração assumindo um ciclo por clipe. São parâmetros visuais iniciais, não velocidades físicas atribuídas à raposa. O playback escala proporcionalmente à referência (limitado a 0,5–2×), e os valores são exportados/configuráveis. A sequência de capturas confirma pose e deslocamento concomitantes; não foi aplicado IK para fixar patas. A limitação de contato individual permanece, caso uma revisão artística posterior ainda constate foot sliding.

## Terreno e orientação

Para o mundo, o controlador usa `GeographyTerrain3D.height_at()` e `is_walkable_at()` do `TerrainMesh`. A primeira função interpola a própria malha triangulada; a segunda rejeita bordas, leito do rio, depressão do lago e inclinações acima de 38°. O trajeto é amostrado a cada no máximo 0,5 m de distância espacial. Não usamos raycasts contra vegetação/pedras: elas não definem a altura. Raycast continua fora do caminho preferido pois a geografia já tem sampler determinístico.

A altura da raiz visual converge com suavização exponencial; yaw e normal também são suavizados. A adaptação do corpo alinha `SurfaceTilt` à normal estimada por diferenças de altura de 0,5 m e limita a inclinação corporal a 20°. A inspeção da pose renderizada confirmou que a frente do modelo importado aponta no eixo local +Z; o yaw converte a direção do espaço do terreno para essa convenção e converge sem inversão abrupta. Observação estacionária muda apenas a orientação e a pose.

Na revisão da demonstração, foi identificado que a convenção inicial de yaw tratava a frente como -Z e fazia a raposa aparentar caminhar de ré. Corrigimos a conversão no controlador compartilhado, ajustamos a direção do reset e acrescentamos uma asserção do vetor frontal contra o destino. O teste runtime e as novas capturas confirmam a raposa voltada para a direção de marcha.

## Escala e obstrução da vegetação

O relatório 007A registra o modelo exportado em aproximadamente 0,232 m de largura × 1,229 m de comprimento × 0,577 m de altura. A inspeção runtime de `Grass` mediu AABB de malha estática de ~0,374 × 1,013 × 0,327 m; `Grass_Short` mede ~0,316 × 0,405 × 0,442 m antes dos fatores aleatórios configurados (0,8–1,3). Assim, a grama alta pode exceder a altura da raposa por fator aproximado 1,76 e o groundcover efetivamente encobre partes do modelo na clareira inicial.

O `MeshInstance3D.get_aabb()` simples da raposa skinned retornou apenas o limite base da malha (~0,051 × 0,130 × 0,285 m após o transform hierárquico) e **não inclui a deformação do esqueleto**; não é uma medida confiável do contorno renderizado. Na captura da bancada, ao lado de uma referência vertical de 1 m, a silhueta projetada fica perto de 0,6 m e é compatível com o valor de 007A, embora a projeção não seja metrologia. Não foi encontrada evidência técnica suficiente para declarar incompatibilidade de escala nem para redimensionar a raposa.

Recomendação artística separada: avaliar os tipos/alturas do groundcover ou a composição de uma faixa visual no mundo quando houver tarefa autorizada para vegetação. Esta etapa não alterou nem redistribuiu vegetação.

## Bancadas e execução

- Abrir `res://scenes/FoxMovementPreview3D.tscn` e executar com **F6**. Controles em PT-BR: caminhar, correr, parar, curva, direção, velocidade, subir, descer, observar, inspecionar e reset. A malha local contém plano ondulado, rampa, inclinação lateral suave, pontos de parada e poste de 1 m. A câmera e a iluminação são próprias da bancada.
- Abrir `res://scenes/FoxWorldMovementPreview3D.tscn` e executar com **F6**. Selecionar clareira, floresta, colinas, margem do rio ou entorno oeste do lago; posicionar início e iniciar percurso. A câmera segue a raposa. Segmentos recusados interrompem a demonstração sem recálculo.
- O controller 007B conserva a prévia histórica `FoxAnimationControllerPreview3D.tscn`, seus controles e sua câmera padrão.

Percursos do mundo em coordenadas locais (X,Z), amostrados a cada ≤0,5 m com limite 38°: clareira `(0,0)…`; floresta `(-42,0)…`; colinas `(-40,40)…`; margem do rio `(61,-8)…`; lado oeste do lago `(36,80)…`. As listas completas estão em `FoxWorldMovementPreview3D.gd`. Todos os cinco segmentos foram aceitos; tentativas anteriores próximas à margem do lago foram recusadas e substituídas por pontos caminháveis mais externos. Não cruzam água ou área que o sampler marca como não caminhável.

## Validação e evidências

Executado com Godot 4.4 stable:

- `tests/validate_rap_world_007c.gd` — **PASS**: carregamento, posicionamento imediato, Idle→Walk→Idle, Walk→Gallop→Walk, partida/parada, orientação suave e vetor frontal +Z apontando para o destino, alinhamento da normal, velocidade alterada parado, observação/inspeção estacionária, subida/descida, rejeição de destino, interrupção de salto e ausência de deslocamento do pivô por animação.
- `tests/validate_rap_world_007c_world_routes.gd` — **PASS** nos cinco percursos; teste espaçado em até 0,5 m e limite de 38°.
- `tests/validate_rap_world_007c_world_preview.gd` — **PASS**: slider em zero cancela a sequência e a parada não avança o waypoint.
- Carregamento headless das cenas da bancada e da prévia do mundo — **PASS**.
- `tests/audit_rap_world_007c_gait.py` — **PASS**, durações e 4 alvos IK de translação por clipe (Walk/Gallop).
- `tests/inspect_rap_world_007c_scale.gd` — executado; AABB skinned marcado como não autoritativo, dimensões estáticas da vegetação registradas.
- Regressão 007B: `tests/validate_rap_world_007b_asset.py` e `tests/validate_rap_world_007b.gd` — **PASS** após a extensão compatível do controller.
- Inspeção gráfica real em OpenGL Compatibility: capturas comparadas visualmente; bancada mostra pose Walk e o mundo mostra obstrução por groundcover. Isso é evidência técnica, não aprovação artística humana.
- Revisão independente do agente `testador`: **APROVADO COM RESSALVAS** após retirar achado de pausa que já estava corrigido; inspeção final foi estática, sem aprovação visual. O caso do slider zero foi também exercitado no teste runtime `validate_rap_world_007c_world_preview.gd`.

Capturas: [bancada parada](assets/rap-world-007c/bench-parada.png), [bancada caminhando](assets/rap-world-007c/bench-caminhando.png), [mundo parado](assets/rap-world-007c/world-parada.png) e [mundo caminhando](assets/rap-world-007c/world-caminhando.png). Regiões: [clareira](assets/rap-world-007c/world-rota-clareira.png), [floresta](assets/rap-world-007c/world-rota-floresta.png), [colinas](assets/rap-world-007c/world-rota-colinas.png), [rio](assets/rap-world-007c/world-rota-rio.png) e [lago](assets/rap-world-007c/world-rota-lago.png). As imagens de floresta e lago também evidenciam oclusão por copas/estruturas a partir do ponto da câmera; o plano de movimento usa apenas caminhabilidade geográfica e não evita colisões decorativas. O resumo FPS está em [benchmark.json](assets/rap-world-007c/benchmark.json); auditoria de passada em [gait-audit.json](assets/rap-world-007c/gait-audit.json).

Vídeo curto não foi produzido: não há `ffmpeg` instalado no ambiente; gerar vídeo exigiria adicionar ferramenta, proibido pelo escopo. As capturas PNG e JSON foram salvas sem dependências novas.

### Desempenho

Godot 4.4 stable, renderer Compatibility/OpenGL, 1280×720, GPU AMD Radeon RX 580 2048SP, CPU AMD Ryzen 5 5500. Aquecimento de 2 s; amostras separadas de 5 s em cada estado; câmera da bancada fixa e câmera de mundo a ~1,8 m do pivô; FPS agregado por quadros/tempo decorrido.

| Cena | Parada | Caminhando |
|---|---:|---:|
| Bancada isolada | 60,29 FPS | 60,30 FPS |
| Mundo otimizado | 60,13 FPS | 60,14 FPS |

São medições locais nestas condições. Não são comparadas aos 60,02 FPS da 007B nem aos benchmarks históricos do mundo.

## Arquivos e preservação

Criados: `godot/scripts/FoxMovementController3D.gd`, `godot/scripts/FoxMovementPreview3D.gd`, `godot/scripts/FoxWorldMovementPreview3D.gd`, cenas `FoxMovementPreview3D.tscn` e `FoxWorldMovementPreview3D.tscn`, scripts de validação/auditoria em `godot/tests/` e evidências em `docs/assets/rap-world-007c/`.

Modificados: `godot/scripts/FoxAnimationController3D.gd` (API de locomoção, transições diretas Walk/Gallop e opções de UI/câmera); esta documentação e registros de conhecimento relacionados. Backup pré-edição do controller 007B: `backups/rap-world-007c-before/FoxAnimationController3D.gd`, SHA-256 `5AE82F4CB9203A88060645E56D764555C6C262378D718E198E02C2ED840D2B6B`.

`Fox.blend`, `fox.glb`, clipes, esqueleto e materiais não foram editados. Também não foram modificados backend, manifesto, geografia, água, vegetação/MultiMesh, estruturas/caverna, atmosfera ou renderer global.

## Limitações

- O groundcover encobre parte da raposa na prévia de mundo, inclusive na clareira amostrada. A vegetação ficou intacta conforme o escopo.
- A calibração usa movimento de alvo IK como referência e precisa de revisão visual de contato em câmera próxima; não implementamos IK nem correção de pata individual.
- A referência de escala veio do relatório 007A e de proporção projetada com poste de 1 m; AABB estático do esqueleto não mede o contorno deformado.
- Não foi feita aprovação artística humana. A próxima etapa RAP-WORLD-007D não está autorizada por esta entrega.
