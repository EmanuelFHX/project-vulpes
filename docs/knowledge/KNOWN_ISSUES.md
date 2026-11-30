# Problemas conhecidos e lacunas

## Evidência e versionamento

- O working tree observado na RAP-MIG-002 já estava sujo: modificações e muitos arquivos não rastreados. Documentação presente não implica que esteja commitada. Não usar limpeza/reset/stash para “organizar” esse estado.
- Git local mostrou apenas dois commits consultados; histórico curto não permite reconstruir cada revisão documental.
- Vários históricos Codex têm paginação interna e outputs extensos. A RAP-MIG-001 priorizou mensagens finais, não cada output/comentário.
- Anexos em conversas do ChatGPT apareceram como marcadores sem conteúdo. A origem técnica de um registro duplicado/segmentado de vegetação não foi exposta.

## Backend e cognição

- Memória espacial é esparsa/por waypoints e pode ficar desatualizada; não representa planejamento geral 3D.
- Estado de jobs e simulação tem limitações de continuidade descritas nos relatórios. Verifique relatório e implementação atuais antes de depender de recuperação automática.
- Hipóteses e justificativas têm escopo dos contratos implementados; não implicam inferência semântica livre nem leitura do raciocínio interno.
- Perfil comportamental e taxas fisiológicas são parâmetros experimentais, não psicologia/biologia validada.

## Segurança e experimentação

- O relatório final RAP-007B.2A registra guarda de rede processual, não isolamento imposto pelo sistema operacional; registra também que Godot visual e Ruff não foram validados/disponibilizados naquela execução.
- Testes/contagens de RAP-007B.2A variam entre conversa e relatórios por etapa (169, 182 e 187); não são medições desta tarefa.
- Experimentos reais históricos consumiram seus próprios orçamentos. Repetição exige autorização atual específica.

## Godot e mundo visual

- RAP-WORLD-006A e 006A.1 registram estágios e diagnósticos diferentes. A documentação inicial de iluminação não registra benchmark pós-correção comparável; 006A.1 documenta LOD/AABB. Operador confirmou que as árvores estavam corrigidas, mas status documental e aprovação das capturas precisam ser sincronizados.
- Validações em editor/headless não substituem inspeção gráfica. Alguns registros citam SIGSEGV/crash no Godot durante cenas/execuções, deixando mapa, bake ou FPS sem validação final.
- Caverna e abrigos são elementos visuais; TRELLIS e assets do operador não comprovam túnel navegável, colisão ou escavação.
- RAP-WORLD-007B implementa `AnimationTree` e preview da raposa, mas não colisão de simulação, root motion lógico ou integração ao backend. Groundcover ainda encobre parte do modelo no preview do mundo; aprovação artística não registrada. Ver [relatório 007B](../rap-world-007b-animationtree.md).
- RAP-WORLD-007C usa o sampler do terreno e limita tilt visual a 20°, mas não faz IK das patas nem contorna estruturas decorativas; segmentos são testados pela caminhabilidade geográfica em linha reta. O AABB de malha estática da raposa não inclui deformação esquelética e não deve ser usado como sua altura final. Ver [007C](../rap-world-007c-movimentacao-visual.md).
- RAP-WORLD-007D registrou que a grama `grass.tscn` (~1,013 m) ultrapassa a raposa de referência (0,577 m), e testou fatores de escala apenas na prévia. A proposta aumenta cobertura das copas e reduziu FPS medido; exige decisão artística antes de uso permanente. Não há IK individual das patas nem colisão/desvio de estruturas decorativas. Capturas da galeria têm sobreposição de rótulos, e árvores bloquearam a raposa na captura da caverna. A execução gráfica também emitiu aviso de duas texturas GL no encerramento, sem confirmação de impacto em sessão contínua. Ver [007D](../rap-world-007d-refinamento-corporal-ambiental.md).
- RAP-WORLD-007D.1 persistiu as escalas ambientais sob solicitação, mas a densidade não comportou as cotas artísticas para árvores grandes/dominantes: 56/269 grandes e 0/67 dominantes; demais exemplares foram limitados sem reposição. A sobreposição medida é de envelopes circulares conservadores, não interseção de malhas. Teste de sombras de groundcover não mudou visivelmente os padrões facetados, apontando para geometria; bias e outras fontes não foram isolados. Benchmark 007D.1 desabilita VSync e mede somente a cena otimizada por 8 s, logo não explica diretamente benchmarks históricos de 30–60 FPS. Avaliação artística da consolidação permanece pendente. Ver [007D.1](../rap-world-007d1-consolidacao-escala-ambiental.md).
- RAP-WORLD-007E integrou tecnicamente a raposa ao mundo otimizado e passou testes A–E. Capturas mostram groundcover encobrindo patas/parte do corpo em close. Benchmark 007E foi curto e produziu dois avisos de textura GL vazada. Aprovação artística humana continua pendente. Ver [007E](../rap-world-007e-integracao-visual-definitiva.md).
- RAP-WORLD-008: raycast limita câmera somente em colliders do canal 1; folhagem e estruturas sem collider ainda podem obstruir. Cliques de mouse na interface não foram confirmados; atalhos foram observados. Benchmark 5 s/condição foi executado com outras sessões Godot abertas, portanto não é comparação controlada. Dois avisos GL de 21.844 bytes reaparecem ao encerrar; impacto em sessões longas indeterminado. Revisão independente não ocorreu e aprovação artística permanece pendente. Ver [008](../rap-world-008-sistema-observacao-cameras.md).
- Termos de redistribuição independente para alguns assets externos não estão especificados; conferir licenças antes de redistribuir.

## Dependências do operador

Ver [ROADMAP](ROADMAP.md) e [SOURCE_INDEX](SOURCE_INDEX.md): baseline artístico aprovado, autorização para próxima etapa visual e decisões futuras de integração ainda precisam de confirmação quando aplicável.
