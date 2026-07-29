# Godot Agent SDK

## Cel

Celem projektu jest stworzenie warstwy pośredniej między grą zbudowaną w Godot Engine a agentem LLM, który potrafi:

- uruchamiać grę,
- rozpoczynać nową rozgrywkę,
- odczytywać stan gry,
- wykonywać akcje,
- obserwować rezultat,
- robić zrzuty ekranu,
- wykrywać błędy,
- modyfikować kod i ponawiać test.

Najlepsze rozwiązanie łączy dwa kanały sprzężenia zwrotnego:

1. **Kanał logiczny** — stabilne API zwracające stan gry i przyjmujące komendy.
2. **Kanał wizualny** — screenshoty oraz sterowanie myszką i klawiaturą do testowania interfejsu.

Sam obraz jest zbyt zawodny do testowania logiki. Samo API nie wykryje błędów wizualnych. Połączenie obu podejść daje agentowi pełny obraz sytuacji.

---

## Architektura

```text
Agent LLM / Codex
        |
        v
Orchestrator testów
        |
        +----------------------+
        |                      |
        v                      v
Game Control API         Visual Control
WebSocket / TCP / HTTP   Screenshot / Mouse / Keyboard
        |                      |
        +----------+-----------+
                   |
                   v
             Godot Engine
                   |
                   v
       Stan gry, zdarzenia, logi
```

### Główne komponenty

#### 1. Godot Agent Plugin

Plugin uruchamiany razem z grą. Odpowiada za:

- udostępnienie API,
- serializację stanu gry,
- wykonywanie komend,
- zbieranie logów,
- wykonywanie screenshotów,
- raportowanie błędów,
- obsługę trybu testowego.

#### 2. Orchestrator

Proces zewnętrzny, najlepiej napisany w Pythonie albo TypeScript.

Odpowiada za:

- uruchomienie Godota,
- połączenie z API gry,
- przekazywanie komend agenta,
- zapisywanie historii,
- porównywanie wyniku z oczekiwaniami,
- restart gry po awarii,
- przekazywanie raportu do agenta LLM.

#### 3. Adapter LLM

Warstwa udostępniająca narzędzia agentowi, np. przez MCP.

Przykładowe narzędzia:

- `start_game`
- `reset_game`
- `get_game_state`
- `get_available_actions`
- `execute_action`
- `take_screenshot`
- `get_logs`
- `wait_for_event`
- `assert_state`
- `stop_game`

---

## Kanał logiczny

Kanał logiczny powinien używać danych strukturalnych. Dla gry planszowej może to być JSON.

### Przykładowy stan gry

```json
{
  "game_id": "test-001",
  "phase": "player_turn",
  "turn": 4,
  "active_player": "white",
  "board": {
    "width": 8,
    "height": 8
  },
  "pieces": [
    {
      "id": "white_1",
      "type": "pawn",
      "owner": "white",
      "position": {"x": 2, "y": 3},
      "selected": false
    },
    {
      "id": "black_1",
      "type": "pawn",
      "owner": "black",
      "position": {"x": 5, "y": 6},
      "selected": false
    }
  ],
  "available_actions": [
    {
      "action": "move_piece",
      "piece_id": "white_1",
      "targets": [
        {"x": 2, "y": 4},
        {"x": 3, "y": 4}
      ]
    }
  ],
  "last_events": [
    {
      "type": "piece_moved",
      "piece_id": "black_1",
      "from": {"x": 5, "y": 7},
      "to": {"x": 5, "y": 6}
    }
  ]
}
```

### Przykładowa komenda

```json
{
  "request_id": "req-102",
  "command": "move_piece",
  "parameters": {
    "piece_id": "white_1",
    "target": {"x": 2, "y": 4}
  }
}
```

### Przykładowa odpowiedź

```json
{
  "request_id": "req-102",
  "success": true,
  "events": [
    {
      "type": "piece_moved",
      "piece_id": "white_1",
      "from": {"x": 2, "y": 3},
      "to": {"x": 2, "y": 4}
    },
    {
      "type": "opponent_move_started"
    }
  ]
}
```

---

## Game Intention API

Agent nie powinien znać wszystkich szczegółów implementacyjnych gry. Zamiast surowych nazw węzłów i metod warto wystawić API intencji.

Zamiast:

```text
click_node("/root/Main/Board/Grid/Cell_2_4")
```

lepiej:

```text
move_piece("white_1", {"x": 2, "y": 4})
```

Dzięki temu testy nie psują się po zmianie struktury sceny.

### Minimalny zestaw intencji

```text
new_game()
reset_game()
get_state()
get_available_actions()
select_piece(piece_id)
move_piece(piece_id, target)
end_turn()
wait_for_event(event_type, timeout)
take_screenshot()
get_logs()
```

---

## Kanał wizualny

Kanał wizualny służy do sprawdzania tego, czego nie widać w API:

