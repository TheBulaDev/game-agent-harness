# Technical Plan: VisualProbe dla oceny geometrii 3D

## 1. Business Summary

`game-agent-codex` sprawdza stan gry, wykonuje akcje domenowe i zapisuje screenshoty bieżącego viewportu. Brakuje mu powtarzalnych ujęć modeli, danych o siatkach i porównań wizualnych. VisualProbe rozszerzy harness o kontrolowaną inspekcję geometrii 3D bez udostępniania dowolnych wywołań w drzewie Godota.

Pierwsza wersja ma obsługiwać dwa zadania:

- ocenę geometrii na podstawie ujęć ortograficznych, masek i metryk siatki;
- wsparcie projektowania przez szybkie porównanie jawnie zarejestrowanych wariantów parametrów.

Automatyczne metryki pozostaną deterministyczne. Subiektywna punktacja, np. 8/10, będzie opcjonalną oceną wykonywaną poza rdzeniem harnessu na podstawie raportu i obrazów.

## 2. Requirements and Acceptance-Criteria Mapping

| Wymaganie | Kryterium akceptacji |
|---|---|
| Powtarzalne ujęcia modelu | Scenariusz zapisuje przód, bok, tył i górę w tej samej rozdzielczości, projekcji i skali kadru. |
| Izolacja geometrii | Ujęcie może ukryć HUD, świat i materiały niebędące częścią celu. Stan gry wraca do poprzedniej wartości po wykonaniu kroku. |
| Inspekcja siatki | Raport zawiera AABB, liczbę instancji, powierzchni, materiałów, wierzchołków i trójkątów oraz listę ostrzeżeń. |
| Diagnostyka renderu | Harness zapisuje render finalny, sylwetkę, depth, normal i object ID dla zadanych ujęć. |
| Porównanie z baseline | Scenariusz porównuje sylwetkę, obrys, zajętość kadru i środek bryły z baseline zapisanym w workspace. |
| Bezpieczny interfejs | Scenariusze wskazują wyłącznie nazwy celów i parametrów z manifestu. Nie przekazują ścieżek węzłów ani nazw metod. |
| Raport dla Codex | Artefakty zawierają contact sheet, `geometry.json`, `visual-metrics.json`, `visual-diff.json` i `visual-report.md`. |
| Dostęp przez MCP | Klient może uruchomić scenariusz wizualny, odczytać raport i pobrać pojedynczy obraz z katalogu artefaktów. |
| Kompatybilność | Dotychczasowe scenariusze protokołu 0.1.0 przechodzą bez zmian, gdy gra nie deklaruje VisualProbe. |
| Warianty modelu | Harness może ustawić tylko parametry nazwane w manifeście, wyrenderować warianty i przywrócić wartości początkowe. |

Poza zakresem pierwszej wersji są generowanie siatki, skinning, automatyczna edycja sceny, ocena estetyczna przez model zewnętrzny oraz dowolne `set_property` i `call_method` dostępne z YAML lub MCP.

## 3. Verified Codebase Evidence

### 3.1 Existing Files and Symbols

- `orchestrator/game_agent_harness/scenario.py` definiuje typowane kroki scenariusza i parser `_parse_step()`. `CaptureStep` ma obecnie tylko `name`.
- `orchestrator/game_agent_harness/runner.py` zawiera `ScenarioRunner.run()` i rozdziela wykonanie kroków.
- `orchestrator/game_agent_harness/session.py` zawiera `GameAgentSession`, kontroluje `/root/GameAgent` i udostępnia `capture()` oparte na `godot-e2e`.
- `orchestrator/game_agent_harness/artifacts.py` tworzy bezpieczne ścieżki screenshotów i zapisuje raporty.
- `orchestrator/game_agent_harness/reporting.py` definiuje `RunReport` oraz skrócony raport Markdown.
- `orchestrator/game_agent_harness/mcp_server.py` publikuje `list_scenarios`, `run_scenario`, `soak_scenario` i `read_report`, ograniczając operacje do workspace.
- `protocol/` i `orchestrator/game_agent_harness/schemas/` przechowują dwie kopie schematów kontraktu 0.1.0.
- `examples/tactics_demo/addons/godot_e2e/command_handler.gd` potrafi wykonywać ogólne operacje na drzewie, lecz README świadomie nie wystawia ich przez CLI i MCP.
- `tests/python/test_scenario.py`, `test_session.py`, `test_artifacts.py` i `test_mcp_server.py` pokrywają parser, sesję, artefakty i granice MCP.

