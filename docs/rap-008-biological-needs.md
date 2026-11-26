# RAP-008 — Sistema de necessidades biológicas

## Escopo e garantias

Esta etapa acrescenta fisiologia determinística ao backend da simulação. O estado pertence ao `SimulationWorld`; o provider recebe uma projeção perceptível e sugere ações, mas não define taxas, custos, consumo ou benefícios. O Godot e o Observatório são visualizadores/controladores de demonstrações mock; não calculam estado fisiológico. Nenhuma chamada real à NVIDIA foi feita e o E-004 não foi repetido.

A clareira histórica continua sem fisiologia ou recursos. `create_biological_clearing()` cria o cenário novo com a mesma raposa, pedra, moita e árvore, além das fontes de água e alimento. Bancos históricos não foram abertos nem migrados durante esta entrega; validações usaram apenas `tmp_path` e diretórios temporários.

## Estado e parâmetros

`BiologyConfig` centraliza valores iniciais e taxas. Todos os quatro atributos são porcentagens limitadas a 0–100 e rejeitam valores não finitos.

| Atributo | Inicial | Semântica |
|---|---:|---|
| Saúde | 100 | Maior é melhor |
| Energia | 100 | Maior é melhor |
| Fome | 20 | Maior significa maior necessidade |
| Sede | 25 | Maior significa maior necessidade |

Um tick é uma unidade de tempo simulada autoritativa, sem vínculo com relógio de parede, renderização ou latência do provider. Cada ação aceita consome um tick; `wait(ticks)` e `rest(ticks)` avançam exatamente o número indicado. A fisiologia é aplicada uma vez por tick, após o efeito da ação. Ações rejeitadas não avançam o tick; falha de provider/cancelamento anterior à execução não muda o mundo. Uma falha de persistência após a ação continua sujeita à recuperação conservadora existente.

| Parâmetro padrão | Taxa |
|---|---:|
| Fome | +1 por tick |
| Sede | +1,25 por tick |
| Energia basal | −0,5 por tick |
| Movimento | −2 por metro realmente percorrido |
| Observe / inspect | −1 / −2 por ação |
| Água / alimento | 1 unidade por ação; −25 sede / −20 fome por unidade |
| Descanso | +8 energia por tick, antes da taxa basal |
| Penalidade de saúde | −2 por tick após 3 ticks consecutivos com fome ou sede ≥90 |

As faixas descritivas padrão são normal (<25 de severidade), moderado (25–49), elevado (50–74) e crítico (≥75). Para saúde e energia, severidade é o inverso do valor; para fome e sede, é o próprio valor. Os limiares e as taxas são parâmetros experimentais de engenharia, não medidas biologicamente validadas. A penalidade de saúde usa um limiar fisiológico separado, configurado em 90.

## Ações e recursos

As ações existentes `approach`, `inspect`, `observe` e `wait` calculam custos no backend. `drink` e `eat` exigem um recurso visível, disponível e dentro do alcance de interação atual; o mundo limita cada consumo ao estoque remanescente. `rest` recupera energia e não reduz fome ou sede. A ação recusada não consome recurso nem concede benefício. Com saúde zero, a raposa fica incapacitada e novas ações são rejeitadas; energia zero bloqueia observação, inspeção e deslocamento, mas permite ações de necessidade e descanso quando válidas.

O cenário `biology` contém `water-01` e `food-01`, com quantidades finitas, posições, tipo, tamanho de unidade e alcance. A lista de recursos e suas localizações só aparece na percepção enquanto cada recurso estiver visível. Estoque, disponibilidade e consumo são mantidos pelo mundo. Os valores servem à simulação e não representam uma dieta ou hidratação cientificamente calibrada.

## Percepção, cognição e eventos

`PerceptibleWorldState.biology` inclui valores atuais, faixas descritivas, contador de necessidades críticas e estado de incapacidade. Recursos percebidos incluem posição, disponibilidade, quantidade e alcance. `available_actions` só oferece ações biológicas quando suas precondições atuais são verdadeiras. O orquestrador acrescenta essa percepção, eventos fisiológicos recentes e transições anteriores ao contexto; não injeta `true_name`, propriedades ocultas nem posição de recurso invisível. O objetivo continua sendo o objetivo persistido normal e não é substituído por uma sequência fixa de necessidades. O contexto JSON nunca é cortado no meio: ao atingir o limite configurado, o builder remove primeiro o histórico opcional mais antigo e conserva o resultado de ação e evento biológico mais recentes; se a percepção atual ainda exceder o limite, falha antes de chamar o provider.

