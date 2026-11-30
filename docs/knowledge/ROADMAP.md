# Roadmap documentado

Este arquivo registra planos e seu estado observado; não cria requisitos, prioridades de produto nem datas.

## Próximos passos mencionados nas fontes

| Linha | Próximo trabalho mencionado | Estado e dependência |
|---|---|---|
| Cognição/memória | E-006 sugere testar recuperação seletiva de memória em cenários controlados e medir composição do contexto local. | Proposta no relatório E-006; não é prova de falha nem autorização para novo experimento real. Começar com mock e protocolo próprio. |
| Mundo visual | RAP-WORLD-008 implementou tecnicamente oito modos de câmera, interfaces de observação e capturas; ver [relatório 008](../rap-world-008-sistema-observacao-cameras.md). | Testes estruturais/funcionais e renderizações passaram. Clique real de mouse, revisão independente e aprovação artística pendentes. Bench indicativo sob sessões Godot concorrentes. RAP-WORLD-009 não iniciada; exige autorização. |
| Integração 3D | RAP-013 exporta manifesto de autoria para o mundo backend. | Fluxo é explícito e ainda limitado a coordenadas cognitivas 2D/grade; não assumir navegação física 3D. |
| Segurança/execução | Fluxos reais futuros continuam exigindo autorização específica, limite e viewer/estado observável. | Nenhuma autorização histórica é reutilizável. Consulte [SECURITY](SECURITY.md). |

## Dependências e decisões em aberto

- Avaliação artística humana da consolidação ambiental 007D.1 permanece pendente.
- Revisar artisticamente as capturas 007D.1, 007E e 008 e, se necessário, registrar ajustes autorizados.
- Validar cliques do mouse na interface de câmeras quando o canal gráfico estiver disponível; não iniciar RAP-WORLD-009 sem autorização.
- Definir integração futura entre objetos/elevação do manifesto e regras de navegação, sem confundir representação com física ou colisão.
- Verificar estado do repositório e das cenas antes de priorizar qualquer item.

Não há cronograma aprovado. Mudanças de ordem ou novas etapas exigem instrução do operador.