### 3.2 Existing Patterns to Reuse

- Projektowy autoload `/root/GameAgent` pozostaje jedyną granicą między scenariuszem i grą.
- Manifest ogłasza obsługiwane możliwości; obecne `capabilities` jest listą stringów.
- Każdy krok trafia do `commands.jsonl`, a wynik do katalogu jednego uruchomienia.
- Nazwy artefaktów przechodzą przez `_safe_name()` i nie mogą wyjść poza workspace.
- Runner klasyfikuje błąd scenariusza jako kod 1, a błąd kontraktu lub transportu jako kod 2.
- MCP używa tego samego `ScenarioRunner` co CLI.

### 3.3 Dependencies and Affected Interfaces

Nowe zależności runtime:

- `Pillow` do masek, contact sheet i podstawowych operacji obrazowych;
- `numpy` do metryk sylwetki, depth i object ID.

`scikit-image` nie jest potrzebne w pierwszej wersji. SSIM można dodać później jako zależność opcjonalną.

Interfejs `/root/GameAgent` otrzyma opcjonalne metody:

```text
agent_capture_visual(request: Dictionary) -> Dictionary
agent_inspect_geometry(request: Dictionary) -> Dictionary
agent_apply_visual_variant(request: Dictionary) -> Dictionary
agent_restore_visual_variant(token: String) -> Dictionary
```

Manifest otrzyma opcjonalne pole top-level `visual_probe`. Ma ono postać `{version: 1, targets: {...}}`; każdy cel deklaruje dozwolone widoki, passy, limity rozdzielczości i rejestr parametrów wariantów. Istniejące `capabilities` pozostaje listą stringów, więc nie zmienia semantyki protokołu 0.1.0. Brak `visual_probe` oznacza brak obsługi nowych kroków, nie błąd startu sesji.

`agent_capture_visual` przyjmuje wyłącznie nazwę celu, widoki, passy i rozdzielczość. Zwraca odpowiedź VisualProbe zawierającą metadane oraz PNG zakodowane base64, oznaczone deterministycznym kluczem `view-pass`; nie przyjmuje ani nie zwraca ścieżek hosta. Jeden obraz może mieć najwyżej 10 MB po dekodowaniu, a krok najwyżej 40 MB. Harness dekoduje wynik, sprawdza PNG i zapisuje go atomowo pod wcześniej przydzieloną nazwą w `visual/`. Depth jest 16-bitowym PNG w skali liniowej z metadanymi near/far, normal i object ID są bezstratnymi PNG, a silhouette jest maską 8-bitową.

## 4. Implementation Stages

### Stage 1: Kontrakt VisualProbe

Pliki:

- nowy `protocol/visual-probe.schema.json`;
- nowy `orchestrator/game_agent_harness/schemas/visual-probe.schema.json`;
- `protocol/manifest.schema.json`;
- `orchestrator/game_agent_harness/schemas/manifest.schema.json`;
- `orchestrator/game_agent_harness/protocol.py`;
- `tests/python/test_protocol.py`.

Zdefiniować:

- `visual_probe` w manifeście z wersją `1` i rejestrem nazwanych celów;
- listę dozwolonych widoków;
- tryby `beauty`, `silhouette`, `depth`, `normal`, `object_id`, `wireframe`;
- `geometry_snapshot` z metrykami i ostrzeżeniami;
- rejestr dozwolonych parametrów wariantów z typem, zakresem i wartością domyślną;
- stabilne błędy: `visual_probe_unavailable`, `unknown_visual_target`, `unsupported_view`, `unsupported_render_pass`, `invalid_visual_variant`, `visual_capture_failed`.