Resultados aceitos carregam uma transição auditável com estado anterior/posterior, variação, unidades consumidas e ticks. O orquestrador publica eventos de ambiente (`biology.changed`, `resource.consumed`, `rest`) junto dos contratos de ciclo e ação existentes. Snapshots e reconexões obtêm estado atual do backend; a conexão não inicia ciclos nem repete ações.

## Persistência

O schema SQLite passa de v7 para v8 por migração aditiva: nova tabela `biological_events`, indexada por agente/sessão/tempo, com referências de evento, ciclo e ação e payload validado. A migração é transacional e não reescreve tabelas históricas. Cada transição persistida confere o estado posterior e as variações contra o evento de mudança; consumo de recurso é conferido contra as unidades do mesmo resultado. O método `recent_biological_events()` limita a consulta ao agente e à sessão ativos. Ciclos também guardam a transição no payload JSON existente.

O E-004 existente permanece intacto. O runner E-004 passou a consultar a versão de schema suportada pelo código para não depender do literal v7 em uma execução futura; não foi iniciado ou autorizado nesta etapa.

## Demonstrações e validação visual

### Demonstração determinística completa

No PowerShell, a partir de `brain`:

```powershell
rtk proxy .venv\Scripts\python.exe -X utf8 -m app.experiments.biological_demo
```

O comando cria um banco SQLite em diretório temporário, executa passagem de tempo, aproximação da água, consumo de água, aproximação do alimento, consumo de alimento e descanso; imprime estados e confirmações de persistência, fecha e remove o diretório temporário. As ações são roteirizadas e demonstram regras do ambiente, não decisão emergente.

### Demonstração cognitiva mock e viewer

```powershell
Set-Location E:\Diversos\Projetos\Raposa-Simulação\brain
rtk proxy .venv\Scripts\python.exe -X utf8 -m uvicorn app.live_demo_app:app --host 127.0.0.1 --port 8000
```

Abra `http://127.0.0.1:8000/observatory`, selecione **Necessidades biológicas** e crie a sessão mock. A criação não inicia ciclos. O botão da demonstração inicia no máximo três ciclos roteirizados. Para conectar o Godot, use o ID mostrado pelo Observatório e o endereço `ws://127.0.0.1:8000/ws/sessions/<session_id>`. Reconectar apenas solicita novo snapshot.

O cenário cognitivo mock cobre aproximação da água, consumo e aproximação do alimento. A demonstração determinística acima cobre também passagem de tempo, alimentação e descanso, sem exceder qualquer limite de chamadas reais.

## Limitações e decisões

- Taxas, limiares, quantidades e efeitos são parâmetros de simulação; não foram validados em raposas reais.
- O estado completo fica no mundo em memória durante uma sessão; SQLite preserva transições, eventos e ciclos para auditoria/replay, sem implementar retomada automática do mundo nesta etapa.
- O Observatório usa respostas fixas para verificar o caminho offline; isso não é evidência de inteligência emergente.
- O viewer Godot só lê payloads; snapshots de sessões sem fisiologia limpam as barras em vez de mostrar valores de uma sessão anterior.
- Não foram adicionados dependências, modelos, rotas de inferência real, necessidades fora do escopo ou alterações nos bancos históricos.

## Evidências

Baseline antes das alterações: 194 testes. A suíte final coletou e aprovou 214 testes (0 falhas), incluindo três testes de isolamento de rede; 1.360 warnings conhecidos do `pytest-asyncio` não foram suprimidos. `compileall -q app tests` e `pip check` passaram. Ruff não está instalado e nenhuma dependência foi adicionada. A demonstração executada em banco temporário terminou no tick 9: saúde 100, energia 98,5, fome 9, sede 11,25; nove eventos fisiológicos/de recursos foram persistidos, incluindo consumo de água/alimento e descanso, cujo consumo de recurso é corretamente zero. A revisão independente aprovou a disponibilidade de `wait` quando incapacitada, limpeza de barras em snapshots inativos, contexto JSON sem duplicação/truncamento e retenção do evento biológico mais recente. A correção concorrente SQLite e rollback v7→v8 permanecem cobertos pela suíte. O Godot 4.4 foi validado visualmente com cenário biológico, barras e recursos, eventos ao vivo e restauração por snapshot após reconexão; o viewer não inicia ciclos ao conectar. O listener temporário mock foi encerrado e a porta 8000 confirmou conexão recusada. Nenhuma chamada real à NVIDIA foi feita; nenhum banco histórico foi alterado. A baseline inicial também revelou uma falha de inicialização concorrente do schema SQLite, corrigida com espera curta para `SQLITE_BUSY/LOCKED` antes de alterar `journal_mode`.
