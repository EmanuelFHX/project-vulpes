# Segurança e execução supervisionada

## Regra operacional

O provider real deve permanecer bloqueado por padrão. Uma credencial configurada, autorização histórica ou aprovação deste documento **não autoriza uma nova chamada**. Cada execução real requer autorização explícita e contextual do operador, orçamento próprio e escopo delimitado.

## Fronteiras e controles documentados

- O modo mock deve aceitar provider offline controlado; um provider arbitrário não se torna seguro apenas por declarar `is_mock=True`.
- Provider NVIDIA exige admissão contextual e reserva persistente antes do transporte.
- Autorização local está vinculada à operação/sessão, modelo, endpoint e limites, com confirmação digitada pelo operador em terminal interativo.
- Endpoint documentado é `https://integrate.api.nvidia.com/v1`; redirects e retries ficam desativados conforme o relatório FIX.2.
- Orçamento, tentativas, owner e status são persistidos. Tentativas potencialmente enviadas não são reembolsadas.
- Estado `running` após interrupção abrupta não deve ser retomado/repetido automaticamente; requer recuperação manual. Ações e inferências não devem ser replayed por falha de persistência ambígua.
- Testes do provider usam transports simulados; uma guarda processual de rede não equivale a isolamento de rede do sistema operacional.

Detalhes: [RAP-007B.2A preparação](../rap-007b2a-supervised-execution.md), [FIX.2](../rap-007b2a-fix2-security.md), [relatório final](../rap-007b2a-final.md).

## Cronologia dos vereditos — não fundir

| Etapa | Veredito registrado | Motivo/escopo |
|---|---|---|
| Auditoria inicial RAP-AUD | **NÃO APTO** | `is_mock` podia ser declarado por provider arbitrário; `authorized_by` era texto sem autenticação do operador; testes de persistência/API e Godot não tinham validação suficiente. |
| FIX.1 | **APTO para infraestrutura de testes** | Diagnóstico atribuiu bloqueios ao sandbox/socketpair no Windows; não provou incompatibilidade de Python nem resolveu achados de segurança. |
| FIX.2 | **APTO COM RESSALVAS** no relatório da etapa | Provider mock controlado, admissão real contextual e ajustes de endpoint/autorização; revisão independente e isolamento de rede processual permaneceram como ressalvas. |
| Relatório consolidado RAP-007B.2A | **APTO COM RESSALVAS NÃO IMPEDITIVAS** | Backend, segurança, persistência e regressão registrados como aprovados; validação visual Godot pendente. Achados RAP-AUD-01–04 são marcados resolvidos nesse relatório. |

Os registros de teste também variam por etapa: a conversa contém um resultado anterior de 169 testes; FIX.2 registra 182 em duas execuções; o relatório consolidado registra duas execuções de 187. São contagens em momentos/configurações distintas. Não escolha uma como “a correta” sem comparar os escopos e fontes. A contagem não foi reproduzida nesta tarefa.

## Limitações e continuidade

O relatório final ressalva que a guarda de rede da suíte é processual, Ruff não estava disponível e a validação visual não foi repetida por falta do executável Godot naquela execução. Segurança futura deve verificar o código atual e manter a condição de bloqueio por padrão. Nenhum experimento antigo deve ser repetido para “confirmar” resultado sem nova autorização.
