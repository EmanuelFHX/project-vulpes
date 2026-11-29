# Estado do projeto

**Atualizado:** 2026-11-29. Este arquivo é uma fotografia documental, não uma confirmação de runtime. Confirme arquivos, Git e processos antes de executar qualquer etapa.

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
| RAP-WORLD-007B | Uma conversa propõe `AnimationTree` e máquina de estados como próxima etapa. | É planejamento registrado, não autorização para iniciar trabalho. |

## Componentes existentes

Backend: `brain/app/api`, `cognition`, `memory`, `perception`, `providers`, `simulation`, `experiments` e `live`. Godot: `godot/scenes`, `scripts`, `addons`, `assets`, `tests` e `tools`. Relatórios centrais estão listados em [INDEX](INDEX.md), [ARCHITECTURE](ARCHITECTURE.md) e [WORLD_3D](WORLD_3D.md).

## Versionamento observado nesta consolidação

O Git local mostrou `b82490c` (`feat(rap-011): add spatial memory and navigation`) e `b2dbdb5` (`first commit`). O working tree já estava bastante alterado, com arquivos modificados e muitos arquivos novos, incluindo documentação e cenas. Não atribua esses arquivos ao commit sem verificar o status Git. Nenhuma alteração preexistente foi limpa, revertida ou reformatada nesta tarefa.

## Prioridades registradas, sem iniciar

1. Confirmar com o operador os estados de aprovação visual e os baselines de cena indicados em [KNOWN_ISSUES](KNOWN_ISSUES.md).
2. Atualizar o estado documental da RAP-WORLD-006A/006A.1 de modo que preserve ambos os diagnósticos e a confirmação posterior do operador.
3. Avaliar a RAP-WORLD-007B (`AnimationTree`/máquina de estados) apenas mediante autorização explícita.
4. Planejar a integração gradual do manifesto 3D ao backend sem assumir física ou navegação 3D já existentes.

Não há prazo aprovado nem tarefa de desenvolvimento iniciada por este estado.
