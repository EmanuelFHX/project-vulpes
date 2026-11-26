# RAP-007A — Protótipo visual 3D com Godot 4

Este projeto Godot apresenta uma reprodução visual, somente leitura, da sessão **E-003-phase-B**. Ele não inicia o backend, não executa ações, não altera o SQLite e não faz inferência. Os ciclos e as percepções são exportados dos registros existentes; geometrias simples representam a clareira para fins de visualização.

## Requisitos

- Godot 4.3 ou superior (projeto em formato Godot 4).
- Python do ambiente do backend, apenas para regenerar o JSON.

## Gerar/atualizar o replay

Na raiz do projeto, execute:

```powershell
brain\.venv\Scripts\python.exe brain\app\experiments\godot_replay_export.py
```

O comando é somente leitura quanto a `data/experiments/E-003-phase-B.sqlite3` e grava `godot/data/e003_phase_b_replay.json`. O exportador valida a sessão, os três ciclos e as três tentativas já registradas. Ele não importa a configuração NVIDIA nem instancia um provedor.

## Abrir a visualização

Abra `godot/project.godot` no Godot Manager e pressione **F6/F5 (Executar projeto)**. Ou, se `godot` estiver no `PATH`:

```powershell
godot --path godot
```

Use **Iniciar** para reprodução temporizada (um ciclo a cada cinco segundos), **Pausar**, **Avançar ciclo** para inspeção passo a passo e **Reiniciar** para voltar ao estado inicial.

## Fidelidade e limites

- A linha do tempo, posições da raposa, percepções e descoberta de basalto vêm dos ciclos, eventos e descobertas persistidos no SQLite.
- O mapeamento espacial é Python `(x, y)` → Godot `(x, z)`; a altura Godot `y` é apenas apresentação.
- A pedra, árvore, moita e estrutura são malhas primitivas. A estrutura aparece como contexto visual; não significa que tenha sido percebida nesta sessão. Não há física 3D nem novo cálculo de visão.
- O personagem provisório tem translação interpolada e indicações visuais de aproximação, inspeção e observação; não contém comportamento autônomo.
- As etiquetas são ativadas a partir das listas perceptivas da sessão. A descrição “basalto” só aparece no registro posterior à inspeção.
- Esta é uma reprodução auditável, não uma simulação interativa conectada ao backend e nem uma representação de estado oculto do mundo.
- A cena foi validada visualmente no Godot 4.4; a orientação da câmera foi corrigida para ser definida após a inserção da câmera na árvore de cena.

## Verificações desta implementação

- Testes novos do exportador: **4 aprovados**; cobrem leitura sem escrita, ordenação/posições, rejeição de histórico incompleto e vínculo da descoberta ao evento de origem.
- `compileall brain\app brain\tests`: aprovado.
- Exportação do banco E-003: três ciclos na ordem `approach → inspect → observe`; descoberta do basalto somente no segundo ciclo. Hash SHA-256 do SQLite permaneceu igual antes e depois.
- Diagnóstico do bloqueio assíncrono: o sandbox restringia sockets de loopback. O event loop do Python cria um self-pipe/socketpair; com esse recurso bloqueado, testes que usam serviços locais ficavam pendentes. A execução local autorizada, com loopback, completou sem alterar os testes. A evidência aponta para restrição de ambiente, não para incompatibilidade atribuída ao Python 3.14.
- Ambiente: Python 3.14.6, pytest 8.4.2, pytest-asyncio 0.26.0, aiosqlite 0.22.1 e anyio 4.16.0.
- Suíte completa (`brain/tests`): **112 passaram**, em 5,73 s; 712 avisos de depreciação relacionados a APIs de política do pytest-asyncio, com remoção prevista para Python 3.16.
- Testes dirigidos do exportador, cognição e E-003 Fase B (mocks): **21 passaram**. Testes do exportador: **4 passaram**.
- `pip check`: sem dependências quebradas. Nenhuma chamada NVIDIA foi realizada pelos testes.
- Godot 4.4.stable abriu e executou `godot/project.godot` no runtime gráfico. Foram verificados carregamento, sequência dos três ciclos, deslocamento após `approach`, descoberta de basalto somente no ciclo 2 e ausência de nova descoberta no ciclo 3. Iniciar, Avançar ciclo, Pausar/Reproduzir e Reiniciar foram exercitados. A validação reportada é visual pela GUI; não foi executado headless.
- Correção visual: `Camera3D.look_at()` agora ocorre depois de `add_child()`, corrigindo o enquadramento da câmera. O intervalo de reprodução foi ajustado para facilitar a observação.
- Integridade: hash SHA-256 do banco E-003 Fase B permaneceu `0d42fa7d0a02f5d9230a499fc82772f0882285caf93b93d11c294d393de2ba34`. O replay só exibe registros existentes; não executa ações cognitivas nem se conecta ao backend. Nenhuma chave foi exibida e nenhuma chamada NVIDIA ocorreu.
- Limitação visual restante: cenário composto por primitivas, sem física ou navegação 3D.

## Validação RAP-007B.1 — integração ao vivo

O modo de replay local foi preservado e conferido novamente após reiniciar o visualizador. A integração ao vivo está documentada em [rap-007b1-live-websocket.md](rap-007b1-live-websocket.md). O teste visual usou exclusivamente o servidor de demonstração com provedor mock: três ciclos concluídos, sequência WebSocket final 16, aproximação da raposa e descoberta de basalto somente após a inspeção. A reconexão e o reinício do visualizador restauraram o snapshot da sessão com posição final e último ciclo; nenhuma ação foi repetida.

Essa validação RAP-007B.1 não modifica a auditoria histórica do E-003 Fase B. O estado da demonstração fica em um banco independente `data/experiments/RAP-007B1-live-demo.sqlite3`, e o servidor de demonstração não carrega `brain/.env` nem instancia o provedor NVIDIA.