- czy pionek jest rzeczywiście widoczny,
- czy znajduje się we właściwym miejscu,
- czy przycisk nie jest zasłonięty,
- czy tekst mieści się w polu,
- czy animacja się zakończyła,
- czy interfejs reaguje na kliknięcie,
- czy ekran błędu jest czytelny.

### Dostępne mechanizmy

1. Screenshot z poziomu Godota.
2. Screenshot całego okna systemowego.
3. Sterowanie myszką i klawiaturą przez zewnętrzne narzędzie.
4. Analiza obrazu przez model multimodalny.
5. Porównanie obrazu z obrazem referencyjnym.

### Zalecenie

Testuj logikę przez API. Testuj UI przez rzeczywiste kliknięcia i screenshoty.

Nie każ agentowi zgadywać stanu planszy wyłącznie na podstawie pikseli, jeżeli gra może zwrócić ten stan jako JSON.

---

## Przykładowy serwer w Godot

Poniższy szkic pokazuje ogólną ideę. Szczegóły zależą od wersji Godota i wybranego transportu.

```gdscript
extends Node

var peer := WebSocketMultiplayerPeer.new()

func _ready() -> void:
    var error := peer.create_server(9080)
    if error != OK:
        push_error("Nie udało się uruchomić serwera testowego")
        return

    multiplayer.multiplayer_peer = peer
    print("Godot Agent API działa na porcie 9080")

func _process(_delta: float) -> void:
    peer.poll()

func execute_command(command: Dictionary) -> Dictionary:
    var command_name := str(command.get("command", ""))

    match command_name:
        "get_state":
            return {
                "success": true,
                "state": build_game_state()
            }

        "new_game":
            GameManager.start_new_game()
            return {
                "success": true,
                "state": build_game_state()
            }

        "move_piece":
            var parameters: Dictionary = command.get("parameters", {})
            var piece_id := str(parameters.get("piece_id", ""))
            var target: Dictionary = parameters.get("target", {})

            var result := GameManager.move_piece(piece_id, target)

            return {
                "success": result,
                "state": build_game_state()
            }

        _:
            return {
                "success": false,
                "error": "unknown_command"
            }

func build_game_state() -> Dictionary:
    return GameManager.export_test_state()
```

W praktyce warto oddzielić transport od logiki. Serwer WebSocket powinien jedynie przekazywać dane do osobnego modułu `AgentBridge`.

---

## Przykładowy klient w Pythonie

```python
import asyncio
import json
from typing import Any

import websockets


async def send_command(command: dict[str, Any]) -> dict[str, Any]:
    uri = "ws://127.0.0.1:9080"

    try:
        async with websockets.connect(uri, open_timeout=5) as socket:
            await socket.send(json.dumps(command))
            response = await asyncio.wait_for(socket.recv(), timeout=10)
            return json.loads(response)
    except TimeoutError as exc:
        raise RuntimeError("Gra nie odpowiedziała w wymaganym czasie") from exc
    except OSError as exc:
        raise RuntimeError("Nie udało się połączyć z grą") from exc


async def main() -> None:
    response = await send_command({
        "request_id": "req-1",
        "command": "get_state",
        "parameters": {}
    })

    print(json.dumps(response, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
```

---

## Scenariusz testowy

Scenariusze powinny być przechowywane jako dane, a nie jako długi prompt.

```yaml
name: Ruch pionka i odpowiedź przeciwnika

steps:
  - action: new_game

  - action: assert_state
    expected:
      phase: player_turn
      active_player: white

  - action: move_piece
    parameters:
      piece_id: white_1
      target:
        x: 2
        y: 4

  - action: wait_for_event
    parameters:
      event_type: opponent_move_completed
      timeout_ms: 5000

  - action: assert_state
    expected:
      active_player: white

  - action: take_screenshot

  - action: assert_visual
    expected:
      description: >
        Biały pionek znajduje się na polu 2,4.
        Co najmniej jeden pionek czarnych zmienił pozycję.
        Interfejs nie zawiera okna błędu.
```

---

## Pętla pracy agenta

```text
1. Agent analizuje zadanie.
2. Agent modyfikuje kod.
3. Orchestrator uruchamia testy jednostkowe.
4. Orchestrator uruchamia Godota.
5. Agent rozpoczyna scenariusz.
6. Gra zwraca stan logiczny.
7. Agent wykonuje akcję.
8. Gra zwraca zdarzenia i nowy stan.
9. System wykonuje screenshot.
10. Agent porównuje wynik z oczekiwaniem.
11. W razie błędu agent pobiera logi.
12. Agent poprawia kod.
13. Test jest wykonywany ponownie.
```

Każda iteracja powinna mieć limit czasu i limit liczby prób. Bez tego agent może wejść w kosztowną, nieskończoną pętlę.

---

## Integracja z MCP

MCP może udostępnić agentowi narzędzia sterujące grą.

### Przykładowy zestaw narzędzi MCP

