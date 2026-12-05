# Diagnóstico da primeira operação real — 2026-12-02

## Estado e segurança

Análise somente leitura da operação `025eefaaf0b64bf886ee72c3bd86de05`, sessão `2f288330db254ae1aef7b54b2a6e9e20`, ambiente `rap-world-001-geography-v2-ecosystem-v1-physiology-v2`. O banco original foi preservado; a inspeção detalhada utilizou `artifacts/project-vulpes/diagnostics/025eefaaf0b64bf886ee72c3bd86de05-original-copy.sqlite3`. Não houve transporte externo, nova inferência ou alteração retroativa do ledger.

## Evidência por tentativa

| # | Ciclo | Transporte/finish | Entrada/saída/total | Resposta registrada | Resultado cognitivo |
|---|---|---|---:|---|---|
| 1 | `4d88f1c2-24fe-40b5-8e10-f77d880d7354` | sucesso / `stop` | 1801 / 287 / 2088 | 1026 caracteres; texto bruto não persistido | `invalid_response`; código e detalhe ausentes no registro histórico |
| 2 | `2c1f6dd7-3410-4ce9-bf2b-5df7706e8638` | sucesso / `stop` | 1900 / 374 / 2274 | 1367 caracteres; texto bruto não persistido | `invalid_response`; código e detalhe ausentes no registro histórico |
| 3 | `9e4a8cb8-bb25-45c2-a746-1d5b72c4aa00` | sucesso / `stop` | 1997 / 302 / 2299 | 1135 caracteres | `observe` rejeitado: `parameters.target.heading_degrees` foi enviado no lugar de `parameters.heading_degrees` |
| 4 | `66e313a5-6baf-44e4-9de6-fe2d0a3d37bc` | sucesso / `stop` | 2221 / 204 / 2425 | 791 caracteres | mesmo campo inválido; a justificativa mencionou a rejeição anterior, mas repetiu o formato inválido |
| 5 | `9c6e3522-396c-4fa0-a2f2-9d00ae414ba5` | sucesso / `stop` | 2583 / 351 / 2934 | 1294 caracteres | mesmo campo inválido novamente |

Não há `finish_reason=length`: as cinco respostas terminaram com `stop`, e suas saídas ficaram abaixo do limite autorizado de 384 tokens. Portanto, truncamento por limite não explica as tentativas observáveis. Reasoning content/tokens, corpo bruto, prompt de sistema e contexto completo não foram persistidos; não é possível reconstruí-los. Os campos `validation_error_type` das duas primeiras tentativas também estão vazios. Não se atribui causa específica a essas duas respostas.

Nas tentativas 3–5, o schema de ação individual permite scan com `{"kind":"observe","parameters":{"heading_degrees":0}}`; o modelo aninhou o heading em `target`, incompatível com `ObserveParameters`. O prompt antigo não mostrou esse formato correto de forma inequívoca. O runtime aceitou a resposta estratégica externa, mas a validação de parâmetros do mundo a rejeitou. Não foram fabricadas ações substitutas.

O contrato estratégico aceita `objective`, `action` e `operational_rationale`; `hypothesis` e `plan` são opcionais. Um plano, quando fornecido, é revalidado pelo backend. O formato da saída do provider tolera tanto a decisão JSON direta como o envelope histórico `final_response`.

## Efeito na existência

O checkpoint original permanece na posição de spawn `(0, 0)`, heading `0°`, tick `0`, revisão `0`. Relógio: dia virtual 1, 08:00, tempo acumulado `0`. Fisiologia v2: saúde 100, energia 100, fome 20, sede 25, sequência biológica 0. Não há eventos de ação, avanços temporais, descobertas, locais conhecidos, aprendizado ou ajustes comportamentais. As duas memórias registradas são hipóteses pendentes duplicadas sobre uma varredura frontal; não são descobertas confirmadas. O plano exploratório ficou `interrupted`, com zero etapas executadas. As quantidades dos recursos continuam no estado inicial.

O ledger da operação está `failed`, com 5 chamadas e 5 slots reservados. As cinco linhas históricas ainda dizem `outcome=succeeded`, embora três respostas tenham sido rejeitadas semanticamente. Isso é uma classificação histórica incorreta do ledger; foi mantida intacta para cumprir a preservação de registros. As reservas e os tokens não foram reembolsados.

`Ciclo E-001 encerrado sem ação ...` era texto literal de log compartilhado no orquestrador. Os registros dos cinco ciclos têm `experiment_id=null`; não há associação da existência com E-001. O log foi generalizado para “Ciclo cognitivo…”, sem reclassificar os registros antigos.

## Correções futuras (não retroativas)

- O prompt estratégico agora especifica o formato direto do scan de `observe` e instrui usar exatamente campos de `available_actions`; plano e hipótese podem ser omitidos.
- Respostas com `finish_reason=length`, texto vazio, JSON malformado, objeto de topo incompatível, campos obrigatórios ausentes, envelope incompatível e parâmetros de ação inválidos recebem categorias sanitizadas distintas. Conteúdo e raciocínio bruto não são incluídos no diagnóstico.
- Respostas semanticamente inválidas passam a ser marcadas como `invalid_response` no ledger da operação corrente, preservando o número de chamadas, reservas e tokens.
- O padrão de saída do NIM passou de 384 para 768 tokens, configurável por `NVIDIA_MAX_TOKENS`. Esse teto apenas permite respostas maiores; não aumenta o total do orçamento real aprovado. Operações futuras continuam vinculadas aos limites registrados e exigem autorização pessoal nova.
- A contagem de cinco falhas é isolada por operação real autorizada. Uma operação nova, com novo ID e nova autorização, não herda a sequência da operação encerrada. O limite de cinco falhas dentro da operação permanece ativo. O histórico anterior continua consultável e inalterado.

## Validação

Baseline focada antes das alterações: 44 testes aprovados. Após as correções, a suíte completa executada de `brain/` passou: **479 testes aprovados**, com 2.522 avisos preexistentes/deprecations. `compileall`, `pip check` e `git diff --check` também passaram. Os testes novos usam transporte simulado e SQLite descartável, sem acesso externo. Nenhuma chamada real à NVIDIA foi feita nesta correção.

Revisão independente estática: **aprovada com ressalva**, sem defeito funcional concreto. O revisor confirmou cobertura de cinco respostas inválidas na mesma operação e, separadamente, que uma operação nova não herda falhas antigas da sessão. Falta um teste integrado único que encerre uma operação real por cinco falhas e em seguida inicie outra na mesma sessão; o isolamento atual foi inspecionado estaticamente, não demonstrado por esse encadeamento. O revisor não executou a suíte.

## Próxima execução

A operação encerrada não pode ser reutilizada. Para recuperar a existência, reabrir o mesmo banco/sessão com `resume_session=True`/comando de retomada documentado, preparar **um novo** ID de operação, rever os limites com o operador e aguardar autorização TTY pessoal. Recuperar a existência não autoriza o provider real por si só.
