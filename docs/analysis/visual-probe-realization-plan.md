# Technical Plan: realizacja VisualProbe w `game-agent-codex`

## 1. Business Summary

VisualProbe rozszerza `game-agent-codex` o kontrolowaną inspekcję geometrii i renderów Godot. Scenariusz ma wskazywać tylko cele, widoki, render passy i parametry z manifestu gry. Harness zapisuje obrazy, metryki i raporty, ale nie otrzymuje ścieżek węzłów, nazw metod ani ścieżek hosta.

V1 obsługuje metryki geometrii, ujęcia ortograficzne, porównanie z baseline i warianty parametrów. Nie obejmuje generowania modeli, dowolnej edycji sceny ani automatycznej oceny estetycznej.

## 2. Requirements and Acceptance-Criteria Mapping

| Wymaganie | Kryterium akceptacji | Etap |
|---|---|---:|
| Kontrakt opcjonalny | Gra bez `visual_probe` przechodzi istniejące scenariusze bez zmian. | 1 |
| Kontrolowane ujęcia | Fixture zapisuje `front`, `back`, `left`, `right`, `top` w stałej rozdzielczości i projekcji. | 3–4 |
| Izolacja i restore | Po sukcesie, błędzie i rozłączeniu stan kamery, widoczności i wariantu wraca do punktu wyjścia. | 3–4 |
| Metryki geometrii | Raport zawiera AABB, instancje, powierzchnie, materiały, wierzchołki, trójkąty i status dostępności. | 4–5 |
| Baseline | Porównanie raportuje IoU, obrys, zajętość kadru i środek sylwetki z progiem pass/warning/fail. | 2, 5–6 |
| Bezpieczeństwo | YAML/MCP nie przyjmują NodePath, nazw metod ani ścieżek hosta; transport i artefakty mają limity. | 1–3, 7 |
| Warianty | Warianty pochodzą wyłącznie z manifestu, są ograniczone limitem i mają gwarantowany restore. | 2–4, 8 |
| MCP | MCP uruchamia scenariusz, czyta raport i zwraca ograniczony obraz z `visual/`. | 7 |

## 3. Verified Codebase Evidence

### 3.1 Existing Files and Symbols

| Element | Stan |
|---|---|
| `orchestrator/game_agent_harness/scenario.py` | Ma parser YAML; w niezatwierdzonym changesecie są już `CaptureViewsStep`, `InspectGeometryStep` i `AssertGeometryStep`. |
| `orchestrator/game_agent_harness/session.py` | Jest granicą klienta `/root/GameAgent`; wymaga nowych wywołań `agent_*`. |
| `orchestrator/game_agent_harness/runner.py` | Wykonuje kroki scenariusza i zapisuje wyniki do artefaktów. |
| `artifacts.py`, `reporting.py`, `mcp_server.py` | Zawierają istniejące wzorce bezpiecznych artefaktów, raportów i granic MCP. |
| `protocol/manifest.schema.json` | Ma kopię schematu manifestu; identyczna kopia jest w `orchestrator/game_agent_harness/schemas/`. |
| `examples/tactics_demo/addons/godot_e2e` | Obecny transport ma ogólne komendy i wymaga hardeningu przed użyciem przez VisualProbe. |
| `scripts/verify.sh` | Uruchamia Godot headless, pytest, Ruff, mypy i smoke; nie uruchamia testu VisualProbe GPU. |

### 3.2 Existing Patterns to Reuse

- `/root/GameAgent` pozostaje jedynym publicznym adapterem gry.
- Runner używa typowanych kroków i odróżnia błąd scenariusza od błędu kontraktu lub transportu.
- `ArtifactStore` przypisuje nazwy artefaktów w katalogu uruchomienia.
- MCP korzysta z tego samego runnera co CLI.
- Dwie kopie schematów muszą być aktualizowane atomowo i porównywane testem.

### 3.3 Dependencies and Affected Interfaces

Wymagane są opcjonalne zależności `Pillow` i `numpy` w extra `visual`. VisualProbe wymaga Godot 4.6 Forward+; obecny Compatibility nie wchodzi do V1.

Manifest dostaje top-level `visual_probe: {version: 1, targets: {...}}`. Adapter gry udostępnia wyłącznie:

```text
agent_capture_visual(request)
agent_inspect_geometry(request)
agent_apply_visual_variant(request)
agent_restore_visual_variant(token)
```