```json
[
  {
    "name": "godot_start",
    "description": "Uruchamia projekt Godot w trybie testowym"
  },
  {
    "name": "godot_get_state",
    "description": "Pobiera aktualny stan gry"
  },
  {
    "name": "godot_execute_action",
    "description": "Wykonuje akcję opisaną przez Game Intention API"
  },
  {
    "name": "godot_screenshot",
    "description": "Zapisuje screenshot aktualnego okna gry"
  },
  {
    "name": "godot_logs",
    "description": "Pobiera logi, ostrzeżenia i błędy"
  },
  {
    "name": "godot_stop",
    "description": "Zatrzymuje proces gry"
  }
]
```

Serwer MCP nie musi być częścią Godota. Może działać jako osobny proces, który:

- uruchamia edytor lub grę,
- komunikuje się z pluginem Godot,
- wykonuje screenshoty,
- steruje procesami,
- udostępnia agentowi bezpieczne narzędzia.

---

## Tryb headless

Tryb headless jest dobry dla:

- testów zasad gry,
- testów tur,
- testów AI przeciwnika,
- testów zapisu i odczytu,
- symulowania setek rozgrywek,
- testów regresji.

Nie wystarcza do pełnego testowania:

- layoutu,
- animacji,
- shaderów,
- reakcji kursora,
- skalowania interfejsu,
- problemów zależnych od sterownika graficznego.

Dlatego projekt powinien obsługiwać oba tryby:

```text
logic-test     -> headless
visual-test    -> normalne okno gry
full-scenario  -> API + normalne okno + screenshoty
```

---

## Rejestrowanie przebiegu

Każda sesja testowa powinna zapisywać artefakty:

```text
artifacts/
  run-2026-07-29-001/
    scenario.yaml
    commands.jsonl
    events.jsonl
    final-state.json
    godot.log
    screenshot-001.png
    screenshot-002.png
    report.md
```

Format JSON Lines ułatwia zapisywanie kolejnych komend i zdarzeń bez przepisywania całego pliku.

---

## Bezpieczeństwo

Tryb agenta powinien być dostępny wyłącznie w buildach developerskich.

Zalecenia:

- nasłuchiwanie tylko na `127.0.0.1`,
- losowy token sesji,
- lista dozwolonych komend,
- brak wykonywania dowolnego GDScriptu przesłanego przez sieć,
- limit rozmiaru wiadomości,
- timeout każdej komendy,
- możliwość awaryjnego zatrzymania gry,
- osobny katalog roboczy,
- blokada dostępu do sekretów i plików spoza projektu.

Nigdy nie wystawiaj debugowego API gry bezpośrednio do Internetu.

---

## Minimalne MVP

### Etap 1

- komenda `new_game`,
- komenda `get_state`,
- komenda `move_piece`,
- lista zdarzeń,
- logi,
- prosty klient w Pythonie.

### Etap 2

- uruchamianie i zatrzymywanie gry,
- screenshoty,
- scenariusze YAML,
- asercje stanu,
- raport Markdown.

### Etap 3

- sterowanie myszką i klawiaturą,
- analiza wizualna,
- MCP,
- automatyczna naprawa kodu przez agenta,
- testy w CI.

---

## Rekomendowana struktura repozytorium

```text
godot-agent-sdk/
  addons/
    godot_agent/
      plugin.cfg
      plugin.gd
      agent_bridge.gd
      state_exporter.gd
      command_router.gd
      screenshot_service.gd

  orchestrator/
    godot_process.py
    websocket_client.py
    scenario_runner.py
    assertions.py
    artifact_store.py

  mcp-server/
    server.py
    tools.py

  examples/
    board-game/

  scenarios/
    pawn-move.yaml

  docs/
    protocol.md
    security.md

  README.md
```

---

## Najważniejsze decyzje projektowe

1. Stan gry ma być deterministyczny i serializowalny.
2. Agent powinien wykonywać intencje, a nie manipulować węzłami sceny.
3. Logika i UI muszą być testowane osobno.
4. Każda akcja musi zwracać wynik, zdarzenia i nowy stan.
5. Test musi być odtwarzalny.
6. Screenshot jest dowodem wizualnym, ale JSON pozostaje źródłem prawdy dla logiki.
7. Agent nie powinien mieć możliwości wykonywania dowolnego kodu wewnątrz gry.
8. Wszystkie przebiegi testowe powinny zostawiać artefakty diagnostyczne.

---

## Wniosek

Najrozsądniejszym rozwiązaniem jest stworzenie uniwersalnego `Godot Agent SDK`, złożonego z:

- pluginu do Godota,
- strukturalnego Game Intention API,
- zewnętrznego orchestratora,
- systemu screenshotów i wejścia użytkownika,
- runnera scenariuszy,
- opcjonalnego serwera MCP.

Taka architektura pozwoli agentowi nie tylko pisać kod, ale również uruchamiać grę, wykonywać scenariusze, obserwować rezultaty i samodzielnie naprawiać wykryte problemy.