Schemat definiuje osobne requesty i odpowiedzi dla każdej metody `agent_*`, w tym listę obrazów, wymagane wymiary, metadane renderera i status metryki `available`, `unavailable` albo `error`. Nie używa `action-response.schema.json`, ponieważ odpowiedzi VisualProbe nie niosą rewizji ani stanu gry.

Testy mają walidować poprawny manifest, odrzucenie niezarejestrowanego celu, wersję zdolności, requesty i odpowiedzi metod oraz zgodność manifestu bez VisualProbe.

Kryterium zakończenia: oba zestawy schematów są identyczne, a testy protokołu przechodzą dla gier z VisualProbe i bez niego.

### Stage 2: Kroki YAML i model domenowy runnera

Pliki:

- `orchestrator/game_agent_harness/scenario.py`;
- `tests/python/test_scenario.py`.

Dodać typy:

```text
CaptureViewsStep
InspectGeometryStep
CompareVisualStep
AssertGeometryStep
EvaluateVariantsStep
```

Parser ma sprawdzać listę widoków, rozdzielczość, projekcję, tryby renderu i progi. Nazwa celu jest walidowana bezpośrednio po uruchomieniu sesji względem `manifest.visual_probe.targets`, przed wykonaniem kroku zmieniającego stan gry. Baseline jest ścieżką względną pod `baselines/` obok scenariusza: po `resolve(strict=True)` musi być zwykłym plikiem wewnątrz tego katalogu, a żaden segment jego ścieżki nie może być symlinkiem.

Kryterium zakończenia: błędna rozdzielczość, nieznany tryb, ścieżka absolutna i `..` kończą się `ConfigurationError` przed uruchomieniem Godota; nieznany cel kończy sesję stabilnym błędem `unknown_visual_target` przed pierwszym krokiem mutującym.

### Stage 3: Sesja i projektowy adapter Godota

Pliki:

- `orchestrator/game_agent_harness/session.py`;
- `examples/tactics_demo/addons/godot_e2e/automation_server.gd`;
- nowy przykład `examples/tactics_demo/scripts/visual_probe_adapter.gd` albo rozszerzenie istniejącego `GameAgent`;
- testy w `tests/python/test_session.py`;
- testy GDScript w `examples/tactics_demo/tests/`.

`GameAgentSession` ma:

- wykrywać zdolność w manifeście;
- odczytywać rejestr celów z manifestu;
- wywoływać wyłącznie opcjonalne metody `agent_*`;
- walidować odpowiedzi, ograniczenia rozmiaru i format PNG przed zapisem;
- przywracać wariant w `finally`, również po błędzie renderowania.

Transport `godot-e2e` otrzyma limit pojedynczej ramki i całego bufora wystarczający dla maksymalnej odpowiedzi VisualProbe (48 MB po zakodowaniu), limit czasu handshake oraz jawne bindowanie do loopback. Przekroczenie limitu rozłącza peera przed parsowaniem JSON.

Adapter referencyjny ma pokazać rejestrację celu bez przyjmowania ścieżki od klienta. Projekt mapuje nazwę na `NodePath`, kamery i parametry lokalnie.

Kryterium zakończenia: próba użycia nowego kroku wobec starej gry daje stabilny błąd, przerwany wariant nie zostawia zmienionego modelu, a transport odrzuca nadmierną ramkę i nie blokuje następnego klienta.

### Stage 4: Godot VisualProbe

Pliki:

- nowy `examples/tactics_demo/addons/game_agent_visual_probe/visual_probe.gd`;
- nowa scena 3D i scenariusz `visual_smoke.yaml` dla fixture z asymetrycznym modelem;
- `examples/tactics_demo/project.godot`;
- pomocnicze shadery diagnostyczne w tym samym addon;
- dokumentacja rejestracji celu w `README.md`.

