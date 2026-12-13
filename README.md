# Project Vulpes

**Artificial Life Simulation**

Project Vulpes é um projeto experimental de vida artificial. Uma raposa virtual percebe partes do ambiente, escolhe objetivos e ações, recebe resultados calculados pelo backend e acumula experiências. O projeto combina uma simulação autoritativa em Python com um mundo tridimensional e um Observatório Cognitivo nativo no Godot 4.4.

> **Estado:** projeto em desenvolvimento. As imagens e o vídeo abaixo documentam etapas e execuções específicas; não representam uma afirmação de consciência, inteligência geral ou autonomia irrestrita.

## Demonstração

Clique na capa para abrir o vídeo da demonstração cognitiva real supervisionada:

<a href="artifacts/social-media/linkedin/current-stage/project-vulpes-linkedin-final.mp4">
  <img src="artifacts/social-media/linkedin/current-stage/project-vulpes-linkedin-thumbnail.png" alt="Assistir à demonstração cognitiva do Project Vulpes" width="900">
</a>

O vídeo tem 71 segundos, 1920 × 1080, 30 FPS e formato H.264. Ele foi montado a partir de uma sessão real supervisionada com NVIDIA NIM. A sessão registrou decisões aceitas e rejeitadas e deslocamentos; **não** demonstrou consumo de alimento ou água, investigação bem-sucedida, descoberta consolidada ou aprendizado generalizável. A publicação permanece sujeita à aprovação humana final. Mais detalhes no [relatório de produção](artifacts/social-media/linkedin/current-stage/rap-media-004-production-report.md).

O GitHub exibe a capa no README, mas não reproduz este MP4 inline. [Baixar o vídeo](https://raw.githubusercontent.com/EmanuelFHX/project-vulpes/main/artifacts/social-media/linkedin/current-stage/project-vulpes-linkedin-final.mp4) ou abra a capa e use **View raw** na página do arquivo.

## Imagens do projeto

### O mundo tridimensional

Panorama da composição atual, com floresta, montanhas, rio e lago:

![Vista panorâmica do mundo 3D do Project Vulpes](artifacts/social-media/ecosystem/01-visao-geral.png)

### A raposa no ambiente

Registro visual da raposa no cenário. Esta captura ilustra o modelo e o ambiente; isoladamente, não é evidência de decisão cognitiva ou interação funcional.

![Raposa virtual no ambiente tridimensional](artifacts/social-media/ecosystem/09-raposa-no-ecossistema.png)

### Distribuição visual de entidades candidatas

![Vista aérea com categorias de entidades candidatas](artifacts/social-media/ecosystem/08-distribuicao-ecossistema.png)

Esta imagem é uma visualização de distribuição e inclui **candidatos**. A marcação visual não prova que uma entidade seja funcional, percebida pela raposa ou conhecida pelo agente.

### Um frame da demonstração cognitiva

![Frame da demonstração cognitiva real com o mundo Godot e o Observatório](artifacts/social-media/linkedin/current-stage/project-vulpes-linkedin-thumbnail.png)

O frame vem da sessão registrada no vídeo acima. A cena mostra a raposa, o mundo e informações apresentadas pelo Observatório; consulte o relatório de produção para os resultados efetivamente confirmados.

## Como o projeto funciona

- **Backend Python:** autoridade sobre estado da simulação, percepção, validação das decisões, ações e resultados.
- **Godot 4.4:** representação tridimensional, animações, câmeras e Observatório Cognitivo. O visualizador não decide nem altera por conta própria o estado do agente.
- **Comunicação local:** integração entre backend e Godot por WebSocket.
- **Persistência:** sessões e dados experimentais em SQLite, com bancos isolados para execuções descartáveis.
- **Providers:** modos offline/mock para validação. O provider real exige configuração, limites e autorização explícita por operação; credenciais não devem ser colocadas no README, em argumentos de linha de comando ou em registros.

O agente dispõe de percepção parcial. Elementos visíveis no mapa completo ou em imagens de diagnóstico não são automaticamente conhecidos pela raposa.

## Executar no Windows

Requisitos: Windows, o ambiente Python do projeto em `brain/.venv` e Godot 4.4. Se o launcher não localizar o Godot instalado, configure o caminho do executável nesta janela PowerShell:

```powershell
$env:RAPOSA_GODOT_EXE = 'C:\Caminho\Godot_v4.4-stable_win64.exe'
```

Para abrir o mundo visual independente:

```powershell
& .\brain\.venv\Scripts\python.exe .\brain\run_world_010.py --mode demo
```

Para iniciar uma existência **offline** com banco isolado e limites explícitos:

```powershell
& .\brain\.venv\Scripts\python.exe .\brain\run_world_010.py `
  --mode existence-offline `
  --database .\artifacts\project-vulpes\readme-demo.sqlite3 `
  --physiology-contract-version 3 `
  --cycles 100 `
  --max-total-cycles 1000 `
  --max-total-inferences 1000 `
  --port 8138
```

O modo acima não autoriza inferência real. Para retomar uma sessão offline, use o mesmo banco e informe o identificador da sessão:

```powershell
& .\brain\.venv\Scripts\python.exe .\brain\run_world_010.py `
  --mode existence-offline `
  --database .\artifacts\project-vulpes\readme-demo.sqlite3 `
  --resume-session <SESSION_ID> `
  --physiology-contract-version 3 `
  --cycles 100 `
  --max-total-cycles 1000 `
  --max-total-inferences 1000 `
  --port 8138
```

Substitua `<SESSION_ID>` pelo identificador emitido na criação. Não use o banco de uma existência real ou de um experimento histórico para demonstrações descartáveis. O launcher e suas opções estão documentados em [RAP-WORLD-010](docs/rap-world-010-estabilizacao-operacional.md).

## Testes

Com o ambiente virtual do projeto instalado:

```powershell
& .\brain\.venv\Scripts\python.exe -m pytest .\brain\tests -q
```

Consulte [validação e evidências](docs/knowledge/VALIDATION.md) para o escopo e as limitações dos resultados registrados. Os resultados históricos podem corresponder a versões anteriores do código.

## Documentação

- [Visão geral](docs/knowledge/PROJECT_OVERVIEW.md)
- [Estado atual](docs/knowledge/PROJECT_STATE.md)
- [Índice da documentação](docs/knowledge/INDEX.md)
- [Checklist de implementação V1.0](docs/project-vulpes-v1-implementation-checklist.md)
- [Relatório da demonstração cognitiva](artifacts/social-media/linkedin/current-stage/rap-media-004-production-report.md)

## Limites e autenticidade

Project Vulpes é um experimento de engenharia e vida artificial em desenvolvimento. A existência de módulos de memória, motivação ou adaptação não comprova, por si só, aprendizado generalizável, personalidade subjetiva ou consciência. Decisões do modelo podem ser rejeitadas pelo backend, e resultados só são considerados ocorridos quando confirmados pelo estado autoritativo da simulação.
