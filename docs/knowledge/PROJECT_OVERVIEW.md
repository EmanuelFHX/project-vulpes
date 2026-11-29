# Project Vulpes — Visão geral

## Propósito

Project Vulpes é um projeto experimental de vida artificial: uma raposa virtual percebe um ambiente, escolhe ações, recebe resultados calculados pelo ambiente e acumula experiências. O projeto combina um backend de simulação e cognição em Python com uma representação visual em Godot.

## Objetivos

- Construir uma arquitetura cognitiva que possa ser investigada por ciclos, hipóteses e resultados observáveis.
- Separar percepção, decisão e autoridade ambiental para que o agente não invente o estado do mundo nem execute ações inválidas.
- Estudar necessidades, objetivos, memória, aprendizagem e adaptação por meio de experimentos delimitados.
- Construir um mundo 3D Low Poly que o operador deseja aprender a compor pessoalmente, com integração gradual ao backend.

## Princípios

1. **O ambiente é autoridade:** valida ações e calcula consequências.
2. **Percepção é limitada:** o contexto do agente não recebe propriedades ainda não descobertas.
3. **Evidência antes de conclusão:** hipóteses, comportamento e métricas são descritos sem extrapolar causalidade.
4. **Separação entre visual e simulação:** uma cena, marcador ou animação não prova física, colisão, navegação ou cognição.
5. **Experimentos são delimitados:** chamadas reais exigem autorização específica; limites e dados históricos são preservados.
6. **Participação do operador importa:** para o cenário 3D, o operador pediu orientação para construir o mundo pessoalmente.

## Limites conceituais

O projeto não demonstra consciência, sentimentos, vida biológica, aprendizagem autônoma geral ou personalidade humana validada. Termos como “memória”, “motivação” e “perfil comportamental” nomeiam mecanismos de engenharia implementados e avaliados em cenários específicos.

## Escopo documentado

Há backend Python/FastAPI, simulação e contratos estruturados, memória SQLite, integração mock/real supervisionada, replay e visualização WebSocket no Godot, além de autoria de mundo 3D e importação visual da raposa. O [estado](PROJECT_STATE.md) registra o que está documentado e as lacunas de validação.

Fontes: [RAP-005](../rap-005-cognitive-cycle.md), [RAP-010](../rap-010-experience-based-learning.md), [RAP-013](../rap-013-mundo-3d.md) e conversas `6b059d4c-a4d0-83e8-b295-97210a077bfc` / `6b086274-77d8-83e9-a523-24bb3d44388c` (ver [SOURCE_INDEX](SOURCE_INDEX.md)).
