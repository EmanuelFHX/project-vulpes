# RAP-007B.2A-FIX.2 — Segurança da execução supervisionada

## Modelo e fronteiras de confiança

O processo Python local e seu operador são a fronteira operacional. A conta do sistema obtida no terminal é registrada somente como rótulo de operador; ela não prova identidade humana. A evidência de consentimento é a confirmação digitada no TTY local, vinculada ao hash da operação. Isto atende ao modelo local de operador único, não protege contra administrador que altere o Python, o processo ou o sistema.

## Admissão de providers e chamadas externas

O modo mock supervisionado aceita apenas `ScriptedMockProvider`, que retorna textos/resultados e erros predefinidos e não recebe callbacks ou transporte. Providers arbitrários, subclasses, wrappers e adaptadores NVIDIA são rejeitados na construção do serviço mock. Os runners históricos E-001, E-002 e E-003 aceitam somente o mesmo provider de dados offline; seus entrypoints reais e o smoke test standalone permanecem bloqueados.

Chamadas feitas pelo adaptador NVIDIA de produção exigem uma capacidade de admissão contextual criada pelo `BudgetedAIProvider` após reserva persistente. O armazenamento verifica modo, autorização, sessão, operação, modelo, endpoint e proprietário em estado `running`. Reservas não são restituídas em erro. Não há fallback de provider.

## Autorização local

`SupervisedExecutionService.request_local_authorization()` exige stdin/stdout TTY e confirmação exata derivada do escopo. A concessão é opaca, vinculada à operação, sessão, limites, modelo e endpoint, e de uso único. Nenhuma rota HTTP de autorização foi adicionada. API key configurada não autoriza execução. A autorização persiste nos campos existentes; nenhuma migração foi necessária.

## Endpoint e credenciais

O transporte de produção aceita exclusivamente `https://integrate.api.nvidia.com/v1` (porta HTTPS padrão ou 443), sem userinfo, query ou fragmento. O cliente é criado somente após essa validação, usa `trust_env=False`, não segue redirecionamentos e não tenta retries. Testes usam `httpx.MockTransport` explícito; hosts `.test` são aceitos exclusivamente com esse transporte offline. Erros e logs não incluem chave nem corpo remoto.

## Limitações e validação

Mocks e capacidades Python não são uma sandbox contra código local arbitrário. O operador com privilégios para modificar arquivos/processo pode contornar estas garantias. A etapa não habilita por si só uso real; consentimento explícito no terminal é condição adicional à admissão e à reserva persistente. Nenhum teste deve usar rede externa; sentinelas e `MockTransport` são usados para respostas e erros. Testes, warnings e os limites de verificação devem ser registrados no relatório de entrega.

O Godot continua sendo visualizador somente de leitura. SQLite mantém o schema existente nesta etapa; a evolução formal de versões segue para FIX.3.

Validação executada em Python 3.14.6 com `brain/.venv`: compilação (`compileall`) e `pip check` aprovados; Ruff não estava disponível. Os testes focados passaram: 84 aprovados. Duas execuções completas independentes passaram com 182 testes cada, 0 falhas, 0 skips e 0 xfails; produziram 1.216 warnings cada, categorizados como `DeprecationWarning` de `pytest-asyncio` sobre `asyncio.get_event_loop_policy` e `asyncio.set_event_loop_policy`, com remoção indicada no Python 3.16. A permissão temporária de loopback foi usada para a infraestrutura asyncio local. Os testes do provider NVIDIA usaram `MockTransport`; não houve chamada real.

Uma revisão independente dos testes identificou que as fixtures antigas usavam providers customizados incompatíveis com a nova fronteira. Elas foram substituídas pelo provider scripted oficial mantendo os cenários de erro, cancelamento e concorrência. A revisão de persistência confirmou que a autorização pode usar os campos atuais, sem migração. Nenhuma revisão independente substitui a inspeção e execução do agente principal.