Obrazy wracają jako walidowany PNG base64 z deterministycznym kluczem `view-pass`. Harness zapisuje je atomowo pod własną względną nazwą.

## 4. Implementation Stages

### Stage 0: Uporządkowanie obecnego changesetu

W osobnym worktree `game-agent-codex` zinwentaryzować niezatwierdzone zmiany w `scenario.py`, obu schematach manifestu, `visual-probe.schema.json` i `pyproject.toml`. Nie nadpisywać ich. Uzgodnić je z tym planem, dodać brakujące testy parsera i schematów, a następnie podzielić na małe commity.

Kryterium zakończenia: `git diff` jest przypisany do etapów planu, a żaden plik użytkownika nie zostaje utracony.

### Stage 1: Kontrakt i ograniczenia

Uzupełnić `protocol/visual-probe.schema.json`, jego kopię w pakiecie i oba schematy manifestu. Zdefiniować targety, widoki, render passy, maksymalną rozdzielczość, rejestr wariantów, odpowiedzi capture/inspect oraz stabilne błędy.

W `tests/python/test_protocol.py` sprawdzić zgodność kopii, grę z i bez `visual_probe`, niedozwolone targety, widoki, rozdzielczości i warianty.

Kryterium zakończenia: schema validation przechodzi dla poprawnych odpowiedzi i odrzuca każdy niejawny input.

### Stage 2: Kroki YAML, baseline i warianty

Rozszerzyć `scenario.py` o `capture_views`, `inspect_geometry`, `assert_geometry`, `compare_visual` i `evaluate_variants`. Parser sprawdza duplikaty, maksima, dodatnią rozdzielczość i wyłącznie względny baseline pod `baselines/` obok scenariusza. Weryfikacja po `resolve()` odrzuca traversal, symlinki i nie-zwykłe pliki.

Warianty mają limit liczby kombinacji i renderów. Runner uruchamia każdy wariant w świeżym procesie lub instancji sceny; połączenie wyników i contact sheet następują poza procesem wariantu.

Kryterium zakończenia: błędny YAML zatrzymuje się przed uruchomieniem Godota, a wariant nie może odziedziczyć stanu poprzedniego wariantu.

### Stage 3: Sesja i transport

W `session.py` dodać negocjację `manifest.visual_probe.targets`, walidację odpowiedzi i wywołania tylko czterech metod adaptera. Capture ma limity obrazów, pikseli, zdekodowanych bajtów i JSON; nie zapisuje danych przed walidacją PNG.

W addon `godot_e2e` wprowadzić tryb VisualProbe: niepusty token per run, fail-closed handshake, loopback albo prywatny listener, limit ramki i bufora, limit czasu oraz runner-owned port file. W tym trybie zablokować ogólne `call_method`, `set_property`, `change_scene` i screenshot z `save_path` od klienta.

Kryterium zakończenia: bez tokenu, z nadmierną ramką, ogólną mutacją lub ścieżką zapisu klient nie uzyska dostępu; kolejny klient może po błędzie połączyć się poprawnie.

### Stage 4: Moduł Godot i fixture

Utworzyć `examples/tactics_demo/addons/game_agent_visual_probe/visual_probe.gd`, fixture z asymetrycznym modelem oraz `visual_smoke.yaml`. Adapter gry mapuje nazwę targetu na lokalne NodePath i kamery; dane z YAML nigdy nie wybierają węzła.

Moduł zbiera globalny AABB, statystyki meshy i ostrzeżenia. Tworzy kamerę ortograficzną, renderuje `beauty`, `silhouette`, `depth`, `normal`, `object_id` i `wireframe`, a w `finally` przywraca widoczność, kamery, transformacje, materiały i parametry wariantu.

Kryterium zakończenia: dwa uruchomienia fixture na tym samym hostcie Forward+ dają równe metryki, a snapshot przed i po kroku jest równy.

### Stage 5: Analiza i artefakty

Dodać `visual_analysis.py` i `geometry.py`. Obliczać IoU, odległość obrysu, zajętość kadru, środek i rozmiar sylwetki, liczbę wysp, histogram depth oraz zmiany budżetów geometrii.

`ArtifactStore` tworzy `visual/`, zapisuje obrazy i JSON atomowo oraz generuje contact sheet. Testy używają małych fixture PNG/JSON i obejmują limity pamięci, pikseli i symlinków.

Kryterium zakończenia: wszystkie metryki mają test pass i fail, a artefakty nie mogą wyjść poza run directory.

