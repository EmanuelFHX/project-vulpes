# RAP-WORLD-006A — Regressão gráfica da vegetação

**Estado:** bake sincronizado e diagnóstico gráfico executado; a diferença visual para a referência ainda não foi isolada nem corrigida. A tarefa permanece aberta e sem aprovação artística. RAP-WORLD-007 não foi iniciada.

## Achados confirmados

1. Antes desta etapa, `WorldGeography3DDecoratedOptimized.tscn` guardava `source_sha256=a57053e51a191734be2d56506746a4a3e96d0e36f406a7aebf501e254420d308`, enquanto `WorldGeography3DDecorated.tscn` tinha SHA-256 `1d17008e8337542fa57a63d8f725715f82c29ec3140839a1122a455240945bff`. A cena otimizada estava desatualizada em relação à autoria.
2. Reexecutei o baker na cena de autoria atual. O resultado registra o hash atual, 112 lotes e 10.009 raízes gerenciadas; o relatório do bake indica zero raízes incompatíveis.
3. A auditoria corrigida, que usa o mesmo fallback de `scene_file_path` do baker, confirma 10.009 mesh instances esperadas, 10.009 no MultiMesh e 10.009 transforms coincidentes. Uma leitura inicial sem esse fallback produziu falsos positivos e foi descartada.
4. A biblioteca isolada mantém a mesma silhueta entre luz neutra e atmosfera ao meio-dia. As imagens de autoria e otimizada ainda têm diferenças visuais, apesar da contagem e das transforms coincidirem. Portanto, o hash stale precisava ser corrigido, mas não explica sozinho a regressão relatada.
5. Um teste temporário elevou `lod_bias` dos lotes de pinheiro para 100 na captura, sem salvar essa propriedade na cena. Isso não eliminou de forma conclusiva a diferença. O LOD ainda não está confirmado como causa.

## Causa e correção

A causa exata das copas visualmente mais estreitas, das faces aparentemente ausentes e dos troncos expostos **continua não identificada**. A comparação estática não encontrou uma alteração RAP-WORLD-006 nos modelos vegetais ou nos sidecars de importação; os assets de árvore estão fora do backup fornecido, portanto o backup não permite provar que todos os recursos importados permaneceram byte a byte iguais.

A correção aplicada nesta etapa foi regenerar a cena otimizada para que ela derive do estado atual da autoria. Não houve troca ou remodelagem dos modelos. A correção atmosférica que preserva o azimute durante o dia permanece ativa. Como a equivalência visual ainda não foi demonstrada, não considero que a regressão esteja corrigida.

## Baker, materiais e renderização

- O baker coleta os `MeshInstance3D` de cada raiz gerenciada. Sem overrides, mantém a mesh original; com overrides, duplica `ArrayMesh`, percorre suas superfícies e resolve material global, override por superfície e material da mesh.
- O relatório do bake indica `incompatible_roots=0`; a auditoria gráfica conta 10.009 transforms de mesh em ambos os caminhos. Isso confirma quantidade e transforms, mas ainda não é uma comparação completa das arrays de vértices, normais e propriedades de material em runtime.
- Não alterei culling global, transparência, alpha scissor, albedo, emissão ou geometria. As árvores importadas têm geração de LOD e shadow mesh habilitadas nos sidecars existentes.
- A validação headless `validate_world_004d.gd` encerrou com `CrashHandlerException: signal 11`. O bake, as capturas e a auditoria foram executados no editor gráfico.

## Comparações gráficas

Referências anteriores:

- [Antes da RAP-WORLD-006 — panorama](assets/rap-world-006/before-panorama.png)
- [Antes da RAP-WORLD-006 — altura da raposa](assets/rap-world-006/before-fox-spawn.png)
- [RAP-WORLD-006 — vista da floresta ao meio-dia](assets/rap-world-006/meio-dia-interior-floresta.png)

Capturas geradas no diagnóstico:

- [A — biblioteca, luz neutra](assets/rap-world-006a/A-modelos-originais-luz-neutra.png)
- [B — biblioteca, atmosfera ao meio-dia](assets/rap-world-006a/B-modelos-originais-atmosfera-meio-dia.png)
- [C — autoria, meio-dia](assets/rap-world-006a/autoria-conifera-meio-dia.png)
- [D — otimizada, meio-dia](assets/rap-world-006a/otimizada-conifera-meio-dia.png)
- [D — otimizada, LOD máximo temporário](assets/rap-world-006a/otimizada-conifera-lod-detalhe-maximo.png)
- [Autoria panorâmica](assets/rap-world-006a/autoria-meio-dia.png)
- [Otimizada — amanhecer](assets/rap-world-006a/otimizada-amanhecer.png), [meio-dia](assets/rap-world-006a/otimizada-meio-dia.png), [entardecer](assets/rap-world-006a/otimizada-entardecer.png) e [noite](assets/rap-world-006a/otimizada-noite.png)
- [E — ambiente anterior simulado ao meio-dia](assets/rap-world-006a/E-ambiente-anterior-meio-dia.png)
- [Relatório de bake e transforms](assets/rap-world-006a/auditoria-transformacoes.json)

Essas imagens ainda não substituem uma comparação controlada de conífera, bétula, arbusto e floresta exatamente na posição e no enquadramento da referência fornecida. A captura de autoria/otimizada mostra que a aprovação visual ainda não foi atingida.

## Preservação e desempenho

- O bake atual mantém 10.009 raízes gerenciadas, incluindo as 10.008 do Painter, e os 112 lotes. A árvore manual permanece na cena de autoria e sua cópia na cena otimizada.
- Não editei transforms manuais, distribuição, terreno, rio, lago, estruturas naturais, caverna TRELLIS.2, céu, painel atmosférico, backend Python ou caminhabilidade.
- Referência histórica: 30,20 FPS no panorama e 30,12 FPS à altura da raposa. Não há benchmark pós-bake comparável; o impacto de desempenho está pendente.

## Arquivos alterados nesta etapa

- `godot/scenes/WorldGeography3DDecoratedOptimized.tscn` — regenerada da autoria atual.
- `godot/scripts/VegetationAtmosphereDiagnosis3D.gd` e `godot/scenes/VegetationAtmosphereDiagnosis3D.tscn` — diagnóstico gráfico e auditoria de transforms.
- `docs/assets/rap-world-006a/` — capturas e relatório da auditoria.
- `docs/rap-world-006a-regressao-vegetacao.md` — este registro.

O responsável pelo projeto ainda precisa confirmar visualmente a referência da imagem 2 depois que a causa residual for identificada e corrigida. Não declarar a tarefa concluída artisticamente antes dessa aprovação.
