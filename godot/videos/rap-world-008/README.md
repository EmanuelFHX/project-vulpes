# Vídeos de demonstração RAP-WORLD-008

Três capturas reais do Godot 4.4, renderer Compatibility, 1280×720, 30 fps, H.264, sem áudio:

1. `01-ciclo-dia-noite.mp4` — vista aérea do mapa; percorre continuamente 00:00–23:59 em 36 s.
2. `02-animacoes-raposa.mp4` — bancada neutra com os 12 clipes importados, identificados na tela; 27 s.
3. `03-raposa-integrada-no-mapa.mp4` — raposa caminha pela clareira em percurso explícito de demonstração; 47 s. Não há conexão com o backend.

Durante a revisão do terceiro vídeo foram corrigidos o eixo dianteiro no pivô corporal (`Vector3.BACK` para `Vector3.FORWARD` em `FoxMovementController3D.gd`) e o acompanhamento para posicionar a câmera atrás do rumo em `SimulationCameraController3D.gd`. O backup anterior está em `backups/RAP-WORLD-008-video-fix-pre-change/`. Validações 007C, 007E e 008 passaram após as correções.

Os scripts reprodutíveis de captura estão em `godot/tests/capture_video_rap008_*.gd`. Os MP4 foram codificados de AVI intermediário com o encoder H.264 já disponível no ambiente.
