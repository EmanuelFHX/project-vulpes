# RAP-WORLD-006A.1 — Diagnóstico isolado da renderização MultiMesh

## Resultado

A diferença visual foi reproduzida numa cena neutra, sem terreno nem atmosfera, e desaparece ao preservar o LOD detalhado nos lotes de árvores e arbustos. A causa gráfica comprovada é a seleção de LOD compartilhada por um `MultiMeshInstance3D`: os `MeshInstance3D` de autoria selecionam LOD individualmente, enquanto todas as instâncias de um MultiMesh partilham o LOD calculado para o lote. Com `lod_bias = 1`, o lote de coníferas usa uma representação mais simplificada; com `lod_bias = 100`, a copa volta a coincidir visualmente com a autoria.

Foi ainda corrigido um defeito independente no cálculo do AABB do baker. O operador `AABB * Transform3D` não calculava corretamente o AABB de malhas transformadas nesta utilização. O resultado podia ser muito maior que o lote real e interferir na seleção de LOD. O baker agora transforma os oito cantos do AABB local e calcula o mínimo e máximo no espaço do mundo. A auditoria da cena regenerada não encontrou AABBs divergentes.

Não foi necessário substituir nem remodelar modelos, alterar materiais, desativar globalmente o backface culling ou mudar o renderer. Não atribuímos a causa a um bug do Godot: a reprodução corresponde ao comportamento de LOD documentado para MultiMesh.

## Reprodução e evidência visual

A reprodução `godot/scenes/MultiMeshRenderingDiagnostic3D.tscn` carrega `pinetree_1` e monta a cena com iluminação neutra. Inclui as condições A–D solicitadas, as comparações de transforms espelhados, os três modos de culling, variações de LOD e o mesmo conjunto de 155 transforms desenhado como instâncias individuais e como MultiMesh. A cena não inclui o ambiente atmosférico do mundo.

Na comparação abaixo, os três painéis usam a mesma malha, transforms, câmera e condições de iluminação. O painel central mostra a regressão com o LOD padrão. O terceiro mostra o mesmo lote com LOD detalhado:

![MeshInstance, regressão MultiMesh e MultiMesh corrigido](assets/rap-world-006a1/comparacao-equivalencia-lote.png)

Capturas da reprodução mínima:

- [A–D e cena mínima](assets/rap-world-006a1/01-minimo-pinetree-default.png)
- [Culling BACK](assets/rap-world-006a1/02-cull-back.png), [FRONT](assets/rap-world-006a1/02-cull-front.png) e [DISABLED](assets/rap-world-006a1/02-cull-disabled.png)
- [LOD bias 1: lote MultiMesh da regressão](assets/rap-world-006a1/05-multimesh-mesmo-lote.png)
- [LOD bias 100: lote MultiMesh corrigido](assets/rap-world-006a1/05-multimesh-mesmo-lote-lod100.png)
- [Relatório completo da reprodução](assets/rap-world-006a1/diagnostico-minimo.json)

O teste de culling usa cópias temporárias. `CULL_DISABLED` não restaurou a forma da copa; os materiais de produção continuam com o culling original. A condição com bias alto, por sua vez, restaura a forma. Isso separa o defeito de seleção de LOD de uma orientação de faces incorreta.

## Auditorias

### Malha e materiais

`pinetree_1` tem duas superfícies triangulares: tronco e folhagem. A saída do baker é uma cópia profunda de `ArrayMesh`, criada para aplicar vínculos de material efetivos quando existem overrides. A assinatura das arrays das duas superfícies coincide entre a malha original e a copiada: vértices, índices, normais e tangentes não foram alterados. Não há UV nem vertex colors nestas superfícies. As duas mantêm materiais `StandardMaterial3D`.

O relatório compara os materiais efetivos, incluindo valores de albedo, transparência/blend, cull, depth draw, shading, alpha scissor, vertex color e flags correlatas. Não foi encontrada diferença de propriedades gráficas entre o material da autoria e o material usado pelo lote. Não há ShaderMaterial novo ou modificado associado à correção. A segunda superfície do pinheiro contém a geometria densa da copa; sua topologia permanece intacta.

### Transforms e faces

A auditoria abrangeu 10.009 representações da cena de autoria e da cena otimizada: 10.009 transformações coincidentes. As transformações encontradas têm bases ortogonais e determinantes positivos. A reprodução injeta transforms espelhados para comparação; o mundo não depende de escala negativa para estes recursos. A geometria, materiais por superfície e transforms usados no teste de lote são os mesmos nos três painéis.

### Baker e AABB

Na sonda do lote de 155 pinheiros, o cálculo anterior via `mesh.get_aabb() * relative_transform` produziu AABB incorreto de posição `(-4265.788, -4825.001, -140.2299)` e tamanho `(8975.307, 9188.646, 281.4883)`. O cálculo pelos oito cantos produziu tamanho `(53.34404, 7.472183, 54.03971)`, coerente com os vértices da malha e as instâncias. O baker foi corrigido para transformar os oito cantos.

Após regenerar a cena, a auditoria de todos os 112 lotes encontrou zero divergências de limites: erro máximo `0,000481 m`. A extensão máxima de lote foi `(53.9668, 25.1884, 54.3425) m`. A cena otimizada continua a reutilizar as superfícies e os transforms originais sem descartar superfícies.

## Correção aplicada

Em `godot/addons/vegetation_painter/vegetation_multimesh_baker.gd`:

1. Substituído o cálculo do AABB transformado pelo cálculo explícito dos oito cantos.
2. Definido `lod_bias = 100` somente nos lotes cujos caminhos pertencem a `/trees/` ou `/bushes/`, preservando detalhe consistente com instâncias individuais. Os restantes recursos mantêm `lod_bias = 1`.
3. Regenerada `godot/scenes/WorldGeography3DDecoratedOptimized.tscn` a partir da cena de autoria.

Não se alteraram a atmosfera, materiais, renderer global, terreno ou transforms manuais. A estratégia é por categoria de recurso; mantém o bake e seus 112 lotes.

## Validação no mundo

As imagens seguintes usam o mesmo enquadramento de autoria e cena otimizada corrigida ao meio-dia:

![Cena de autoria e cena otimizada corrigida](assets/rap-world-006a/comparacao-autoria-otimizada.png)

Capturas em pares adicionais:

| Elemento / enquadramento | Autoria | Otimizada corrigida |
|---|---|---|
| Conífera | [captura](assets/rap-world-006a/autoria-conifera-meio-dia.png) | [captura](assets/rap-world-006a/otimizada-conifera-meio-dia.png) |
| Bétula | [captura](assets/rap-world-006a/autoria-betula-meio-dia.png) | [captura](assets/rap-world-006a/otimizada-betula-meio-dia.png) |
| Arbusto | [captura](assets/rap-world-006a/autoria-arbusto-meio-dia.png) | [captura](assets/rap-world-006a/otimizada-arbusto-meio-dia.png) |
| Floresta ao nível da raposa | [captura](assets/rap-world-006a/autoria-floresta-nivel-raposa.png) | [captura](assets/rap-world-006a/otimizada-floresta-nivel-raposa.png) |
| Vista panorâmica | [captura](assets/rap-world-006a/autoria-meio-dia.png) | [captura](assets/rap-world-006a/otimizada-meio-dia.png) |

O script de captura também gerou a cena otimizada ao [amanhecer](assets/rap-world-006a/otimizada-amanhecer.png), [meio-dia](assets/rap-world-006a/otimizada-meio-dia.png), [entardecer](assets/rap-world-006a/otimizada-entardecer.png) e [noite](assets/rap-world-006a/otimizada-noite.png). O teste de equivalência visual emparelhada foi feito ao meio-dia, para evitar a iluminação fraca de outras fases. As capturas indicam equivalência técnica das silhuetas e do detalhe renderizado nas condições registradas; a aprovação artística final permanece com o responsável pelo projeto.

## Preservação da composição

- A auditoria compara 10.009 representações entre autoria e cena otimizada, incluindo os 10.008 elementos vegetais e a árvore manual existente; todos os transforms coincidem.
- Bake concluído com 10.009 representações, 112 lotes e zero raízes incompatíveis. O manifesto `instances_by_asset` regista as quantidades por recurso.
- A cena regenerada deriva de `WorldGeography3DDecorated.tscn`. O patch não altera pintura, distribuição, terreno, rio, lago, estruturas naturais, caverna, backend Python, manifesto de caminhabilidade ou céu/ciclo atmosférico.
- A atmosfera RAP-WORLD-006 foi mantida e as capturas do ciclo foram regeneradas.

## Desempenho

Benchmark A/B na renderização Compatibility, janela de `1280×720`, 60 frames de aquecimento e 240 frames medidos, mesma cena/câmera. Foram comparados os lotes de árvores/arbustos afetados: 41 lotes e 1.716 instâncias.

| Configuração | FPS médio | Draw calls média/máxima | Mediana | P95 |
|---|---:|---:|---:|---:|
| LOD padrão (`1`) | 60,44 | 516 / 516 | 16,655 ms | 17,217 ms |
| Árvores e arbustos (`100`) | 60,41 | 516 / 516 | 16,656 ms | 17,191 ms |

A diferença média de FPS é aproximadamente `-0,05%`; não houve aumento de draw calls. A captura de benchmark foi feita nesta máquina, que não representa necessariamente o hardware de destino. O benchmark completo está em [benchmark-lod.json](assets/rap-world-006a1/benchmark-lod.json); as respetivas [capturas](assets/rap-world-006a1/benchmark-default_lod_bias_1.png) e [captura corrigida](assets/rap-world-006a1/benchmark-tree_lod_bias_100.png) acompanham o relatório.

## Renderer, documentação e limites

A reprodução visual foi executada no renderer `gl_compatibility`, que é o renderer configurado no projeto. Não foi alterada configuração global nem validada uma segunda API gráfica. A execução direta isolada do binário Godot neste ambiente falhou, por isso não foi possível concluir a repetição noutro renderer neste passe. O resultado não é apresentado como falha específica do renderer.

A documentação oficial descreve que todas as instâncias de um MultiMesh partilham a mesma escolha de LOD e que a seleção usa os limites do objeto: [Mesh level of detail (Godot 4.4)](https://docs.godotengine.org/en/4.4/tutorials/3d/mesh_lod.html). A API de MultiMesh documenta os limites agregados em `custom_aabb`: [MultiMesh (Godot 4.4)](https://docs.godotengine.org/en/4.4/classes/class_multimesh.html). Essas regras explicam o resultado da reprodução; não foi usado um issue de engine como prova causal.

Limites restantes: a medição de desempenho é de uma máquina e de uma janela de teste; o teste comparativo de autoria/otimizada foi registrado ao meio-dia, enquanto amanhecer, entardecer e noite têm capturas apenas da cena otimizada; outra API gráfica ainda não foi comparada. A aprovação artística do responsável pelo projeto continua pendente. Nenhuma etapa RAP-WORLD-007 foi iniciada.
