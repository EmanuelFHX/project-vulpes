# Registro de decisões

Status usa: **vigente** (orienta o trabalho conforme fonte), **histórica** (decisão de uma etapa), **substituída**, **planejada** ou **indeterminada**. Datas indicam a janela recuperável; não foram inferidas quando ausentes.

| ID | Data/fonte | Decisão e justificativa documentada | Status |
|---|---|---|---|
| DEC-001 | RAP-003–006 | Ambiente/backend valida ações, calcula consequências e controla estado; o agente recebe percepção filtrada e ações disponíveis. Evita que resposta do modelo seja autoridade do mundo. | Vigente; verificar implementação atual. |
| DEC-002 | Conversa ChatGPT `6b059d4c-a4d0-83e8-b295-97210a077bfc`, 26 nov. 2026 | Separar chats/responsabilidades: um para arquitetura/cognição/backend e outro para design/construção 3D. O backend mantém autoridade sobre regras da simulação. | Histórico; estrutura organizacional, não dependência técnica. |
| DEC-003 | Mesma conversa; decisão explícita do operador | O cenário é 3D, e o operador quer construí-lo pessoalmente com orientação. A proposta anterior 2D foi corrigida pelo operador. | Vigente como preferência de produto; não implica aprovação de cada cena. |
| DEC-004 | RAP-007A/RAP-007B.1 | Godot visualiza replay/eventos; backend continua autoridade. Conexão do viewer não inicia ciclos. | Vigente conforme relatórios. |
| DEC-005 | RAP-013 | Autoria 3D exporta manifesto explícito para backend ainda 2D; X/Z → plano X/Y, Y → elevação. | Implementado no fluxo descrito; não é simulação 3D contínua. |
| DEC-006 | RAP-WORLD-004D | Manter cena de autoria e bake MultiMesh como cenas separadas para otimização sem redistribuir a composição manual. | Histórico de implementação; auditar arquivos antes de novo bake. |
| DEC-007 | RAP-WORLD-006A, operador | Preservar composição/vegetação e investigar visualmente sem mascarar defeitos com albedo/emissão nem remover plantas. | Requisito histórico explícito da etapa. |
| DEC-008 | RAP-WORLD-006A.1 | Elevar LOD de lotes específicos e corrigir cálculo AABB após reprodução isolada da diferença MultiMesh. | Correção reportada/validada tecnicamente; aprovação posterior do operador registrada como “árvores corrigidas”. |
| DEC-009 | RAP-WORLD-005D | Caverna visual não será tratada como túnel navegável sem evidência de passagem; não inferir colisão/escavação dos marcadores. | Vigente; limite funcional. |
| DEC-010 | Conversa `01a21dc8-7755-77c2-ada9-90478b03568b`, 28 nov. 2026 | Implementar o GLB de caverna fornecido pelo operador, preservando cena de autoria e estruturas não relacionadas. | Pedido explícito; validação final em runtime ficou limitada. |
| DEC-011 | RAP-WORLD-007A | Reutilizar o modelo/esqueleto/animações existentes e corrigir intervalo de exportação Blender; não assumir clipes inexistentes como equivalentes a ações desejadas. | Importação técnica reportada; aprovação visual e integração pendentes. |
| DEC-012 | RAP-007B.2A e docs de segurança | Bloqueio padrão para provider real; autorização contextual e orçamento próprio; nenhuma autorização histórica vale para nova execução. | Vigente, sujeito a verificar código. |
| DEC-013 | Conversa ChatGPT `6b086274-77d8-83e9-a523-24bb3d44388c`; solicitação explícita em 29 nov. 2026 | Reutilizar os 12 clipes num `AnimationTree` e preview independente; manter backend como autoridade e não aplicar root motion à posição lógica. | Implementada e validada tecnicamente; aprovação artística pendente. Ver [relatório 007B](../rap-world-007b-animationtree.md). |
| DEC-014 | Solicitação explícita RAP-WORLD-007C, 30 nov. 2026 | A movimentação desta etapa é somente visual e recebe destinos de demonstração fixos; altura usa sampler geográfico; nenhuma escolha autônoma, WebSocket, IK, mudança de geografia/vegetação ou escala da raposa. | Implementada e validada tecnicamente; limites preservados na 007D. |
| DEC-015 | Solicitação explícita RAP-WORLD-007D, 30 nov. 2026 | Auditar escala e testar fatores de árvores/grama apenas em cena experimental, mantendo buffers e composição definitiva preservados até avaliação artística; não alterar backend, manifesto, caminhabilidade ou distribuição vegetal. | Implementada e validada tecnicamente; proposta experimental não é aprovação para aplicação permanente. 007E depende de autorização própria. |
| DEC-016 | Solicitação explícita RAP-WORLD-007D.1, 30 nov. 2026 | Persistir proporções ambientais aprovadas na autoria e regenerar o bake, preservando quantidade/identidade/posição/rotação e limitando crescimento de árvores por folga, água e estruturas; sem executar o gerador. | Implementada e validada tecnicamente; classes grandes/dominantes ficaram abaixo das cotas por restrição de espaço. Avaliação artística desta composição permanece pendente; 007E exige autorização própria. |
| DEC-017 | Solicitação explícita RAP-WORLD-007E e retomada, 30 nov. 2026 | Integrar a raposa numa cena definitiva, reutilizando o mundo otimizado, controladores e atmosfera; comandos visuais sempre explícitos, modo de demo desativável, sem backend/WebSocket/cognição; preservar vegetação e cenas históricas. | Implementada e validada tecnicamente; aprovação artística pendente. |
| DEC-018 | Solicitação explícita RAP-WORLD-008, 30 nov. 2026 | Centralizar observação em oito modos e três densidades de interface, reutilizando câmera existente; manter câmera independente da raposa e da autoridade lógica do backend; sem alterar geografia, composição, renderer ou contratos. | Implementada e validada tecnicamente com limitações de mouse e oclusão documentadas; aprovação artística pendente. Não avançar para RAP-WORLD-009 sem autorização. |

## Alternativas e divergências

- **RAP-WORLD-006A:** hipótese/correção ligada ao azimute e iluminação; **006A.1:** diagnóstico posterior de LOD MultiMesh e AABB. Consulte [WORLD_3D](WORLD_3D.md); não apagar o encadeamento.
- **RAP-007B.2A:** vereditos e contagens por etapa estão em [SECURITY](SECURITY.md). O relatório consolidado posterior não reescreve a auditoria inicial.
- As cenas TRELLIS e o GLB de caverna fornecido depois são decisões/assets distintos. Consulte os dois relatórios 005D.

Fontes de conversa e cobertura: [SOURCE_INDEX](SOURCE_INDEX.md). Uma recomendação feita pelo assistente não vira decisão do operador sem mensagem de confirmação.
