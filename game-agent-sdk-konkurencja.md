# Konkurencja i projekty badawcze dla Game Agent SDK

**Data weryfikacji:** 29 lipca 2026

## Wniosek

Nie ma obecnie jednego powszechnie przyjętego narzędzia, które łączy:

1. zmianę kodu przez agenta LLM,
2. uruchomienie gry,
3. wykonywanie scenariuszy domenowych,
4. odczyt strukturalnego stanu gry,
5. input oraz screenshoty,
6. automatyczną ocenę wyniku,
7. poprawę kodu i ponowienie testu,
8. wspólny interfejs dla Godota, Unity i Unreal Engine.

Jednak duża część potrzebnych klocków już istnieje. Najbliższe technicznie są **EasyTestBridge** i **godot-e2e**. Najbliższy projekt badawczy to **AutoUE**, a najlepszym potwierdzeniem potrzeby runtime feedbacku są **GameCraft-Bench** i **GameDevBench**.

Brutalnie: pomysł nie jest nowy jako zbiór funkcji. Nowością może być dopiero spójny, wielosilnikowy standard **Game Intention API**.

---

## Nasze rozwiązanie referencyjne

Robocza nazwa: **Game Agent SDK**.

Zakładane elementy:

- adaptery Godot, Unity i Unreal,
- bridge działający wewnątrz uruchomionej gry,
- strukturalny stan gry,
- katalog dostępnych akcji,
- scenariusze testowe,
- asercje logiczne i wizualne,
- screenshoty, logi i zdarzenia,
- tryb headless oraz tryb renderowany,
- integracja przez MCP lub CLI,
- kontrolowana pętla automatycznej naprawy kodu.

Przykład akcji domenowej:

```json
{
  "action": "move_piece",
  "piece_id": "white_1",
  "target": {"x": 2, "y": 4}
}
```

To jest stabilniejsze niż sterowanie pikselami albo bezpośrednie odwołania do drzewa sceny.

---

## Macierz porównawcza

| Rozwiązanie | Silnik | Editor | Runtime | Stan | Input | Screenshot | Test runner | Game Intention API | Typ |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| EasyTestBridge | Godot | Nie | Tak | Tak | Tak | Tak | Tak | Nie | Biblioteka |
| godot-e2e | Godot | Nie | Tak | Przez węzły i metody | Tak | Tak | pytest | Nie | Biblioteka |
| Coding-Solo Godot MCP | Godot | Tak | Częściowo | Ograniczony | Ograniczony | Częściowo | Ograniczony | Nie | MCP |
| Funplay MCP | Godot | Tak | Tak | Runtime inspection | Częściowo | Częściowo | Walidacja runtime | Nie | MCP |
| Godot AI / hi-godot | Godot | Tak | Częściowo | Inspekcja projektu | Ograniczony | Tak | Walidacja | Nie | MCP |
| Oficjalny Unity MCP | Unity | Tak | Głównie editor | Projekt i scena | Ograniczony | Nie jest celem | Automatyzacja | Nie | Oficjalne MCP |
| CoplayDev Unity MCP | Unity | Tak | Ograniczony | Scena i zasoby | Ograniczony | Rozszerzalne | Automatyzacja | Nie | MCP OSS |
| IvanMurzak Unity MCP | Unity | Tak | Tak | Editor i runtime | Częściowo | Częściowo | Narzędzia runtime | Nie | MCP OSS |
| Oficjalny Unreal MCP | Unreal | Tak | Częściowo | Obiekty UE | Częściowo | Rozszerzalne | Automation Tests | Nie | Oficjalne MCP |
| AutoUE | Unreal | Tak | Tak | Wewnętrzny model | Komendy testowe | Tak | Play-testing | Nie jako standard | Badania |
| GameCraft-Bench | Godot | Nie jest celem | Tak | Ślady interakcji | Replay | Tak | Verifier | Nie | Benchmark |
| GameDevBench | Godot | Częściowo | Tak | Zależnie od zadania | Tak | Obraz i wideo | Tak | Nie | Benchmark |
| GameEngineBench | Unreal | Nie jest celem | Tak | Testy behawioralne | Zależnie od zadania | Nie jest celem | Tak | Nie | Benchmark |
| RippleGUItester | GUI, także Godot | Nie | Tak | Głównie GUI | Tak | Tak | Generowane scenariusze | Nie | Badania |
| **Game Agent SDK** | Wiele | Opcjonalnie | **Tak** | **Tak** | **Tak** | **Tak** | **Tak** | **Tak** | Projekt docelowy |

