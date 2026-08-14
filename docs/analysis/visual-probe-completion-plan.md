# Technical Plan: domknięcie VisualProbe

## 1. Business Summary

Ten plan domyka funkcje z `visual-probe-implementation-plan.md` i `visual-probe-realization-plan.md`, których nie pokrywa obecny changeset. Istnieją już kontrakt `visual_probe`, kroki YAML, bezpieczne baseline, podstawowe artefakty, MCP, fixture 3D oraz render `beauty` i `silhouette`.

> Stan realizacji: wdrożony i zweryfikowany lokalnie 2026-08-13. Fixture jest
> wydzielony, smoke używa baseline, a capture działa dwufazowo (prepare →
> klatki Godota → read), aby nie odczytywać nieprzetworzonego SubViewport.
> Jeśli silnik nie zapisuje depth jako 16-bitowego PNG, metryka zwraca jawny
> status `unavailable` zamiast fałszywego wyniku.

Pozostały zakres to pełne passy diagnostyczne, analiza obrazów i raportowanie, hardening transportu, testy runtime oraz dokumentacja. Solar Waste nie jest częścią tego repozytorium; integracja z nim pozostaje zależnością po wydaniu stabilnego kontraktu V1.

## 2. Requirements and Acceptance-Criteria Mapping

| Wymaganie | Stan | Etap planu |
|---|---|---:|
| Powtarzalne ujęcia ortograficzne | Częściowo: `beauty` i `silhouette` | 1, 5 |
| Izolacja i pełny restore stanu | Częściowo: renderuje klon, wariant ma restore | 1, 5 |
| AABB i statystyki meshy | Częściowo: są liczniki bez pełnych ostrzeżeń | 2, 5 |
| `depth`, `normal`, `object_id`, `wireframe` | Brak | 1 |
| IoU, obrys, zajętość, środek, wyspy, depth | Częściowo: IoU, zajętość, środek i wyspy | 3 |
| Contact sheet i pełny raport | Brak | 3, 4 |
| Baseline z metadanymi środowiska | Brak | 3, 4 |
| Warianty z rankingiem i obrazami | Częściowo: kombinacje i restore, bez renderów/rankingu | 4 |
| Odporność transportu | Brak limitów ramki, bufora i handshake | 2 |
| Visual smoke i dokumentacja | Brak | 5, 6 |

## 3. Verified Codebase Evidence

### 3.1 Existing Files and Symbols

- `examples/tactics_demo/scripts/visual_probe_adapter.gd` zawiera lokalny rejestr `demo_fixture`, render `SubViewport` dla `beauty` i `silhouette`, inspekcję meshy oraz `apply_variant()` i `restore_variant()`.
- `examples/tactics_demo/main.tscn` zawiera asymetryczny fixture 3D, lecz [rendering] w `examples/tactics_demo/project.godot` nadal wybiera `gl_compatibility`.
- `orchestrator/game_agent_harness/visual_analysis.py` liczy IoU, zajętość, środek i wyspy. Nie liczy obrysu ani depth.
- `orchestrator/game_agent_harness/artifacts.py` zapisuje PNG i JSON atomowo, ale nie generuje contact sheet ani metadanych baseline.
- `orchestrator/game_agent_harness/runner.py` wykonuje capture, inspekcję, porównanie sylwetek oraz restore wariantu, lecz `evaluate_variants` nie renderuje ani nie punktuje wariantów.
- `examples/tactics_demo/addons/godot_e2e/automation_server.gd` dołącza wszystkie odebrane bajty do `_recv_buffer` bez limitu i nie ma limitu czasu handshake.
- `scripts/verify.sh` uruchamia stare testy i smoke. Nie ma `scripts/verify-visual.sh`, `scenarios/visual_smoke.yaml` ani testów GDScript VisualProbe.

### 3.2 Existing Patterns to Reuse

- `/root/GameAgent` pozostaje jedyną granicą między harnessem i grą.
- `ArtifactStore` nadaje bezpieczne nazwy i atomowo zapisuje wynik do katalogu jednego runu.
- `GameAgentSession` waliduje manifest i odpowiedzi JSON Schema przed zwróceniem danych runnerowi.
- `MCPFacade` ogranicza scenariusze i katalogi artefaktów do workspace.
- Test `test_published_and_bundled_schemas_match` utrzymuje zgodność publikowanej i pakietowej kopii schematu.

### 3.3 Dependencies and Affected Interfaces