Moduł ma:

1. Zapisać widoczność, kamery, materiały i transformacje celu.
2. Obliczyć łączny globalny AABB wszystkich `GeometryInstance3D` celu.
3. Utworzyć tymczasową kamerę ortograficzną i dopasować kadr z ustalonym marginesem.
4. Ukryć HUD i niepowiązane węzły według konfiguracji celu.
5. Wyrenderować żądane widoki i przejścia diagnostyczne w Godot 4.6 Forward+; Compatibility nie jest obsługiwany w V1.
6. Zebrać statystyki `ArrayMesh`, `PrimitiveMesh` i importowanych `Mesh`.
7. Sprawdzić zerowe trójkąty, brak normalnych, odwrócone normalne tam, gdzie dane CPU są dostępne, rozłączne AABB i przekroczenie budżetu.
8. Przywrócić stan przez jedną funkcję cleanup wywoływaną na każdej ścieżce zakończenia.

Nie należy rozszerzać ogólnego `command_handler.gd` o publiczne polecenia edycji geometrii. VisualProbe działa przez projektowy `GameAgent`, zwraca walidowane JSON i ograniczone obrazy base64, a tylko harness zapisuje artefakty na dysku.

Kryterium zakończenia: dwa kolejne uruchomienia na tym samym rendererze, GPU i seed dają identyczne metryki oraz obrazy o tych samych wymiarach. Porównanie między platformami używa progów: IoU >= 0.995, przesunięcie środka <= 1 px i maksymalna odległość obrysu <= 2 px. Stan widoczności i aktywna kamera po kroku są takie jak przed nim.

### Stage 5: Analiza obrazów i artefakty

Pliki:

- nowy `orchestrator/game_agent_harness/visual_analysis.py`;
- nowy `orchestrator/game_agent_harness/geometry.py`;
- `orchestrator/game_agent_harness/artifacts.py`;
- `orchestrator/game_agent_harness/reporting.py`;
- `pyproject.toml`;
- nowe `tests/python/test_visual_analysis.py` i `test_geometry.py`;
- rozszerzenie `tests/python/test_artifacts.py`.

Metryki pierwszej wersji:

- IoU sylwetki;
- średnia i maksymalna odległość obrysu;
- procent zajęcia kadru;
- środek oraz rozmiar sylwetki;
- liczba rozłącznych wysp;
- różnica histogramu depth;
- zmiana liczby trójkątów, instancji i materiałów.

`ArtifactStore` ma tworzyć `visual/`, atomowo zapisywać uprzednio przydzielone nazwy oraz pliki JSON. Generator contact sheet ma umieszczać etykietę widoku i trybu, bez zmiany źródłowych obrazów. Analizator ogranicza szerokość, wysokość, liczbę pikseli, kanałów, zdekodowaną pamięć i rozmiar JSON przed użyciem Pillow lub NumPy.

Kryterium zakończenia: testy na małych obrazach-fixture potwierdzają każdą metrykę, ochronę przed traversal i stabilny układ contact sheet.

### Stage 6: Wykonanie kroków i raport

Pliki:

- `orchestrator/game_agent_harness/runner.py`;
- `orchestrator/game_agent_harness/reporting.py`;
- nowy `tests/python/test_runner.py` z atrapą sesji.

Runner ma rejestrować każde ujęcie i wynik inspekcji. `AssertGeometryStep` kończy scenariusz kodem 1 po przekroczeniu jawnego progu. Ostrzeżenia bez progu trafiają do raportu i nie zmieniają wyniku.

Raport Markdown ma zawierać:

- tabelę celów i widoków;
- metryki geometrii;
- porównanie z baseline;
- listę naruszonych progów;
- względne ścieżki do contact sheet i obrazów diagnostycznych.