---

## Narzędzia Godot

### EasyTestBridge

Najbliższy konkurent dla runtime bridge'a. Działa jako singleton w grze Godot 4 C# i oferuje:

- WebSocket i HTTP,
- zdalną inspekcję,
- wyszukiwanie węzłów i odczyt właściwości,
- symulowanie inputu,
- screenshoty,
- logi i metryki,
- wbudowany test runner.

**Przewaga:** już realizuje znaczną część warstwy technicznej.

**Braki:** jest związany z Godotem i C#, nie definiuje domenowych akcji gry, wspólnego formatu scenariuszy ani pętli autonomicznej naprawy.

**Ocena:** 9/10 jako fundament MVP dla Godota.

Źródła:

- https://github.com/VOID-VVK/EasyTestBridge
- https://godotengine.org/asset-library/asset/4834

### godot-e2e

Framework E2E w Pythonie i pytest. Testy uruchamiają prawdziwy proces gry i komunikują się z nim przez localhost TCP.

Obsługuje:

- uruchamianie i restart projektu,
- input,
- inspekcję i zmianę węzłów,
- wywoływanie metod,
- oczekiwanie na klatki i zmiany scen,
- screenshoty przy błędach,
- przechwytywanie logów.

**Przewaga:** bardzo dobry orchestrator testów i naturalna integracja z CI.

**Braki:** operuje na API Godota, a nie na samoopisującym się modelu semantycznym gry.

**Ocena:** 9/10 jako runner E2E.

Źródła:

- https://github.com/RandallLiuXin/godot-e2e
- https://forum.godotengine.org/t/godot-e2e-out-of-process-e2e-testing-for-godot-using-python-and-pytest/141476

### Coding-Solo Godot MCP

Pozwala agentowi uruchamiać edytor i projekt, kontrolować proces oraz czytać debug output.

**Przewaga:** prosty feedback loop dla agenta.

**Braki:** nacisk na proces developerski, brak modelu stanu konkretnej gry, scenariuszy domenowych i asercji.

Źródło:

- https://github.com/Coding-Solo/godot-mcp

### Funplay MCP for Godot

Plugin lokalnego serwera MCP dla Godota 4.2+, obsługujący GDScript i Godot .NET. Deklaruje edycję projektu, runtime inspection i runtime validation.

**Przewaga:** szersza automatyzacja i dostęp do działającego projektu.

**Braki:** nadal steruje Godotem, nie definiuje wielosilnikowego kontraktu semantycznego gry.

Źródła:

- https://store.godotengine.org/asset/funplay/funplay-godot-mcp/
- https://github.com/FunplayAI/funplay-godot-mcp

### Godot AI / hi-godot

Rozbudowany serwer MCP do tworzenia scen, edycji węzłów, skryptów, UI, materiałów, animacji oraz wykonywania screenshotów i walidacji.

**Przewaga:** szeroki zakres operacji edytorowych.

**Braki:** runtime gameplay testing nie jest centralnym modelem; brak Game Intention API.

Źródła:

- https://github.com/hi-godot/godot-ai
- https://godotengine.org/asset-library/asset/5050

### GDSnap

Biblioteka screenshot testingu. Zapisuje obraz referencyjny i porównuje go z kolejnym wykonaniem.

To nie jest konkurent całego systemu, ale dobry komponent warstwy regresji wizualnej.

Źródło:

- https://github.com/Nokorpo/GDSnap

---

## Unity

### Oficjalny Unity MCP

Oficjalne narzędzie Unity łączy agentów LLM z edytorem i automatyzuje zarządzanie projektem, scenami, zasobami oraz kodem.

**Przewaga:** oficjalne wsparcie, duży ekosystem, stabilniejsza ścieżka integracji.

**Braki:** obiektem sterowania pozostaje głównie edytor; nie ma wspólnego gameplay state ani wielosilnikowego Game Intention API.

Źródła:

- https://docs.unity3d.com/Packages/com.unity.ai.assistant@2.0/manual/unity-mcp-overview.html
- https://unity.com/blog/unity-ai-mcp-how-to-get-started
- https://unity.com/features/ai

### CoplayDev Unity MCP

