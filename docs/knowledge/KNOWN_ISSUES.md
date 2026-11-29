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
- Cenas da raposa não têm ainda `AnimationTree`, colisão de simulação ou conexão ao backend segundo RAP-WORLD-007A; groundcover oculta parte do modelo no preview.
- Termos de redistribuição independente para alguns assets externos não estão especificados; conferir licenças antes de redistribuir.

## Dependências do operador

Ver [ROADMAP](ROADMAP.md) e [SOURCE_INDEX](SOURCE_INDEX.md): baseline artístico aprovado, autorização para próxima etapa visual e decisões futuras de integração ainda precisam de confirmação quando aplicável.
