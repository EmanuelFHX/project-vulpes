# Arquitetura

## Visão geral

```text
Provider (mock ou real admitido)
              ↓ resposta estruturada
API / CognitiveOrchestrator → validação do contrato e da ação
              ↓ ação proposta
SimulationWorld → valida precondições, calcula resultado e estado
              ↓ eventos, memórias e snapshots
SQLite / relatórios / WebSocket → replay ou viewer Godot
```

O desenho resume a fronteira lógica documentada. O viewer Godot não é a autoridade do ciclo; a conexão visual não inicia execução.

## Backend Python/FastAPI

- `brain/app/api`: saúde, ciclo manual, ciclos limitados e rotas de experimentos.
- `brain/app/cognition`: modelos de ação/hipótese, decisão, motivação, objetivos e orquestração.
- `brain/app/simulation`: mundo, limites, percepção biológica e ações ambientais.
- `brain/app/schemas`: contratos estruturados de observação e ação.
- `brain/app/memory`: registros, classificação, derivação de observações, persistência e migrações.
- `brain/app/providers`: interface, provider mock, NIM e admission/budget wrappers.
- `brain/app/experiments` e `brain/app/live`: runners, sessões, eventos e hub.

Confirme os módulos presentes no checkout; os nomes acima refletem a arquitetura e o mapa do código consultado, não garantem que cada arquivo esteja commitado.

## Fluxo e autoridade

1. O ambiente monta percepção limitada e ações disponíveis.
2. O orquestrador combina contexto, objetivo e memórias elegíveis.
3. O provider retorna uma proposta estruturada.
4. O backend valida schema, disponibilidade, alvo e precondições.
5. O mundo aceita/rejeita e calcula o efeito.
6. Ciclo, eventos e memória são persistidos conforme o fluxo aplicável.

O snapshot interno é para auditoria/diagnóstico; não deve substituir a percepção do agente. Ações rejeitadas não devem alterar o mundo. Consulte [RAP-003](../rap-003-perception-actions.md), [RAP-005](../rap-005-cognitive-cycle.md) e [RAP-006.2](../rap-006.2-available-actions.md).

## Persistência

SQLite mantém ciclos, memórias, experimentos, reservas e metadados conforme versão de schema. Relatórios descrevem migrações aditivas, escopos e integridade. A intenção/reserva deve preceder chamadas com efeito externo; transições ambíguas bloqueiam repetição automática e exigem recuperação explícita. Ver [RAP-004](../rap-004-persistent-memory.md), [RAP-006](../rap-006-lab.md) e [SECURITY](SECURITY.md).

## NVIDIA NIM e providers

O provider real é distinto do mock, bloqueado por padrão e sujeito a admission, autorização local e orçamento persistente. Presença de credencial não é autorização. Não reutilize autorizações nem limites de experimentos anteriores. Detalhes e veredictos em [SECURITY](SECURITY.md).

## Godot e interfaces

- O replay lê registros existentes e não executa ações cognitivas.
- O viewer ao vivo consome snapshots/eventos versionados via WebSocket; o backend permanece autoridade.
- A autoria 3D exporta dados explícitos por manifesto para a simulação backend, cuja representação espacial documentada é 2D. Godot X/Z mapeia para o plano backend X/Y; Godot Y é elevação.
- Cenas visuais, marcadores e animações não implementam por si só colisão, navegação, física ou regra cognitiva.

Referências: [RAP-007A replay](../rap-007a-godot-replay.md), [RAP-007B.1 WebSocket](../rap-007b1-live-websocket.md), [RAP-013](../rap-013-mundo-3d.md), [WORLD_3D](WORLD_3D.md).