- V1 wymaga Godot 4.6 Forward+ dla passów diagnostycznych. Fixture zostanie wydzielony do `examples/visual_probe_fixture/`; `examples/tactics_demo` pozostaje Compatibility, więc `scripts/verify.sh` zachowuje szybki headless smoke.
- `protocol/visual-probe.schema.json` trzeba rozszerzyć o format i metadane obrazu oraz status dostępności passu. `GameAgentSession` zwraca metadane renderera razem z obrazami, aby runner mógł je porównać z baseline przed analizą. Publiczny manifest wariantu zawiera tylko `{type, default, minimum, maximum}`; prywatne `node_path` i `property` pozostają wyłącznie w konfiguracji adaptera.
- Pakiet baseline ma stałą postać `scenarios/baselines/<baseline-id>/metadata.json` i `images/<target>/<view>-<pass>.png`. YAML podaje `baseline: <baseline-id>`, `target`, `view`, `render_pass` i progi; parser sam wyprowadza plik PNG. `metadata.json` wymaga `visual_probe_version`, `godot_version`, `renderer`, `platform`, `width`, `height` i mapy obrazów.
- `visual_analysis.py` używa opcjonalnego extra `game-agent-harness[visual]`; testy obrazu oraz visual job instalują ten extra.
- Zmiany w `godot_e2e` dotyczą skopiowanego addonu w `examples/tactics_demo`; nie zmieniają publicznego CLI ani MCP poza ochroną transportu.

## 4. Implementation Stages

### Stage 1: Renderery diagnostyczne i pełne capture w Godot

Pliki:

- nowy `examples/visual_probe_fixture/project.godot` i `main.tscn`;
- nowy `examples/visual_probe_fixture/scripts/visual_probe_adapter.gd` i `game_agent.gd`;
- nowy `examples/visual_probe_fixture/addons/game_agent_visual_probe/diagnostic_passes.gd`;
- nowe shadery `depth.gdshader`, `normal.gdshader`, `object_id.gdshader`, `wireframe.gdshader` w tym addonie;
- `examples/visual_probe_fixture/addons/game_agent_visual_probe/*.gdshader`.

1. Przenieść obecny fixture i adapter z `examples/tactics_demo` do osobnego projektu Forward+. Usunąć `VisualProbeFixture` i `VisualProbeAdapter` z `tactics_demo`, aby nie zmienić istniejącego Compatibility smoke.
2. W visual adapterze zapisać/odtwarzać aktywną kamerę, widoczność, `material_override`, transformacje i stan wariantu w jednym bloku cleanup.
3. Rozszerzyć `SubViewport` o deterministyczne tło, światło i konfigurację kamery. Zachować render klonu celu, aby HUD i świat gry nie wymagały mutacji.
4. Dodać passy:
   - `depth`: liniowa głębia w 16-bitowym PNG oraz `near` i `far` w metadanych odpowiedzi;
   - `normal`: bezstratny PNG z normalną w przestrzeni widoku;
   - `object_id`: bezstratny PNG z ID przypisanym lokalnie do celu;
   - `wireframe`: shader z `render_mode wireframe`.
5. Zmienić manifest fixture, aby deklarował wyłącznie passy, które adapter rzeczywiście renderuje. Każdy brak możliwości zwraca `unsupported_render_pass`, bez zastępowania passu innym obrazem.
6. Walidować, że odpowiedź zawiera dokładnie kartezjański iloczyn żądanych widoków i passów, klucze `<target>-<view>-<pass>` są unikalne, obrazy mają żądane wymiary, a odpowiedź nie przekracza limitu kontraktu.

Kryterium zakończenia: pięć widoków dla wszystkich sześciu passów zwraca właściwe PNG i metadane, a snapshot stanu sceny przed/po sukcesie oraz błędzie jest identyczny.

### Stage 2: Hardening transportu `godot-e2e`

Pliki:

- `examples/visual_probe_fixture/addons/godot_e2e/automation_server.gd`;
- `examples/visual_probe_fixture/addons/godot_e2e/config.gd`;
- `examples/visual_probe_fixture/addons/godot_e2e/command_handler.gd`;
- `examples/visual_probe_fixture/tests/visual_probe_transport_test.gd`.