Popularny open-source'owy bridge do scen, GameObjectów, zasobów i skryptów.

**Przewaga:** społeczność i szeroka automatyzacja edytora.

**Braki:** nie jest frameworkiem autonomicznego testowania gameplayu.

Źródło:

- https://github.com/CoplayDev/unity-mcp

### IvanMurzak Unity MCP

Istotny konkurent, ponieważ deklaruje obsługę edytora i skompilowanej gry, w tym runtime debugging i interakcję.

**Przewaga:** bliżej runtime bridge'a niż typowe MCP-y.

**Braki:** nadal związany z Unity; brak przenośnego modelu scenariuszy i semantyki gry.

Źródło:

- https://github.com/IvanMurzak/Unity-MCP

---

## Unreal Engine

### Oficjalny Unreal MCP

Epic udostępnia MCP osadzony w procesie Unreal Editor. Agent może tworzyć aktorów, konfigurować oświetlenie i materiały, inspekcjonować Slate UI oraz uruchamiać Automation Tests. Narzędzia można rozszerzać.

**Przewaga:** oficjalne wsparcie i dostęp do frameworka automatyzacji.

**Braki:** jest to API narzędzi Unreal, nie wspólny model funkcji konkretnej gry.

Źródło:

- https://dev.epicgames.com/documentation/unreal-engine/unreal-mcp-in-unreal-editor

### Społecznościowe Unreal MCP

Przykłady:

- https://github.com/chongdashu/unreal-mcp
- https://github.com/kvick-games/UnrealMCP
- https://github.com/remiphilippe/mcp-unreal
- https://github.com/flopperam/unreal-engine-mcp

Konkurencja jest duża na poziomie „agent steruje Unrealem”, ale nadal słaba na poziomie „agent rozumie funkcję gry przez stabilny kontrakt domenowy”.

---

## Projekty badawcze

### AutoUE

**Automated Generation of 3D Games in Unreal Engine via Multi-Agent Systems**

System wieloagentowy generujący kompletne gry 3D w Unreal. Obejmuje generowanie scen, kodu gameplay, wiedzę o narzędziach Unreal przez RAG i automatyczny play-testing z runtime test commands.

**Znaczenie:** najbliższy projekt badawczy, bo nie kończy na wygenerowaniu kodu.

**Różnica:** AutoUE jest konkretnym pipeline'em dla Unreal. Game Agent SDK ma być ogólną infrastrukturą i standardem.

Źródła:

- https://arxiv.org/abs/2603.07106
- https://github.com/Pluto156/AutoUE

### GameCraft-Bench

Benchmark dla agentów tworzących kompletne gry w Godot 4:

- 140 zadań,
- 15 rodzin gier,
- odtwarzalne ślady interakcji,
- verifier uruchamiający grę,
- dowody gameplay i ocena multimodalna.

Najlepszy raportowany wynik: **41,46%**.

**Znaczenie:** pokazuje, że sama poprawność kodu nie wystarcza. Trzeba uruchomić grę, odtworzyć interakcję i ocenić rzeczywisty rezultat.

Źródła:

- https://arxiv.org/abs/2606.17861
- https://github.com/FreedomIntelligence/gamecraft-bench
- https://tongxuluo.github.io/gamecraft-bench-website/

### GameDevBench

Benchmark 132 zadań developerskich w Godot, obejmujących kod, sceny, sprite'y, animacje i shadery.

Najlepszy agent rozwiązał **54,5%** zadań. Feedback obrazowy i wideo zwiększał skuteczność; w jednym przypadku wynik wzrósł z **33,3% do 47,7%**.

**Znaczenie:** potwierdza wartość wizualnego sprzężenia zwrotnego.

Źródło:

- https://arxiv.org/abs/2602.11103

### GameEngineBench

Benchmark agentów modyfikujących C++ w realnych projektach Unreal Engine 5:

- 110 zadań,
- 9 repozytoriów,
- gameplay, multiplayer, AI, UI, persistence, XR i rendering,
- kompilacja oraz testy behawioralne.

Najlepszy wynik: **55,5% pass@1**.

**Znaczenie:** pokazuje trudność pracy agentów w rzeczywistych, stanowych środowiskach runtime.

Źródło:

- https://arxiv.org/abs/2607.03525

### RippleGUItester

System generuje scenariusze na podstawie zmian kodu, wykonuje testy przed i po zmianie oraz porównuje GUI multimodalnie. Był oceniany między innymi na Godot.

