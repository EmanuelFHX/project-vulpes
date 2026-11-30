# Estado do projeto

**Atualizado:** 2026-11-30. Este arquivo é uma fotografia documental, não uma confirmação de runtime. Confirme arquivos, Git e processos antes de executar qualquer etapa.

## Estado por área

| Área | Estado documentado | Aprovação/limite |
|---|---|---|
| Backend e ciclo cognitivo | Implementados em etapas RAP-001–012; contratos, memória e experimentos têm relatórios e testes existentes. | Não executei testes nesta consolidação. Verifique o código atual antes de confiar em relato histórico. |
| RAP-007B.2A | Relatório final registra **APTO COM RESSALVAS NÃO IMPEDITIVAS** após auditoria, FIX.1 e FIX.2. | A auditoria inicial foi **NÃO APTO**; veredictos são cronológicos e separados em [SECURITY](SECURITY.md). Validação visual não foi repetida no relatório final. |
| Experimentos | E-001–E-006 têm relatórios; E-004/005/006 registram três chamadas reais autorizadas cada. | Autorizações históricas expiraram como autorização operacional; nenhuma nova chamada está autorizada por estes documentos. |
| Godot: replay e viewer | Replay e integração WebSocket têm relatórios e implementação. | Viewer é representação; conexão não inicia ciclos. Validação visual do estado atual não foi feita nesta tarefa. |
| Mundo 3D | Geografia, água, vegetação, estruturas, atmosfera e cenas de autoria/otimizadas estão documentadas. | A integração cognitiva continua baseada em manifesto e mundo backend 2D; não há prova aqui de navegação/física 3D contínua. |
| RAP-WORLD-006A | Diagnóstico MultiMesh/LOD posterior registra correção visual em teste; operador depois disse que as árvores estavam corrigidas. | Relatórios 006A e 006A.1 têm explicações e estados diferentes; falta sincronizar formalmente o status e o benchmark pós-correção. |
| RAP-WORLD-007A | Importação e galeria da raposa concluídas tecnicamente; 12 animações e 51 ossos documentados. | Aprovação artística e integração ao runtime cognitivo pendentes no relatório. Groundcover encobre parte da raposa no preview. |
| RAP-WORLD-007B | Controller `AnimationTree`, máquina de estados e preview independente implementados; testes Godot/Python, capturas e medição no [relatório 007B](../rap-world-007b-animationtree.md). | Validação técnica concluída; aprovação artística não registrada. Sem root motion lógico, física, colisão ou integração ao backend. RAP-WORLD-007C não iniciada. |
| RAP-WORLD-007C | Controller visual, integração de locomotion, bancada independente e prévia com rotas fixas de demonstração implementados; relatório e evidências em [007C](../rap-world-007c-movimentacao-visual.md). | Regressão repetida nesta tarefa: testes Godot/Python passaram. Aprovação artística não registrada. |
| RAP-WORLD-007D | Auditoria de escala, galeria experimental e câmeras concluídas; relatório em [007D](../rap-world-007d-refinamento-corporal-ambiental.md). | A proposta experimental foi consolidada sob autorização específica na 007D.1; veja estado e evidências abaixo. |
| RAP-WORLD-007D.1 | Escalas ambientais persistidas na cena de autoria e refeitas na cena MultiMesh; inventário, preservação, Painter, capturas, testes e benchmark em [007D.1](../rap-world-007d1-consolidacao-escala-ambiental.md). | 10.009 instâncias e posições/rotações preservadas. Validação técnica concluída; revisão artística pendente. |
| RAP-WORLD-007E | Cena `SimulationWorld3D`, API visual explícita, integração 007B/007C, painel, modo demo e câmeras; detalhes/evidências em [007E](../rap-world-007e-integracao-visual-definitiva.md). | Testes A–E passaram; 10.009 instâncias/112 lotes confirmados; capturas e benchmark Compatibility executados na RX 580. Aprovação artística pendente. |
| RAP-WORLD-008 | Gerenciador de oito modos de câmera, interface imersiva/observador/pesquisador, atalhos, prevenção básica de colisão visual e capturas em [008](../rap-world-008-sistema-observacao-cameras.md). | Testes técnicos e renderizações standalone passaram; 10.009 instâncias/112 lotes e raposa única confirmados. Bench indicativo com sessões Godot adicionais; clique real do mouse não validado; revisão independente e aprovação artística pendentes. 009 não iniciada. |

## Componentes existentes

Backend: `brain/app/api`, `cognition`, `memory`, `perception`, `providers`, `simulation`, `experiments` e `live`. Godot: `godot/scenes`, `scripts`, `addons`, `assets`, `tests` e `tools`. Relatórios centrais estão listados em [INDEX](INDEX.md), [ARCHITECTURE](ARCHITECTURE.md) e [WORLD_3D](WORLD_3D.md).

## Versionamento observado nesta consolidação

O Git local mostrou `b82490c` (`feat(rap-011): add spatial memory and navigation`) e `b2dbdb5` (`first commit`). O working tree já estava bastante alterado, com arquivos modificados e muitos arquivos novos, incluindo documentação e cenas. Não atribua esses arquivos ao commit sem verificar o status Git. Nenhuma alteração preexistente foi limpa, revertida ou reformatada nesta tarefa.

## Prioridades registradas, sem iniciar

1. Confirmar com o operador os estados de aprovação visual e os baselines de cena indicados em [KNOWN_ISSUES](KNOWN_ISSUES.md).
2. Atualizar o estado documental da RAP-WORLD-006A/006A.1 de modo que preserve ambos os diagnósticos e a confirmação posterior do operador.
3. RAP-WORLD-007D.1, 007E e 008 concluídas tecnicamente sob solicitações explícitas; aguardar avaliação artística humana e completar validação de mouse. Não iniciar RAP-WORLD-009 sem autorização.
4. Planejar a integração gradual do manifesto 3D ao backend sem assumir física ou navegação 3D já existentes.

Não há prazo aprovado. RAP-WORLD-009 permanece fora de escopo até autorização explícita.
