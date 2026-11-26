# RAP-003 — Percepção e sistema de ações

O MVP é uma simulação local em Python. Use `create_experimental_clearing()` de
`app.simulation.world` para criar a clareira e `SimulationWorld.execute()` para
submeter ações. Esta etapa não faz chamadas à NVIDIA NIM, não adiciona rotas FastAPI,
nem integra WebSocket, Godot ou SQLite.

## Separação de estado

- `RealWorldObject` guarda o estado autoritativo: nome real, posição, propriedades
  físicas e ocultas, estado interno, ações permitidas, colisão e etapas de inspeção.
- `PerceptibleWorldState` guarda somente pose própria da raposa e objetos atualmente
  visíveis, com referência opaca, distância, direção relativa, aparência, propriedades
  aparentes e fatos já descobertos para esses objetos.
- `SimulationWorld.internal_snapshot()` existe para diagnóstico e testes; nunca é
  usado como entrada para o agente. Não passe esse snapshot ao LLM.

O mundo inicial contém `fox-01`, `stone-01`, `tree-01`, `bush-01` e `structure-01`.
IDs são referências técnicas; o contrato perceptível não inclui `true_name`, propriedades
físicas ou ocultas. Descobertas aparecem somente após a etapa de inspeção definida no
objeto e enquanto o objeto estiver visível. O registro de sessão permanece no runtime.

## Percepção e geometria

`SensorConfig` permite configurar alcance máximo, FOV, alcance de interação e raio de
colisão da raposa. Posição é 2D em metros; +X aponta para leste, +Y para norte, 0° é
leste e ângulos positivos giram no sentido anti-horário. A percepção considera distância
entre centros e um cone simétrico ao redor da direção da raposa.

Obstáculos são círculos no plano. A visão é ocultada quando o centro de um objeto que
bloqueia visão cruza o segmento central entre raposa e alvo. Movimento é bloqueado por
colisão do segmento com círculos expandidos pelo raio da raposa. O MVP não modela altura,
terreno, visão parcial, iluminação, animação ou pathfinding; `approach` só tenta uma
trajetória reta.

## Solicitação de ação

As ações são uma união Pydantic discriminada por `kind`. O campo `id` é gerado se omitido.

```json
{"kind":"observe"}
{"kind":"observe","parameters":{"target":{"object_id":"stone-01"}}}
{"kind":"inspect","parameters":{"target":{"object_id":"stone-01"}}}
{"kind":"approach","parameters":{"target":{"object_id":"tree-01"}}}
{"kind":"approach","parameters":{"position":{"x":1.0,"y":1.0}}}
{"kind":"wait","parameters":{"ticks":2}}
```

Pré-condições:

- `observe`: sem alvo observa todos os objetos visíveis; com alvo exige referência visível.
- `inspect`: exige alvo existente, visível, permitido pelo objeto e a até 1,5 m por padrão.
- `approach`: exige exatamente uma referência visível ou posição dentro de alcance/FOV,
  destino dentro dos limites e caminho reto livre. Ao se aproximar de objeto, para antes
  do raio de colisão.
- `wait`: `ticks` entre 1 e 100; somente avança o relógio da simulação.

Toda ação retorna `ActionExecutionResult`, que estende o status RAP-001 e pode conter
estado perceptível, descobertas novas, eventos e código de erro. Códigos de rejeição:
`unknown_action`, `invalid_parameters`, `object_not_found`, `not_visible`, `out_of_reach`,
`action_not_permitted`, `blocked` e `out_of_bounds`. Rejeições não alteram tick, pose,
estado interno, inspeções, eventos ou descobertas.

Uma ação bem-sucedida avança um tick, exceto `wait`, que avança o número solicitado.
Inspeções revelam no máximo a próxima etapa definida pelo ambiente em cada execução.
Reinspecionar um objeto sem etapas restantes não inventa propriedades.
