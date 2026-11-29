# Registro de experimentos

Esta tabela é um sumário de relatórios; não reanalisa bancos nem transforma observação em causalidade. Os números são os registrados nos documentos, não revalidados nesta consolidação. Os limites/autorização de cada sessão pertencem ao experimento histórico e não autorizam chamadas atuais.

| Experimento | Pergunta/método e resultado registrado | Limites importantes | Fonte |
|---|---|---|---|
| E-001 | Primeiro experimento real; **nenhuma hipótese foi registrada**. Uma resposta inválida, nenhuma ação ambiental executada; 698 tokens, 6,309 s. | `finish_reason` não foi persistido; truncamento é possibilidade, não fato confirmado. | [E-001](../experiments/E-001.md) |
| E-002 | Hipótese: pedra poderia conter minerais úteis ou servir de apoio estável. Uma inspeção a 3 m foi rejeitada por alcance; 844 tokens, 5,336 s. | Hipótese permaneceu `pending`, sem evento de evidência; tentativas restantes não foram usadas. | [E-002](../experiments/E-002.md) |
| E-003 Fase A | Valida, com mock determinístico, o encadeamento percepção → disponibilidade → decisão → execução → memória, incluindo hipóteses e rejeições. | Não avalia Nemotron nem comportamento espontâneo. | [Fase A](../experiments/E-003-phase-A.md) |
| E-003 Fase B | Explora planejamento e continuidade cognitiva em três ciclos reais; aproximar, inspecionar, observar; 6.342 tokens e 18,18 s. | A sessão começou sem memória anterior; hipóteses permaneceram pendentes. Três ciclos não provam aprendizagem generalizável. | [Fase B](../experiments/E-003-phase-B.md) |
| E-004 | Exploração cognitiva real integrada, três ciclos e três ações aceitas; 6.089 tokens, média 4,274 s. | Um cenário/sessão; não demonstra comportamento geral. | [RAP-007B.2C / E-004](../rap-007b2c-e004-real-experiment.md) |
| E-005 | Avalia uso de fisiologia, motivações, objetivo e resultados anteriores numa operação supervisionada; três ciclos aceitos; 11.665 tokens, média 11,003 s. | E-004 e E-005 diferem em contexto e cenário; comparação não isola causalmente a motivação. | [E-005](../e005-motivated-behavior-experiment.md) |
| E-006 | Aquisição de memória roteirizada/mock seguida de sessão real vinculada para observar uso de memória; aproximação à água lembrada e duas ações `drink`; 13.418 tokens, média 9,314 s. | Sem controle equivalente, não atribuir causalidade à memória. Compatibilidade não prova autonomia/aprendizagem geral. Sem captura dos ciclos reais. | [E-006](../e006-learning-and-spatial-memory-experiment.md) |

## Controles comuns documentados

Os experimentos reais descrevem escopo finito, orçamento persistente, `max_tokens=384`, streaming desligado e retries zero nas etapas recentes. Chamadas são reservadas antes de transporte; tentativas potencialmente enviadas não são reembolsadas. E-003 Fase A é mock. Leia [SECURITY](SECURITY.md) para o fluxo de autorização e [VALIDATION](VALIDATION.md) para distinguir execução, teste e evidência.

## Integridade e interpretação

- Relatórios identificam bancos exclusivos, checks de integridade e/ou hashes para separar experimentos de bases históricas. Não abra nem altere esses bancos para reproduzir esta síntese.
- Tokens e latências dependem dos campos reportados pelo provider; campos ausentes continuam ausentes.
- Observações comportamentais descrevem uma sessão e cenário específicos. Não afirmam intenção subjetiva, acesso ao raciocínio interno ou causalidade não isolada.
- Consultar a fonte antes de reutilizar qualquer métrica, configuração ou conclusão.