### Stage 6: Runner, raport i baseline gate

W `runner.py` wykonać nowe kroki, rejestrować request i wynik oraz uruchamiać restore w `finally`. `reporting.py` zapisuje `geometry.json`, `visual-metrics.json`, `visual-diff.json`, `visual-report.md` i względne linki do obrazów.

Progi V1: IoU >= 0.995, przesunięcie środka <= 1 px, maksymalna odległość obrysu <= 2 px dla referencyjnej platformy. Niezgodność renderera, wersji Godota, rozdzielczości lub VisualProbe to błąd konfiguracji, nie zwykły diff.

Kryterium zakończenia: raport wskazuje krok, target, metrykę, oczekiwany i rzeczywisty wynik; warning nie kończy scenariusza, fail kończy kodem 1.

### Stage 7: MCP i dokumentacja

Rozszerzyć `mcp_server.py` o uruchamianie visual scenario, odczyt raportu, listowanie artefaktów, odczyt PNG/JSON i porównanie dwóch runów. Odczyt obrazów ograniczyć do `visual/`, MIME i limitu 10 MB po dekodowaniu; zwracać `ImageContent`, nie ścieżkę hosta.

Uzupełnić `README.md` o deklarację targetu, wymagania Forward+ i lokalne ograniczenia. Dodać `scripts/verify-visual.sh`, który wyraźnie kończy się błędem konfiguracji poza GPU/display/Godot 4.6 Forward+.

Kryterium zakończenia: testy MCP odrzucają traversal, symlink, nieobsługiwany MIME i duży plik.

### Stage 8: Wydanie i integracja Solar Waste

Wydać wersjonowany pakiet po przejściu `scripts/verify.sh` i `scripts/verify-visual.sh`. Dopiero wtedy Solar Waste przypina release, przechodzi na Forward+ w jobie wizualnym i implementuje swój adapter zgodnie z manifestem V1.

Kryterium zakończenia: świeży checkout Solar Waste nie potrzebuje lokalnego symlinka do `game-agent-codex`.

## 5. Test and Verification Strategy

- Unit: parser YAML, obie kopie schema, metryki obrazów, limity PNG/JSON, baseline containment i contact sheet.
- Integration: fixture Godot 4.6 Forward+, cztery widoki, wszystkie passy, brak targetu, przekroczony budżet, błąd renderu i restore.
- Security: pusty token, duża ramka, powolny handshake, publiczna mutacja, `save_path`, traversal i symlink.
- Regression: `tactics_smoke.yaml`, `tactics_full.yaml`, `tactics_ui.yaml`, testy Python, Ruff, mypy oraz testy Godota.
- Manual: przegląd pierwszego baseline na referencyjnym runnerze GPU przed ustawieniem go jako bramki CI.

## 6. Security, Migration, Compatibility, and Rollback

VisualProbe jest opcjonalne. Brak pola `manifest.visual_probe` zachowuje protokół 0.1.0 i stary `capture`. W V1 nie ma Compatibility ani publicznego dostępu do ogólnych komend Godota.

Rollback polega na usunięciu pola manifestu i kroków visual ze scenariusza. Artefakty pozostają odczytywalne. Zależności `Pillow` i `numpy` są opcjonalnym extra, więc nie zwiększają minimalnej instalacji harnessu.

## 7. Complexity and Risks

Złożoność: wysoka, około 5–7 tygodni dla jednej osoby, zależnie od dostępności runnera GPU.

| Ryzyko | Ograniczenie |
|---|---|
| Różnice GPU | Baseline tylko dla referencyjnej platformy i metadane środowiska. |
| Niepełne dane CPU mesh | Status `unavailable`; nie traktować go jako pass. |
| Uszkodzony restore | Świeży proces wariantu, `finally` i porównanie snapshotów. |
| Atak przez transport lub artefakt | Token, loopback, limity i containment przed odczytem lub zapisem. |
| Rozrost zakresu | V1 bez subiektywnego scoringu, importu i edycji sceny. |

## 8. Open Questions and Missing Context

1. Kto zapewni referencyjny runner GPU z Godot 4.6 Forward+?
2. Czy release dodatku będzie pakietem, submodulem czy repozytorium zależności?
3. Czy baseline PNG są przechowywane w repo gier, a pełne passy tylko jako artefakty CI?
4. Czy `godot-e2e` pozwala obecnie na jawne bindowanie loopback; jeśli nie, hardening transportu wymaga zmiany upstreamowej.