1. Dodać `MAX_FRAME_BYTES = 64 MiB`, `MAX_RECV_BUFFER_BYTES = 68 MiB`, `MAX_RESPONSE_BYTES = 64 MiB`, `MAX_LOG_BYTES_PER_RESPONSE = 64 KiB` oraz maksymalnie 30 obrazów na capture. Limit ramki obejmuje 40 MiB obrazów po dekodowaniu, base64, JSON i logi; sprawdzać deklarowaną długość po pierwszych 4 bajtach oraz ograniczać `get_data()` przed alokacją. Sesja sprawdza długość base64 przed dekodowaniem, liczność obrazów i łączny budżet przed zachowaniem wyniku.
2. Dodać timeout handshake 10 s od przyjęcia połączenia i wymagać niepustego, kryptograficznie losowego tokenu per-run w trybie VisualProbe. `TCPServer.listen()` wiąże jawnie `127.0.0.1`; brak możliwości bindu loopback jest błędem startu, nie fallbackiem. Nieautoryzowany lub wolny peer jest rozłączany i serwer wraca do nasłuchu.
3. Wprowadzić flagę trybu VisualProbe w konfiguracji. W tym trybie `call_method` jest dozwolone tylko dla `path == /root/GameAgent` oraz metod `agent_get_manifest`, `agent_capture_visual`, `agent_inspect_geometry`, `agent_apply_visual_variant`, `agent_restore_visual_variant`; allowlist obejmuje też bootstrap `wait_for_node`, waits, input i odczyt logów. Wszystkie ogólne `set_property`, `change_scene`, `screenshot` z `save_path` oraz każde inne `call_method` są fail-closed.
4. W `GameAgentSession.start()` przekazać flagę trybu VisualProbe i token do launchera. Jeśli bieżące `godot-e2e` nie przekazuje ich bezpiecznie, rozszerzyć lokalny adapter launchera lub zakończyć start błędem konfiguracji; nie uruchamiać VisualProbe w trybie ogólnym.
5. W trybie VisualProbe nie logować tokenów, JSON body ani base64. Logować wyłącznie action, id i rozmiar odpowiedzi; ograniczyć logi przed dołączeniem ich do odpowiedzi.

Kryterium zakończenia: testy pokrywają nadmierną długość ramki, rozrost bufora, timeout handshake i możliwość kolejnego poprawnego klienta po odrzuceniu poprzedniego.

### Stage 3: Analiza obrazów, baseline i contact sheet

Pliki:

- `orchestrator/game_agent_harness/visual_analysis.py`;
- `orchestrator/game_agent_harness/artifacts.py`;
- `orchestrator/game_agent_harness/scenario.py`;
- `orchestrator/game_agent_harness/runner.py`;
- `orchestrator/game_agent_harness/reporting.py`;
- `protocol/visual-probe.schema.json` i kopia pakietowa;
- nowe `tests/python/test_visual_analysis.py`, `test_runner.py` oraz rozszerzenia `test_artifacts.py` i `test_scenario.py`.

1. Zdefiniować semantykę passów: metryki sylwetki (`IoU`, obrys, zajętość, środek, rozmiar, wyspy) przyjmują wyłącznie `silhouette`; histogram przyjmuje wyłącznie liniowy 16-bitowy `depth`; `normal`, `object_id`, `wireframe` są walidowane przez orakle passów, nie przez binaryzację grayscale. Dodać odległość obrysu (średnią i maksymalną), różnicę rozmiaru sylwetki i histogram depth; niewłaściwy format daje `unavailable`.
2. Ograniczyć rozmiar JSON, kanały, bit depth i pamięć po dekodowaniu. Pillow ma traktować `DecompressionBombWarning` jako `ConfigurationError`.
3. Utworzyć contact sheet ze stabilnym układem, etykietą widoku/passa i bez modyfikacji obrazów źródłowych.
4. Zaimplementować pakiet baseline opisany w sekcji 3.3. Parser porównuje metadane z odpowiedzią `capture_visual`; niezgodna wersja Godota, renderer, platforma, rozdzielczość lub VisualProbe kończą się `ConfigurationError` przed diffem. Dodać test pozytywny oraz test dla każdego brakującego i niezgodnego pola. Otwierać `metadata.json` i PNG baseline przez wspólny helper deskryptorowy bez podążania za symlinkiem; nie otwierać ponownie ścieżki po samej walidacji parsera.
5. Wprowadzić funkcję `visual_artifact_path(target, view, render_pass, variant_id=None)` w `ArtifactStore`, która koduje target w ścieżce i nie przyjmuje segmentów od klienta. MCP list/read obsługuje tę zagnieżdżoną strukturę po kanonikalizacji containment.
6. Zapisać `geometry.json` jako kanoniczny wynik inspekcji, `visual-metrics.json`, `visual-diff.json`, `contact-sheet.png` i `visual-report.md`. Zachować `report.json`/`report.md` jako raporty całego runu.

Kryterium zakończenia: unit testy mają przypadki pass, warning i fail dla każdej metryki; contact sheet jest stabilny; uszkodzony obraz, nadmiarowy JSON i baseline poza katalogiem są odrzucane.

