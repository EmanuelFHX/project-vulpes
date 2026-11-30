# Project Vulpes — Base de conhecimento

Esta pasta é a entrada estável para pessoas e agentes que trabalham no Project Vulpes. Use os relatórios técnicos referenciados como evidência detalhada; esta base resume contexto, estado, decisões e limites.

## Ordem de leitura

1. [PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md) — propósito, princípios e limites.
2. [PROJECT_STATE.md](PROJECT_STATE.md) — estado documentado, pendências e versionamento.
3. [ARCHITECTURE.md](ARCHITECTURE.md) e [COGNITION.md](COGNITION.md) — fronteiras e comportamento do sistema.
4. A especialidade da tarefa: [SECURITY.md](SECURITY.md), [EXPERIMENTS.md](EXPERIMENTS.md) ou [WORLD_3D.md](WORLD_3D.md).
5. [DECISIONS.md](DECISIONS.md), [TIMELINE.md](TIMELINE.md), [ROADMAP.md](ROADMAP.md) e [KNOWN_ISSUES.md](KNOWN_ISSUES.md).
6. [VALIDATION.md](VALIDATION.md), [SOURCE_INDEX.md](SOURCE_INDEX.md) e [MIGRATION_REPORT.md](MIGRATION_REPORT.md) para evidências, cobertura e limitações.

## Documentos obrigatórios por tipo de tarefa

- Backend, contratos ou integração: `ARCHITECTURE.md`, `COGNITION.md`, `PROJECT_STATE.md`.
- Provider real, memória persistente ou execução experimental: `SECURITY.md`, `EXPERIMENTS.md`, `VALIDATION.md`.
- Godot, assets, cenas ou direção visual: `WORLD_3D.md`, `KNOWN_ISSUES.md`, `DECISIONS.md`.
- Continuação de etapa: também leia `ROADMAP.md` e confirme o estado real dos arquivos antes de agir.

## Relatórios de referência

- Cognitivo: [RAP-003](../rap-003-perception-actions.md), [RAP-004](../rap-004-persistent-memory.md), [RAP-005](../rap-005-cognitive-cycle.md), [RAP-006](../rap-006-lab.md), [RAP-006.2](../rap-006.2-available-actions.md), [RAP-007B.2A final](../rap-007b2a-final.md), [RAP-007B.2A FIX.2](../rap-007b2a-fix2-security.md), [RAP-007B.2B](../rap-007b2b-supervised-cognitive-execution.md), [RAP-007B.2C / E-004](../rap-007b2c-e004-real-experiment.md), [RAP-008](../rap-008-biological-needs.md), [RAP-009](../rap-009-motivation-and-internal-goals.md), [RAP-010](../rap-010-experience-based-learning.md), [RAP-011](../rap-011-spatial-memory-and-navigation.md), [RAP-012](../rap-012-personality-and-behavioral-adaptation.md), [RAP-013](../rap-013-mundo-3d.md).
- Experimentos: [E-001](../experiments/E-001.md), [E-002](../experiments/E-002.md), [E-003 Fase A](../experiments/E-003-phase-A.md), [E-003 Fase B](../experiments/E-003-phase-B.md), [E-005](../e005-motivated-behavior-experiment.md), [E-006](../e006-learning-and-spatial-memory-experiment.md). E-004 está documentado no relatório RAP-007B.2C.
- Mundo: relatórios [RAP-WORLD-001–008](WORLD_3D.md#relatórios-de-referência), incluindo [007B](../rap-world-007b-animationtree.md), [007C](../rap-world-007c-movimentacao-visual.md), [007D](../rap-world-007d-refinamento-corporal-ambiental.md), [007D.1](../rap-world-007d1-consolidacao-escala-ambiental.md), [007E](../rap-world-007e-integracao-visual-definitiva.md) e [008](../rap-world-008-sistema-observacao-cameras.md).

## Regras de leitura

Classifique cada afirmação como planejada, implementada, validada, aprovada pelo operador, parcial, hipótese, superada ou indeterminada. Um relato de implementação não prova o estado atual do código; validação técnica não equivale a aprovação humana. Datas, escopo e fontes devem acompanhar decisões importantes.
