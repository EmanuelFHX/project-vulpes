# RAP-WORLD-004A — Vegetation Painter

## Entrega

Foi criado um plugin de editor para pintar e apagar cenas da biblioteca de natureza na viewport 3D. A operação cria instâncias editáveis em `Vegetation/PaintedByVegetationPainter`; objetos manuais permanecem fora desse nó e não são alvos da ferramenta de remoção. O backend, o manifesto e as regras de simulação não foram alterados.

## Investigação do SIGSEGV anterior

A validação headless da RAP-WORLD-003 foi reproduzida duas vezes com o diretório de dados normal do usuário e terminou em SIGSEGV antes da saída do teste. A mesma validação terminou com código zero ao executar com `APPDATA` e `LOCALAPPDATA` isolados num diretório temporário. Isso aponta para uma interação do ambiente de dados/configuração do Godot, mas não prova a causa interna do crash; não foi feita afirmação de correção do executável nem do ambiente Windows. A falha original permanece registrada como uma limitação ambiental reproduzível sob o perfil normal.

## Arquitetura e proteção de dados

- Plugin nativo em `godot/addons/vegetation_painter`, carregado como painel inferior do editor.
- Ativação explícita pelos botões **Pintar** e **Apagar**; `Esc` desativa o modo durante a interação da viewport.
- O status do modo, a superfície reconhecida e os motivos de rejeição ficam visíveis junto aos botões.
- Raycast de viewport prioriza o corpo de colisão do terreno e consulta `height_at`, `is_walkable_at`, perfil do rio e contorno do lago. Se o espaço físico do editor não retornar hit, usa interseção limitada do raio com o heightfield real do terreno.
- Por padrão, exclui água, clareira de raio 40 m, reserva da entrada da caverna, encostas acima do limite e posições não caminháveis.
- Uma pincelada gera no máximo 200 instâncias; o total gerenciado é limitado a 12.000.
- O catálogo trabalha com as 150 cenas presentes em `res://scenes/natures/library`, permite busca e seleção múltipla, e classifica categorias pelos diretórios e nomes disponíveis. Não inventa categorias de samambaias ou cogumelos.
- Presets embutidos: floresta densa, floresta aberta, vegetação rasteira, margens de rio e rochas/troncos. Presets do usuário são gravados sob `user://vegetation_painter_presets`.
- Cada instância continua como uma cena reutilizável separada, com posição, escala e rotação editáveis. MultiMesh não foi usado porque dificultaria edição individual e undo/redo nesta ferramenta.
- Pintura, remoção e realinhamento usam `EditorUndoRedoManager`; remoção, contagem, espaçamento e realinhamento filtram também pela metadata `vegetation_painter_managed`, protegendo filhos manuais mesmo se forem colocados no nó de pintura.

## Parâmetros do painel

Raio (0,5–30 m), tentativas por metro quadrado (0,01–2), distância mínima (0–30 m), escala mínima/máxima (0,1–3), inclinação máxima (0–60°), seed, proteção da clareira e proteção de rio/lago. Há também realinhamento explícito das instâncias pintadas após alterações de relevo.

## Uso

1. Ative **Vegetation Painter** em **Projeto → Configurações do Projeto → Plugins**.
2. Abra `WorldGeography3D.tscn`, selecione uma câmera confortável na viewport e abra a aba inferior **Vegetation Painter**.
3. Escolha categoria, filtre pelo nome e selecione um ou mais modelos na lista (Ctrl/Shift para seleção múltipla).
4. Ajuste raio, densidade, espaçamento, escalas, inclinação e seed. Carregue um preset como ponto de partida, se desejar.
5. Clique **Pintar** e clique/arraste sobre o terreno. O anel mostra o raio; clique fora da superfície válida não distribui instâncias. Use **Esc** para desativar.
6. Para apagar, clique **Apagar** e arraste sobre as instâncias pintadas. Somente itens dentro de `PaintedByVegetationPainter` são afetados.
7. Use Ctrl+Z e Ctrl+Shift+Z (ou os comandos Undo/Redo do editor) para desfazer/refazer operações completas. Salve a cena para persistir as instâncias.
8. Se uma regeneração alterar elevações, use **Realinhar vegetação pintada ao terreno**. A regeneração não apaga a composição automaticamente.

## Validação

- Godot 4.4 gráfico: painel/plugin visível e habilitado com Terrain3D preservado.
- Pintura no scratch scene: o raio apareceu sobre a viewport; com a proteção da clareira desligada somente para o cenário de teste, uma operação criou 10 instâncias gerenciadas.
- Undo removeu o traçado; Redo o restaurou.
- Apagar removeu somente os itens do nó gerenciado; Undo/Redo restauraram/removeram a mesma seleção.
- Uma pintura salva na cena temporária produziu instâncias no arquivo `.tscn`, confirmando que o conteúdo usa ownership serializável.
- Callback de input corrigido para `_forward_3d_gui_input`, nome virtual do `EditorPlugin` no Godot 4.4. Antes da correção, os cliques eram tratados como seleção normal e o pincel não executava.
- Teste headless dedicado `godot/tests/validate_vegetation_painter_004a.gd`: catálogo, presets, carregamento dos modelos selecionados, callback do editor e filtro de instâncias gerenciadas. A serialização foi verificada à parte ao salvar o scratch scene no editor; ele foi descartado depois da verificação.
- Nenhuma chamada a IA foi realizada.

## Limitações

- O teste headless da galeria continua dependendo de perfil Godot isolado para evitar o SIGSEGV pré-existente sob o perfil padrão do Windows.
- A pintura individual é adequada para composição manual e até o limite configurado; milhares de instâncias podem reduzir a fluidez da viewport. A conversão futura para MultiMesh exigirá manter uma camada de edição reversível.
- A classificação de coníferas/folhas largas usa nomes de arquivos existentes; nomes fora dos padrões caem em “Outros naturais”.
- Terreno gerado em runtime sem collider disponível na viewport não recebe pintura até que sua geometria/collider esteja presente no editor.
- Regras de clareira e reserva da caverna usam os limites existentes da cena geográfica. Não há novo contrato no manifesto nem mudança no backend.