### Stage 4: Kroki runnera, warianty i raport

Pliki:

- `orchestrator/game_agent_harness/scenario.py`;
- `orchestrator/game_agent_harness/session.py`;
- `orchestrator/game_agent_harness/runner.py`;
- `orchestrator/game_agent_harness/reporting.py`;
- `orchestrator/game_agent_harness/geometry.py`;
- `tests/python/test_runner.py`, `test_session.py`, `test_scenario.py` i `test_geometry.py`.

1. Dodać do `compare_visual` progi dla obrysu, zajętości i rozmiaru oraz politykę `warning`/`fail`; ograniczyć dozwolone progi do właściwego passu. Błąd konfiguracji baseline pozostaje kodem 2, naruszenie progu - kodem 1.
2. Przy `inspect_geometry` zapisywać pojedynczy `geometry.json`, status każdej metryki oraz ostrzeżenia: brak normalnych, zero trójkątów, rozłączne AABB i budżet przekroczony według jawnej konfiguracji targetu.
3. Rozszerzyć YAML `evaluate_variants` o `views`, `render_passes`, `resolution`, nazwane metryki i nieujemne wagi. Dla każdej kombinacji wykonać capture, zapisać obrazy pod `visual/targets/<target>/variants/<id>/`, policzyć metryki i utworzyć ranking z malejącym wynikiem oraz stabilnym tie-breakiem po serializowanym zestawie parametrów. Maksima: 16 wariantów i 8 obrazów na wariant.
4. Każdy wariant działa na świeżej instancji sceny albo fixture resetuje pełny snapshot przed `apply`; wybrać i zaimplementować pierwszą opcję dla V1. Restore wariantu musi wykonać się przy błędzie renderu, analizie, przerwaniu kroku i rozłączeniu klienta. Testy wymuszają wyjątek po `apply_visual_variant` i rozłączenie transportu.
5. `visual-report.md` ma zawierać tabelę targetów/widoków/passów, metryki geometrii, diff, naruszone progi, ranking wariantów i względne ścieżki artefaktów.

Kryterium zakończenia: raport i JSON są zgodne; testy pokrywają restore, limity wariantów, warning, fail i błąd konfiguracji.

### Stage 5: Fixture, baseline i visual smoke E2E

Pliki:

- nowy `scenarios/visual_smoke.yaml` wskazujący `../examples/visual_probe_fixture`;
- nowy `scenarios/baselines/visual_smoke/metadata.json` i referencyjne PNG;
- `examples/tactics_demo/tests/visual_probe_test_runner.gd`;
- `examples/tactics_demo/tests/domain_test_runner.gd`;
- nowy `scripts/verify-visual.sh`;
- `scripts/verify.sh`.

1. Dodać testy GDScript dla AABB, liczników, braku normalnych, odwróconego trójkąta, rozłącznego fragmentu, budżetu i restore wariantu/kamery/widoczności. Dodać orakle semantyczne: monotoniczny depth z `near/far`, oczekiwane kierunki normalnych, unikalny object ID i widoczne krawędzie wireframe.
2. `visual_smoke.yaml` uruchamia fixture, capture wymaganych widoków/passów, inspekcję geometrii, baseline comparison i jeden ograniczony wariant.
3. `verify-visual.sh` sprawdza Godot 4.6 Forward+, wymagany renderer i dostępność display/GPU. Przy niespełnionym warunku kończy się kodem 2 z instrukcją konfiguracji; nie zastępuje testu atrapą.
4. `verify.sh` zachowuje szybki zestaw bez wymuszania GPU. Dodać `.github/workflows/visual-probe.yml`: self-hosted runner z etykietami `gpu`, `godot-4-6`, `forward-plus`; instalacja `.[dev,visual]`; uruchomienie `verify-visual.sh`; publikacja `artifacts/` przy sukcesie i porażce. Jeśli repo nie używa GitHub Actions, dodać równoważny plik używanego pipeline zamiast obu.

Kryterium zakończenia: na referencyjnym runnerze dwa kolejne visual smoke runy mają zgodne metryki, poprawne artefakty i nie zmieniają stanu fixture.

### Stage 6: MCP, dokumentacja i wydanie

Pliki:

- `orchestrator/game_agent_harness/mcp_server.py`;
- `tests/python/test_mcp_server.py`;
- `README.md`;
- `godot-agent-sdk.md`;
- `docs/analysis/visual-probe-completion-plan.md`.

