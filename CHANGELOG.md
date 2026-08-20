# Changelog

## 0.2.0 — 2026-08-20

- Publikuje normatywny kontrakt VisualProbe V1 w schematach manifestu i wiadomości.
- Ustala dwufazowe capture (`agent_prepare_visual_capture` +
  `agent_read_visual_capture`) jako jedyne API capture V1.
- Dodaje limity żądań capture, ścisłe odpowiedzi oraz cleanup po błędzie,
  timeoutcie i rozłączeniu klienta.
- Dokumentuje format baseline i artefaktów, obsługiwane widoki oraz wyłączenie
  `gameplay` poza V1.
- Podnosi wersję pakietu `game-agent-harness` do 0.2.0.
