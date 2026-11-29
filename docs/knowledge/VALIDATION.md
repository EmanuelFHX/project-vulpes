# Validação e critérios de aprovação

## Classes de evidência

1. **Relatada:** alguém descreveu que implementou ou executou algo.
2. **Implementada observavelmente:** código/cena atual contém o componente; verificar o checkout real.
3. **Validada tecnicamente:** teste, auditoria ou execução verificou comportamento e escopo definidos.
4. **Validada experimentalmente:** protocolo e dados sustentam resultado limitado ao cenário executado.
5. **Aprovada pelo operador:** confirmação explícita para o resultado/scope visual ou operacional correspondente.
6. **Planejada/hipótese/indeterminada:** não apresentar como entrega ou fato.

Uma classe não implica a próxima. Teste headless não é aprovação visual; captura visual não prova regra cognitiva; correlação em poucos ciclos não prova causalidade.

## Desenvolvimento

- Comece verificando `git status`, documentação aplicável, callers/contratos e estado dos arquivos. Preserve todo estado local preexistente.
- Use testes existentes pertinentes quando a tarefa pedir verificação; não substitua inspeção visual por contagem de nós/transforms.
- Para mudanças de schema/memória, verifique migração, bancos descartáveis e preservação de históricos; não aponte testes a bancos históricos.
- Para integração Python/Godot, valide contrato, sequência/snapshot e reconexão no escopo necessário. Viewer não deve iniciar ciclos implicitamente.
- Para provider real, siga [SECURITY](SECURITY.md); execução mock e presença de API key não autorizam tráfego real.

## Validação experimental

Defina hipótese, baseline, cenário, limite de ciclos/chamadas, métrica e condição de parada antes da execução. Preserve orçamento e banco; registre falhas e tentativas, não só sucessos. Relate tokens/latência apenas se fornecidos. Experimento real precisa de autorização explícita para aquela execução.

## Validação visual e aprovação humana

Use cenas/câmeras e condições comparáveis. Examine as capturas e a execução no renderer de destino; registre hardware, resolução, renderer e horário/cena quando medir FPS. Não declare aprovação artística sem confirmação do operador. Preserve autoria, transforms, assets e composição quando forem restrições da tarefa.

## Subagentes e revisão

- **Desenvolvedor:** análise/implementação sob escopo de propriedade explícito; verifica código e referências, sem sobrescrever trabalho alheio.
- **Testador:** revisão independente de cobertura, regressões, segurança, rastreabilidade e alegações; deve citar evidências e declarar o que não executou.
- Se algum perfil estiver indisponível ou responder fora do escopo, registre a ocorrência; não chame isso de revisão independente concluída.

## Critérios de parada

Pare antes de chamadas reais sem autorização, antes de expandir escopo RAP sem instrução, diante de banco/artefato ambíguo que possa ser sobrescrito e quando validação necessária dependa do operador. Registre o que foi observado, pendências e evidência faltante.

Esta RAP-MIG-002 consultou arquivos e históricos; não executou testes, experimento, runtime Godot ou provider real.
