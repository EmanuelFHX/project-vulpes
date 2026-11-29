# Project Vulpes — instruções para agentes

Leia [docs/knowledge/INDEX.md](docs/knowledge/INDEX.md) e os documentos aplicáveis antes de trabalhar. Confirme o estado real do código, cenas e `git status`; preserve toda alteração preexistente no working tree.

## Regras do projeto

- O backend é autoridade sobre percepção, ações, estado e resultados. Godot viewer/replay não inicia ciclos; representação visual não implica física, colisão ou navegação.
- Trate planos como planos: não avance para outra RAP ou experimento sem solicitação/autorização do operador.
- Não invente evidências. Separe implementado, validado tecnicamente, aprovado pelo operador, planejado, hipótese, superado e indeterminado.
- Preserve bancos e resultados experimentais históricos. Não reutilize banco de produção/histórico para testes.
- Provider real/NVIDIA fica bloqueado sem autorização explícita, atual e específica para a operação. Chaves configuradas e autorizações antigas não bastam. Nunca registre credenciais.
- Validação técnica não equivale a aprovação artística. Não declare aprovação visual sem confirmação humana quando ela for exigida.
- Antes de editar, leia callers/contratos e preserve salvaguardas. Não faça limpeza/reversão de alterações alheias.
- Use `desenvolvedor` para implementação sob escopo explícito e `testador` para revisão independente quando disponíveis. Relate indisponibilidade ou resposta fora de escopo; não declare revisão que não ocorreu.
- Após tarefas, registre decisões, evidências, validação, limitações e próxima etapa autorizada na documentação aplicável. Não duplique relatórios extensos.
- Siga `%USERPROFILE%\.codex\RTK.md`: prefixe comandos de shell com `rtk`.

Consulte [SECURITY](docs/knowledge/SECURITY.md), [VALIDATION](docs/knowledge/VALIDATION.md) e [KNOWN_ISSUES](docs/knowledge/KNOWN_ISSUES.md) conforme a tarefa.