**Znaczenie:** bliski odpowiednik wizualnej części naszego systemu, ale dla ogólnych aplikacji GUI, nie semantyki gameplayu.

Źródło:

- https://arxiv.org/abs/2603.03121

---

## Czego nadal brakuje

### Samoopisujący się model gry

```json
{
  "actions": [
    {
      "name": "move_piece",
      "parameters": {
        "piece_id": "string",
        "target": "board_position"
      },
      "preconditions": [
        "piece.owner == active_player",
        "target in piece.legal_moves"
      ],
      "effects": [
        "piece.position = target",
        "event: piece_moved"
      ]
    }
  ]
}
```

### Wspólny format scenariuszy

```yaml
scenario: pawn_move_and_opponent_response

given:
  - new_game

when:
  - move_piece:
      piece_id: white_1
      target: [2, 4]

then:
  - state:
      pieces.white_1.position: [2, 4]
  - event:
      type: opponent_move_completed
      timeout_ms: 5000
  - visual:
      no_error_dialog: true
```

### Rozdzielenie źródeł prawdy

- JSON/state API — logika,
- screenshot lub wideo — prezentacja,
- logi — błędy techniczne,
- scenariusz — oczekiwane zachowanie.

### Przenośność

Agent powinien widzieć wspólny zestaw:

```text
start_game
reset_game
get_state
list_actions
perform_action
wait_for_event
capture_frame
get_logs
```

Adapter tłumaczy to na Godota, Unity albo Unreal.

---

## Zalecana strategia

### Etap 1 — MVP Godot

Nie budować wszystkiego od zera. Połączyć lub skopiować wzorce z:

- EasyTestBridge — runtime bridge,
- godot-e2e — Python, pytest i orchestrator,
- GDSnap — regresja wizualna,
- Godot MCP — komunikacja agenta z edytorem.

Dodać własne:

- Game Intention API,
- manifest stanu i akcji,
- scenariusze YAML,
- event stream,
- raporty,
- adapter MCP.

### Etap 2 — pętla agenta

Dodać:

- automatyczne uruchamianie i zatrzymywanie,
- wykrywanie crashy,
- screenshoty i logi,
- patchowanie kodu,
- retry,
- rollback,
- limity czasu i liczby iteracji.

### Etap 3 — Unity

Oprzeć adapter na oficjalnym Unity MCP lub IvanMurzak Unity MCP, ale runtime component powinien implementować ten sam kontrakt co Godot.

### Etap 4 — Unreal

Użyć oficjalnego Unreal MCP, Automation Framework i własnego runtime subsystemu.

---

## Ocena końcowa

### Najgroźniejszy konkurent techniczny

**EasyTestBridge + godot-e2e użyte razem.**

Dają runtime, input, stan, screenshoty, logi, test runner, Python i CI. Brakuje im głównie semantyki domenowej, niezależności od silnika oraz pętli naprawczej LLM.

### Najgroźniejszy konkurent platformowy

**Oficjalne MCP-y Unity i Unreal.**

Mają przewagę dystrybucji, dokumentacji i dostępu do wewnętrznych API silnika. Mogą szybko dobudować runtime testing.

### Najbliższy konkurent badawczy

**AutoUE.**

Ma generowanie, agentów i play-testing, ale nie jest ogólnym standardem.

### Najlepsze potwierdzenie potrzeby

**GameCraft-Bench i GameDevBench.**

Pokazują, że runtime verification oraz feedback wizualny są niezbędne.

---

## Korekta wcześniejszego stwierdzenia

Zdanie „nie ma takiego narzędzia” było zbyt kategoryczne.

Precyzyjnie:

- nie ma jednego, powszechnie przyjętego i wielosilnikowego standardu realizującego całość,
- EasyTestBridge i godot-e2e pokrywają dużą część runtime feedback loop,
- AutoUE obejmuje generowanie i play-testing,
- GameCraft-Bench ma interakcyjną weryfikację uruchomionej gry,
- przewaga nowego projektu musi wynikać ze standaryzacji, semantyki domenowej i integracji między silnikami.

Najlepsze pozycjonowanie projektu:

> Standard testowania i rozwijania działających gier przez agentów AI, niezależny od silnika.

Nie warto pozycjonować go jako kolejnego „MCP dla Godota”. Tego jest już dużo.
