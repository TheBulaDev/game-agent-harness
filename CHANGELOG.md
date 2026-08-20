# Changelog

## 0.3.1 — 2026-08-20

- Naprawia lifecycle `process_isolation: per_variant`: runner uruchamia wyłącznie
  świeżą sesję dla każdego wariantu, wykonuje cleanup adaptera przed close i
  zapisuje raport również po błędzie capture, apply lub rozłączeniu.

## 0.3.0 — 2026-08-20

- Dodaje VisualProbe V2 negocjowany przez `visual_probe.version: 2`, w tym
  manifestowe widoki, perspektywiczny `gameplay` i rzeczywistą projekcję obrazu.
- Rozszerza geometry snapshot o wersjonowane grupy `metrics` oraz asercje JSON
  Pointer, w tym jawny stan `unavailable`.
- Dodaje `process_isolation: per_variant`, metadane baseline per obraz i fixture
  V2 bez otwierania ścieżek kamery, NodePathów lub generycznych komend Godot.

## 0.2.0 — 2026-08-20

- Publikuje normatywny kontrakt VisualProbe V1 w schematach manifestu i wiadomości.
- Ustala dwufazowe capture (`agent_prepare_visual_capture` +
  `agent_read_visual_capture`) jako jedyne API capture V1.
- Dodaje limity żądań capture, ścisłe odpowiedzi oraz cleanup po błędzie,
  timeoutcie i rozłączeniu klienta.
- Dokumentuje format baseline i artefaktów, obsługiwane widoki oraz wyłączenie
  `gameplay` poza V1.
- Podnosi wersję pakietu `game-agent-harness` do 0.2.0.
