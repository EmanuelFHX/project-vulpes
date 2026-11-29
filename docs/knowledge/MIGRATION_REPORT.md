# Relatório de migração da base de conhecimento

**Data:** 2026-11-29

## Objetivo

Registrar como a base permanente de conhecimento do Project Vulpes foi preparada para que a continuidade dependa dos arquivos do repositório, e não de contexto de sessão.

## Entregas

- `docs/knowledge/` contém o índice, visão geral, estado, arquitetura, cognição, experimentos, segurança, mundo 3D, decisões, cronologia, roadmap, problemas conhecidos, validação e índice de fontes.
- `AGENTS.md` registra as fronteiras arquiteturais e as salvaguardas operacionais aplicáveis a agentes.
- Relatórios técnicos existentes permanecem como evidência detalhada; a base de conhecimento os resume e referencia.

## Critérios de evidência

O estado descrito deve ser conferido contra código, testes, cenas e Git. Relatórios históricos não substituem validação atual. Implementação, validação técnica, aprovação do operador, planejamento, hipótese, superação e indeterminação são estados distintos.

## Limitações registradas

- Alguns resultados e métricas são históricos e não foram reproduzidos ao criar a base.
- Há divergências entre relatórios de etapas distintas; elas permanecem separadas e devem ser resolvidas pela fonte aplicável, não por inferência.
- O estado real do working tree deve ser consultado antes de qualquer tarefa; documentação, por si só, não prova que arquivos foram versionados ou que o runtime atual os validou.

## Continuidade

Leia `INDEX.md` na ordem indicada e consulte os relatórios técnicos referenciados conforme a tarefa. Não use históricos de sessão como fonte necessária para compreender ou executar o projeto.