Wyniki raportu zapisują ścieżki artefaktów względne wobec katalogu uruchomienia; nie zapisują ścieżek hosta.

Kryterium zakończenia: raport odpowiada `visual-metrics.json` i wskazuje dokładny krok, cel, metrykę, wartość oczekiwaną oraz rzeczywistą.

### Stage 7: MCP

Pliki:

- `orchestrator/game_agent_harness/mcp_server.py`;
- `tests/python/test_mcp_server.py`;
- `README.md`.

Dodać:

```text
run_visual_scenario(scenario)
read_visual_report(artifact_dir)
list_visual_artifacts(artifact_dir)
read_visual_artifact(artifact_dir, path)
compare_visual_runs(left_artifact_dir, right_artifact_dir)
```

`read_visual_artifact` obsługuje wyłącznie pliki z `visual/` w bezpośrednim katalogu uruchomienia, ogranicza rozmiar i dopuszcza PNG oraz JSON. MCP powinien zwracać obraz jako `ImageContent`, a nie jako dowolną ścieżkę hosta.

Kryterium zakończenia: testy blokują ścieżki absolutne, `..`, symlinki wychodzące z artefaktów, nieobsługiwane MIME i pliki ponad limit.

### Stage 8: Warianty parametrów

Pliki:

- `orchestrator/game_agent_harness/scenario.py`;
- `runner.py`;
- `session.py`;
- adapter przykładowej gry;
- testy parsera, sesji i runnera.

`evaluate_variants` ma wykonywać kombinacje tylko z rejestru celu. Domyślny limit to 16 wariantów i 8 ujęć na wariant. Ranking korzysta wyłącznie z jawnych metryk oraz wag zapisanych w scenariuszu.

Kryterium zakończenia: wynik zawiera macierz wariantów, ranking i obrazy, a model zawsze wraca do stanu początkowego.

## 5. Test and Verification Strategy

### Unit

- parser każdego nowego kroku i jego błędy;
- walidacja schematów VisualProbe;
- metryki na stałych fixture PNG/JSON;
- sanitizacja nazw i ścieżek baseline;
- odrzucenie symlinków, plików spoza `baselines/`, obrazów przekraczających limit pikseli i nadmiernego JSON;
- generowanie contact sheet i raportu;
- odtwarzanie wariantu po wyjątku;
- limity wariantów, rozdzielczości, liczby ujęć i rozmiaru artefaktów.
- limit ramki i bufora transportu, limit czasu handshake oraz rozłączenie wolnego peera.

### Integration

- osobny fixture Godot 4.6 Forward+ z asymetrycznym modelem oraz celami `model` i `world`;
- cztery ujęcia ortograficzne i pięć przejść diagnostycznych;
- wykrycie celowo odwróconego trójkąta, części bez kontaktu i przekroczenia budżetu;
- porównanie z baseline: pass, warning i fail;
- weryfikacja przywrócenia kamery, HUD-u, widoczności i parametrów;
- uruchomienie przez CLI i MCP, w tym `ImageContent`, MIME, dekodowalność PNG i limit bajtów;
- dotychczasowe `tactics_smoke.yaml`, `tactics_full.yaml` i `tactics_ui.yaml` bez zmian.

### Performance

- maksymalny czas czterech ujęć `beauty + silhouette + depth` dla sceny testowej;
- szczytowe zużycie pamięci dla 1280×720;
- limit liczby renderów na scenariusz;
- brak osieroconych procesów po błędzie analizatora.

`scripts/verify.sh` uruchamia testy Python, testy Godot i dotychczasowy smoke scenario. Nowy `scripts/verify-visual.sh` uruchamia visual smoke na hoście z GPU, display i Godot 4.6 Forward+; kończy się czytelnym błędem konfiguracji, gdy środowisko nie spełnia tych warunków. Pełne porównania wariantów nie powinny blokować szybkiej lokalnej weryfikacji.

## 6. Security, Migration, Compatibility, and Rollback

### Security