1. Zmienić `read_report`, `read_visual_report` i `compare_visual_runs`, aby czytały kanoniczne JSON przez wspólny helper deskryptorowy, walidowały rozmiar oraz zwracały dane jako niezaufane artefakty.
2. Dla PNG i JSON użyć jednego helpera katalogowego: `os.open` katalogu, `openat(..., O_NOFOLLOW)`, `fstat` zwykłego pliku, bounded read i sprawdzenie, że deskryptor oraz relatywna ścieżka należą do dozwolonego katalogu. Obejmuje to `report.json`, `geometry.json`, `visual-metrics.json`, `visual-diff.json`, baseline metadata i PNG; test podmiany po walidacji obejmuje każdy typ.
3. Udokumentować manifest, passy, format baseline, limity, wymagania Forward+, osobny visual job, obsługę `unavailable` i procedurę wygenerowania baseline na referencyjnym runnerze.
4. Po przejściu pełnej weryfikacji opublikować wersjonowany kontrakt V1. Integracja Solar Waste następuje w jego repozytorium po wydaniu; nie dodawać jego kodu ani zależności do tego changesetu.

Kryterium zakończenia: testy MCP obejmują traversal, symlinki, zamianę pliku po walidacji, zły MIME, limit 10 MB i `ImageContent`; dokumentacja pozwala utworzyć target oraz uruchomić oba zestawy testów.

## 5. Test and Verification Strategy

- Python: `python -m pytest`, `python -m ruff check .`, `python -m mypy` oraz test zgodności obu kopii każdego schematu.
- Godot unit: `godot --headless --path examples/tactics_demo --script res://tests/domain_test_runner.gd` oraz `visual_probe_test_runner.gd`.
- Visual E2E: `scripts/verify-visual.sh` na referencyjnym hostcie Forward+; porównać dwa runy przed zapisaniem baseline.
- Regression: `scripts/verify.sh`, `tactics_smoke.yaml`, `tactics_full.yaml` i `tactics_ui.yaml` bez zmian zachowania.
- Security: oversize frame/buffer, za duże base64, handshake timeout, pusty lub błędny token, bind loopback, `batch` i niedozwolone `call_method`, wyciek base64 do logu, traversal baseline i artefaktu, podmiana symlinkiem po walidacji oraz PNG przekraczający limit pikseli.

## 6. Security, Migration, Compatibility, and Rollback

VisualProbe pozostaje opcjonalny: brak `manifest.visual_probe` nie zmienia protokołu 0.1.0 ani starych scenariuszy. Adapter nie przyjmuje NodePath, nazwy metody ani ścieżki hosta.

Baseline jest ważny tylko dla zgodnej platformy referencyjnej. Przeniesienie fixture na Forward+ wymaga oddzielnego visual joba; szybkie testy nadal mogą działać headless, ale nie zastępują E2E renderu.

Rollback polega na wyłączeniu `manifest.visual_probe` i usunięciu kroków visual ze scenariusza. Stare runy pozostają czytelne, a opcjonalne zależności obrazu nie obciążają minimalnej instalacji.

## 7. Complexity and Risks

Złożoność: wysoka, około 3-5 tygodni pracy jednej osoby po dostępie do referencyjnego runnera GPU.

| Ryzyko | Ograniczenie |
|---|---|
| Różnice renderu między GPU | Baseline per renderer/platforma oraz oddzielny visual job. |
| Niewiarygodny depth lub normal | Zdefiniowany format i testy shaderów; `unavailable` zamiast fałszywej metryki. |
| Uszkodzony restore | Render klonu, `finally`, snapshoty i test błędu po apply wariantu. |
| DoS przez transport/PNG | Limity ramki, bufora, czasu, pikseli i pamięci po dekodowaniu. |
| Wyścig symlinków przy MCP | Otwieranie bez podążania za symlinkiem i weryfikacja deskryptora. |
| Brak GPU w lokalnym środowisku | Jasny kod 2 z `verify-visual.sh`; nie maskować braku atrapą. |

## 8. Ustalenia wdrożeniowe

- Fixture VisualProbe zostaje wydzielony do osobnego projektu Forward+; `tactics_demo` zachowuje renderer Compatibility i szybki smoke.
- Hardening `godot_e2e` jest utrzymywany w kopii fixture do czasu wniesienia równoważnej zmiany upstreamowo.
- Kontrakt V1 jest publikowany razem z wersjonowanym pakietem i tagiem tego repozytorium; Solar Waste integruje go w osobnym changesecie.
- Referencyjny runner GPU jest warunkiem utworzenia i odświeżenia baseline. Bez niego `verify-visual.sh` kończy się kodem 2, bez generowania atrap.
