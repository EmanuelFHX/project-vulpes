# Cognição e aprendizagem

## Ciclo cognitivo

O backend produz percepção limitada, memórias selecionadas, objetivo e ações disponíveis. O provider propõe uma ação e, opcionalmente, hipótese; o orquestrador valida a resposta e o ambiente decide o resultado. O modelo não altera diretamente estado, fisiologia ou banco. Uma justificativa textual não é acesso ao raciocínio interno do modelo.

## Necessidades e objetivos

- RAP-008 adiciona necessidades biológicas determinísticas e ações correspondentes; taxas são parâmetros da simulação, não medidas biológicas validadas.
- RAP-009 separa motivação calculada, seleção de objetivo e autoridade ambiental. Objetivos internos orientam contexto, mas não bypassam validação de ação.
- O ambiente continua responsável por elegibilidade, precondições, execução e resultado.

Fontes: [RAP-008](../rap-008-biological-needs.md), [RAP-009](../rap-009-motivation-and-internal-goals.md), [RAP-005](../rap-005-cognitive-cycle.md).

## Sistemas de memória

| Tipo | Função documentada | Cuidado de interpretação |
|---|---|---|
| Episódica | Registra ações, resultados e experiências contextualizadas. | Registro não prova que o modelo causalmente usou a memória. |
| Semântica | Representa conhecimento sobre relações/propriedades apoiadas por evidência. | Confiança ordinal é um indicador de engenharia, não probabilidade calibrada. |
| Procedural | Resume padrões de ação/resultado úteis para contexto. | Não implica habilidade geral ou aprendizagem autônoma. |
| Espacial | Guarda lugares e observações para orientar exploração. | Posição lembrada pode ficar desatualizada; navegação é baseada em pontos/waypoints, não pathfinding 3D geral. |

SQLite fornece continuidade por escopo de agente/sessão/experimento conforme os relatórios. Fontes: [RAP-004](../rap-004-persistent-memory.md), [RAP-010](../rap-010-experience-based-learning.md), [RAP-011](../rap-011-spatial-memory-and-navigation.md).

## Aprendizagem e perfil comportamental

RAP-010 deriva memórias de ações e consequências confirmadas. RAP-012 documenta cinco características experimentais (curiosidade, cautela, persistência, familiaridade e flexibilidade), baseline 50, alteração de um ponto após duas evidências concordantes, faixa 35–65, sem aleatoriedade ou decaimento. Atualizações e evidências são persistidas de forma atômica e a continuidade entre sessões exige identificador explícito.

O perfil informa contexto; não escolhe ações nem altera prioridades motivacionais. Os valores são parâmetros de engenharia, não psicologia validada, personalidade humana ou ajuste dos pesos do modelo. Fonte: [RAP-012](../rap-012-personality-and-behavioral-adaptation.md).

## Contratos e limites

Schemas estruturados rejeitam campos inesperados; percepção oculta, hipóteses pendentes e resultados ambientais têm estados distintos. Ações rejeitadas não são experiência de sucesso. Experimentos roteirizados/mock provam apenas o comportamento coberto por seus cenários; justificativas e correlações não provam causalidade, consciência ou sentimento.

Fontes: [contratos](../../brain/app/schemas/contracts.py), [RAP-003](../rap-003-perception-actions.md), [RAP-006.2](../rap-006.2-available-actions.md), [EXPERIMENTS](EXPERIMENTS.md).