- Nazwy celów, widoków i parametrów muszą pochodzić z `manifest.visual_probe.targets`.
- Gra nie przyjmuje ścieżek hosta. Harness dekoduje i zapisuje obrazy wyłącznie do `visual/`.
- Baseline może pochodzić wyłącznie z rozwiązanego katalogu `baselines/` obok scenariusza; odrzucone są symlinki, traversal i pliki inne niż zwykłe.
- MCP nie udostępnia ogólnych metod Godota ani plików spoza `visual/`; po rozwiązaniu ścieżki sprawdza containment, otwiera plik bez podążania za symlinkiem i sprawdza MIME parserem, nie rozszerzeniem.
- Limity obejmują liczbę renderów, obrazy na krok, zakodowane i zdekodowane bajty, piksele, JSON i czas analizy.
- Raporty nie zapisują sekretów, tokenu `godot-e2e` ani pełnych ścieżek użytkownika tam, gdzie wystarczy ścieżka względna.
- Tekstowe wartości zwrócone przez grę i odczytywane artefakty są danymi niezaufanymi; MCP zwraca je jako walidowaną strukturę, nie instrukcje.

### Migration and compatibility

- Nowa zdolność jest opcjonalna, opisana przez `manifest.visual_probe` i negocjowana przy starcie sesji.
- Istniejący krok `capture` zachowuje semantykę.
- Gry bez VisualProbe nie muszą zmieniać adaptera.
- Schematy w `protocol/` i pakiecie Python trzeba aktualizować atomowo i sprawdzać testem zgodności kopii.
- Baseline ma pole `visual_probe_version`, wersję Godota, renderer, rozdzielczość i identyfikator platformy. Niezgodny baseline daje błąd konfiguracji zamiast mylącego diffu.

### Rollback

Każdy etap można wyłączyć przez brak `manifest.visual_probe`. Usunięcie nowych kroków nie zmienia istniejącego protokołu domenowego. Pillow i NumPy będą opcjonalną zależnością `game-agent-harness[visual]`.

## 7. Complexity and Risks

Złożoność: wysoka. Szacowany rozmiar to 4-6 tygodni pracy jednej osoby dla etapów 1-7 oraz dodatkowy tydzień dla wariantów.

| Ryzyko | Poziom | Ograniczenie |
|---|---|---|
| Niedeterministyczne rendery między GPU | Wysoki | Porównywać maski i metryki, przechowywać metadane platformy oraz stosować zdefiniowane progi. |
| Brak danych CPU dla importowanej siatki | Średni | Zwracać status `unavailable`; asercja wymagająca takiej metryki kończy scenariusz błędem konfiguracji, nie wynikiem pozytywnym. |
| Zmiana stanu sceny podczas izolacji | Wysoki | Jedno miejsce snapshot/restore i testy każdej ścieżki błędu. |
| Zbyt luźny interfejs wariantów | Wysoki | Rejestr nazw i zakresów po stronie gry; brak ścieżek i nazw właściwości w YAML. |
| Nadmierny rozmiar artefaktów | Średni | Limity ujęć, rozdzielczości, pikseli, zdekodowanej pamięci, JSON i format PNG. |
| Fałszywa „ocena jakości” | Wysoki | Raportować metryki i naruszenia; nie generować punktacji bez jawnej rubryki. |

## 8. Open Questions and Missing Context

1. Baseline będzie wersjonowany w repo gry: małe PNG i metadane trafiają do `baselines/`, a cięższe przejścia diagnostyczne pozostają artefaktami CI.
2. V1 obsługuje Godot 4.6 Forward+; renderer, platforma i rozdzielczość są wymaganymi metadanymi baseline.
3. `read_visual_artifact` zwraca obrazy bezpośrednio jako `ImageContent`, z limitem 10 MB po dekodowaniu.
4. Wykrywanie przecięć używa AABB jako ostrzeżenia w V1; dokładne testy trójkątów są poza zakresem.
