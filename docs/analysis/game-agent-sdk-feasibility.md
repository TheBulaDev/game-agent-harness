# Technical Plan: Ocena wykonalności Game Agent SDK

## 1. Business Summary

### Werdykt

Godot MVP jest wykonalne. Wielosilnikowy standard i niezawodna pętla automatycznej naprawy nie są rozsądnym zakresem pierwszej wersji.

Repozytorium zawiera opis koncepcji i analizę konkurencji, ale nie zawiera kodu, testów, konfiguracji Godota ani gry referencyjnej. Nie można więc ocenić jakości implementacji. Można ocenić architekturę i ryzyko rozpoczęcia prac.

Ocena poszczególnych części:

| Część | Wykonalność | Ocena |
|---|---:|---|
| Uruchamianie i zatrzymywanie gry Godot | wysoka | 9/10 |
| Strukturalny stan i akcje domenowe | wysoka dla jednej gry | 9/10 |
| Runner scenariuszy i artefakty | wysoka | 8/10 |
| Sterowanie wejściem i screenshoty | wysoka | 8/10 |
| Stabilne asercje wizualne | średnia | 6/10 |
| Fasada MCP | wysoka, ale nie jest przewagą produktu | 9/10 |
| Niezawodna automatyczna naprawa kodu | niska do średniej | 4/10 |
| Wspólny protokół Godot, Unity i Unreal | technicznie możliwy | 5/10 |
| Przyjęcie protokołu jako standardu | niepotwierdzone | 2/10 |

### Co może być produktem

Realnym produktem jest warstwa semantyczna nad istniejącym runnerem:

- wersjonowany protokół sesji, akcji, stanu i zdarzeń;
- manifest akcji opisany schematami;
- deterministyczne scenariusze i asercje;
- zestaw testów zgodności dla adapterów;
- artefakty diagnostyczne;
- cienkie interfejsy CLI, pytest i MCP.

`move_piece` nie może być częścią uniwersalnego API. To akcja jednej gry. Wspólna może być koperta `perform_action(name, arguments)`, mechanizm odkrywania akcji oraz schemat ich parametrów i wyniku.

### Co nie jest jeszcze przewagą

Uruchamianie Godota, symulowanie wejścia, odczyt węzłów i screenshoty już istnieją. `godot-e2e` uruchamia prawdziwy proces, komunikuje się przez lokalny TCP, obsługuje wejście, operacje na węzłach, synchronizację klatek, screenshoty i pytest. EasyTestBridge oferuje podobny zakres dla Godot C# przez WebSocket i HTTP.

Sam MCP jest sposobem dostępu do funkcji. Nie rozwiązuje semantyki gry, powtarzalności testów ani oceny wyniku.

## 2. Requirements and Acceptance-Criteria Mapping

| Założenie z dokumentów | Ocena | Warunek akceptacji MVP |
|---|---|---|
| Agent uruchamia i zatrzymuje grę | wykonalne | proces ma limit czasu, wykrywanie awarii i pewne sprzątanie procesu potomnego |
| Agent rozpoczyna nową grę | wykonalne per projekt | adapter deklaruje `reset` i po resecie zwraca znany `state_hash` |
| Agent odczytuje stan | wykonalne | stan ma `schema_version`, `session_id`, `revision` i waliduje się względem JSON Schema |
| Agent wykonuje akcje | wykonalne | każda akcja ma schemat wejścia, wynik, kod błędu i identyfikator korelacji |
| Agent czeka na zdarzenia | wykonalne | zdarzenia mają rosnący `sequence`, bufor i jawne zachowanie po utracie zdarzeń |
| Agent robi screenshoty | wykonalne | screenshot jest artefaktem z metadanymi viewportu, nie dużym polem base64 w odpowiedzi |
| Agent testuje UI prawdziwym wejściem | wykonalne częściowo | osobno testujemy wejście wstrzyknięte do Godota i wejście systemowe; te kanały nie są równoważne |
| Test jest odtwarzalny | trudniejsze niż opisano | kontrolowany seed, zegar, `time_scale`, fizyka, zapis gry, sieć i dane użytkownika |
| Agent ocenia obraz | wykonalne, niedeterministyczne | ocena wizualna nie blokuje podstawowego MVP; wynik przechowuje model, prompt i dowody |
| Agent poprawia kod i ponawia test | możliwe jako integracja | osobny orchestrator ma budżet prób, zakres zapisu, diff, testy i możliwość wycofania |
| API działa w wielu silnikach | nie na etapie MVP | najpierw dwa niezależne adaptery przechodzą ten sam zestaw testów zgodności |

MVP jest ukończone dopiero wtedy, gdy jedna mała gra referencyjna przechodzi ten sam scenariusz co najmniej 100 razy z ustalonym progiem niestabilności, a awaria gry nie zawiesza runnera.

## 3. Verified Codebase Evidence

### 3.1 Existing Files and Symbols

Repozytorium ma cztery pliki:

- `godot-agent-sdk.md` - opis architektury i przykłady;
- `game-agent-sdk-konkurencja.md` - analiza rynku i projektów badawczych;
- dwie kopie HTML tych dokumentów.

Brakuje:

- `project.godot`;
- dodatku Godot;
- pakietu Python;
- serwera MCP;
- schematów protokołu;
- gry referencyjnej;
- scenariuszy wykonywalnych;
- testów i CI;
- metadanych Git w bieżącym katalogu.

Kod serwera w `godot-agent-sdk.md` jest pseudokodem, nie działającym serwerem żądanie-odpowiedź. Uruchamia `WebSocketMultiplayerPeer` i wykonuje `poll()`, ale nie odbiera pakietów, nie dekoduje JSON, nie wywołuje `execute_command()` i nie odsyła odpowiedzi. `create_server(9080)` korzysta też z domyślnego adresu `*`, choć sekcja bezpieczeństwa wymaga `127.0.0.1`.

Przykładowy protokół nie określa:

- wersji;
- negocjacji możliwości;
- identyfikatora sesji i rewizji stanu;
- stabilnego modelu błędów;
- kolejności i retencji zdarzeń;
- terminów, anulowania i idempotencji;
- limitów rozmiaru;
- formatu typów Godota nieobecnych w JSON;
- zachowania przy częściowej odpowiedzi lub zerwaniu połączenia.

### 3.2 Existing Patterns to Reuse

Najlepszym kandydatem na fundament Godot MVP jest `godot-e2e`:

- działa z GDScript i standardowym Godotem;
- izoluje grę w osobnym procesie;
- ma gotowy lifecycle, losowy port, synchronizację klatek, screenshoty i pytest;
- otwiera serwer tylko z flagą `--e2e`;
- ma licencję Apache-2.0.

EasyTestBridge jest użytecznym źródłem porównawczym, ale wymaga Godot 4.4+ Mono/C# i .NET 8. Łączenie go z `godot-e2e` w jednej instalacji dublowałoby transport, input, inspekcję, screenshoty i runner testów. Zwiększyłoby też powierzchnię bezpieczeństwa i liczbę obsługiwanych konfiguracji.

GDSnap może pomóc w regresji pikselowej. Nie zastąpi oceny semantycznej obrazu, a surowe porównanie screenshotów będzie wrażliwe na system operacyjny, sterownik, fonty, antyaliasing i czas animacji.

### 3.3 Dependencies and Affected Interfaces

Proponowany podział:

```text
Agent / CI / developer
          |
     CLI | pytest | MCP
          |
    Scenario Runner
          |
  Game Agent Protocol
          |
 Godot Domain Adapter
          |
 godot-e2e transport
          |
   Running Godot game
```

Granice odpowiedzialności:

1. `godot-e2e` odpowiada za proces, transport i niskopoziomowe operacje Godota.
2. Adapter gry mapuje domenowe akcje na wywołania kodu gry i eksportuje stan.
3. Protokół definiuje koperty, wersjonowanie, błędy, zdarzenia i manifest.
4. Runner wykonuje scenariusze, asercje i zapisuje artefakty.
5. MCP tylko publikuje funkcje runnera.
6. Agent naprawczy jest klientem runnera, nie częścią dodatku Godot.

Nie należy opierać rdzenia protokołu na YAML ani MCP. Kanoniczny kontrakt powinien być zapisany w JSON Schema. YAML może być formatem autorskim scenariuszy, a MCP jednym z adapterów wejściowych.

## 4. Implementation Stages

### Stage 0: Product and protocol spike

Zakres:

- wybrać Godot 4.5+ i GDScript jako jedyną macierz startową;
- wybrać jedną małą grę turową jako projekt referencyjny;
- zdefiniować `session`, `capabilities`, `action`, `state`, `event` i `artifact`;
- zbudować cienką warstwę domenową nad `godot-e2e`;
- wykonać `reset -> get_state -> perform_action -> wait_event -> screenshot`;
- uruchomić scenariusz 100 razy.

Nowe artefakty do zaprojektowania:

```text
protocol/
  session.schema.json
  manifest.schema.json
  command.schema.json
  response.schema.json
  event.schema.json
examples/
  board-game/
tests/
  conformance/
```

Kryteria zakończenia:

- wszystkie wiadomości przechodzą walidację schematu;
- stan po resecie jest powtarzalny dla danego seeda;
- każde żądanie ma dokładnie jedną końcową odpowiedź;
- zdarzenia mają jednoznaczną kolejność;
- awaria i limit czasu kończą proces oraz zostawiają logi;
- niestabilność przebiegu mieści się w ustalonym progu, proponowane maksimum to 1%.

Szacunek: 2 tygodnie dla jednego doświadczonego programisty Godot/Python. To rozpoznanie, nie wersja do publikacji.

### Stage 1: Godot MVP

Zakres:

- pakiet adaptera Godot;
- manifest akcji i stanu;
- runner scenariuszy;
- asercje strukturalne;
- logi, screenshoty i JSONL zdarzeń;
- CLI i integracja pytest;
- izolacja sesji, losowy port i token;
- dokumentacja integracji gry;
- testy zgodności na jednej grze.

Kryteria zakończenia:

- instalacja i pierwszy scenariusz zajmują użytkownikowi mniej niż godzinę;
- release build nie uruchamia bridge'a;
- runner rozróżnia błąd gry, błąd kontraktu, błąd asercji i błąd infrastruktury;
- ponowne uruchomienie zapisuje oddzielne, kompletne artefakty;
- Linux CI działa w trybie renderowanym przez Xvfb oraz w trybie bez renderowania.

Szacunek: 6-10 tygodni po Stage 0. Wersja użyteczna dla zewnętrznych projektów wymaga raczej 3-5 miesięcy wraz z dokumentacją, obsługą błędów i macierzą środowisk.

### Stage 2: Visual verification

Zakres:

- stabilizacja viewportu, rozdzielczości, fontów i czasu przechwycenia;
- maski obszarów dynamicznych i tolerancje;
- regresja pikselowa dla kontrolowanych przypadków;
- opcjonalny multimodalny evaluator z zapisanym modelem, promptem i wynikiem;
- rozdzielenie screenshotu viewportu od screenshotu całego okna systemowego.

Kryteria zakończenia:

- znana liczba wyników fałszywie dodatnich na zestawie referencyjnym;
- test logiczny nie zależy od oceny LLM;
- niejednoznaczna ocena obrazu zwraca `inconclusive`, a nie arbitralne `pass`.

### Stage 3: MCP and agent loop

Zakres:

- cienki serwer MCP nad stabilnym API runnera;
- sesje z kontrolą właściciela;
- limity kosztu, czasu i iteracji;
- polityka dozwolonych plików;
- obowiązkowy diff i testy po zmianie;
- wycofanie tylko zmian wykonanych przez daną iterację.

Kryteria zakończenia:

- ten sam scenariusz działa bez MCP przez CLI;
- zerwane połączenie z agentem nie zostawia gry ani procesu MCP;
- agent nie może pisać poza workspace ani odczytywać sekretów;
- pętla kończy się stanem `passed`, `failed`, `inconclusive` albo `budget_exhausted`.

Automatyczna naprawa nie powinna blokować publikacji Godot MVP.

### Stage 4: Second engine

Drugi adapter ma sens dopiero po stabilizacji protokołu w kilku różnych grach Godot. Unity jest tańszym testem przenośności niż Unreal.

Warunkiem rozpoczęcia jest zestaw zgodności niezależny od Godota. Adapter Unity powinien go przejść bez dodawania pól silnikowych do rdzenia protokołu. Jeśli wymaga zmian kontraktu, protokół nie był jeszcze wielosilnikowy.

Szacunek dla produktu obejmującego Godot, Unity i Unreal: 12-24 miesiące dla zespołu z kompetencjami w każdym silniku. Sam fakt istnienia trzech adapterów nie tworzy standardu; potrzebni są zewnętrzni użytkownicy i stabilne zasady kompatybilności.

## 5. Test and Verification Strategy

Minimalny zestaw testów:

1. Testy schematów dla poprawnych i błędnych wiadomości.
2. Testy kontraktowe adaptera na grze referencyjnej.
3. Testy deterministycznego resetu z seedem.
4. Testy kolejności, utraty i przepełnienia bufora zdarzeń.
5. Testy limitów czasu, awarii i wymuszonego zatrzymania procesu.
6. Testy równoległych sesji i alokacji portów.
7. Testy izolacji danych pomiędzy scenariuszami.
8. Testy dużego stanu i limitu rozmiaru wiadomości.
9. Testy screenshotów w kontrolowanym środowisku renderowania.
10. Testy bezpieczeństwa: zła autoryzacja, nieznana akcja, błędny schemat, próba wywołania niedozwolonej metody.
11. Testy zgodności dla każdej wspieranej wersji Godota i systemu operacyjnego.
12. Długie serie powtórzeń mierzące niestabilność, czas i wycieki procesów.

Wynik multimodalnego modelu nie może być jedynym testem akceptacyjnym infrastruktury. Najpierw trzeba udowodnić, że system poprawnie zbiera stan, wejście i artefakty.

## 6. Security, Migration, Compatibility, and Rollback

### Security

- Bridge uruchamia się tylko po jawnej fladze testowej.
- Serwer wiąże się z `127.0.0.1`, używa losowego portu i jednorazowego tokenu.
- Adapter rejestruje dozwolone akcje. Nie udostępnia ogólnego `call_method`, zapisu właściwości ani wykonania skryptu agentowi.
- Protokół ogranicza rozmiar wiadomości, liczbę oczekujących żądań i czas komendy.
- Screenshoty, logi i raporty przechodzą redakcję ścieżek i sekretów.
- Proces agenta działa w osobnym workspace lub worktree z ograniczonym dostępem.

### Compatibility

- Protokół używa wersji major/minor i negocjacji możliwości.
- Manifest oraz zapisane scenariusze przechowują wersję schematu.
- Nieznane opcjonalne pola są ignorowane, nieznane akcje kończą się stabilnym kodem błędu.
- Typy silnika są mapowane na jawne typy protokołu; nie serializujemy bezpośrednio obiektów Godota.

### Rollback

- Rdzeń MVP nie modyfikuje kodu gry.
- Agent naprawczy zapisuje patch każdej iteracji i może wycofać wyłącznie własny patch.
- Migracja scenariuszy pomiędzy wersjami protokołu wymaga walidatora i narzędzia konwersji przed usunięciem starej wersji.

## 7. Complexity and Risks

### Ryzyka krytyczne

1. Semantyka nie jest uniwersalna. Każda gra musi dostarczyć adapter i zdecydować, co ujawnia jako stan oraz akcje.
2. Determinizm wymaga zmian w grze. SDK nie naprawi automatycznie losowości, fizyki, sieci, zegara ani trwałego zapisu.
3. Test „intencją” omija prawdziwy UI. Potrzebne są osobne scenariusze domenowe i scenariusze rzeczywistego wejścia.
4. Ocena wizualna będzie niestabilna i kosztowna. Musi mieć stan `inconclusive` oraz dowody.
5. Istniejące fundamenty są młode. Na 29 lipca 2026 EasyTestBridge ma 8 commitów i brak wydań, a `godot-e2e` 24 commity. Oceny 9/10 w analizie konkurencji są za wysokie bez próby integracyjnej.
6. Wielosilnikowość mnoży problemy lifecycle, wątków głównych, buildów, wejścia, renderowania i CI. Wspólna nazwa metod tego nie usuwa.
7. Brakuje potwierdzonego użytkownika. Nie wiadomo, czy SDK ma służyć twórcom gier, autorom benchmarków, QA czy dostawcom agentów.

### Korekty danych konkurencyjnych

Raport konkurencji wymaga aktualizacji:

- Artykuł GameCraft-Bench raportuje 41,46% dla pierwotnej ewaluacji, ale bieżący ranking repozytorium pokazuje nowszy wynik 65,70% z 20 lipca 2026. Zdanie „najlepszy raportowany wynik” jest więc nieaktualne.
- Aktualna wersja abstraktu GameDevBench podaje 333 zadania, najlepszy wynik 53,8% oraz wzrost GPT-5.4 z 41,1% do 52,0%. Dokument repozytorium podaje 132, 54,5% i 33,3% do 47,7%.
- Data „29 lipca 2026” w nagłówku nie gwarantuje spójności danych. Przy liczbach trzeba zapisywać wersję artykułu albo datę konkretnego rankingu.

### Decyzja go/no-go

**GO** dla dwutygodniowego Stage 0, jeśli celem jest Godot i można wskazać jedną grę referencyjną.

**GO warunkowe** dla Godot MVP po spełnieniu wszystkich warunków:

- 100 powtarzalnych przebiegów;
- jedna zewnętrzna integracja poza grą referencyjną;
- stabilny manifest akcji i model błędów;
- pomiar czasu instalacji i niestabilności.

**NO-GO** na tym etapie dla:

- równoległego wsparcia Godot, Unity i Unreal;
- własnego transportu pisanego od zera;
- łączenia EasyTestBridge i `godot-e2e`;
- uzależnienia MVP od MCP;
- uzależnienia MVP od modelu multimodalnego;
- obietnicy autonomicznej, niezawodnej naprawy kodu;
- pozycjonowania projektu jako standardu przed wdrożeniami zewnętrznymi.

## 8. Open Questions and Missing Context

Przed Stage 0 trzeba odpowiedzieć:

1. Kto jest pierwszym użytkownikiem: twórca gry, QA, autor benchmarku czy agent kodujący?
2. Czy pierwszy projekt używa GDScript, C#, czy obu?
3. Jaka wersja Godota i jakie systemy operacyjne są wymagane?
4. Czy akcja domenowa ma testować logikę bez UI, czy musi przejść przez tę samą ścieżkę co input gracza?
5. Jakie źródła losowości i czasu ma gra referencyjna?
6. Czy stan może ujawniać informacje niewidoczne dla gracza?
7. Jak mierzymy sukces: czas integracji, redukcję niestabilnych testów, skuteczność agenta czy wykryte regresje?
8. Czy projekt ma być biblioteką open source, usługą, czy elementem wewnętrznego harnessu?
9. Jaka licencja jest wymagana i czy zależność Apache-2.0 jest akceptowalna?
10. Czy celem jest protokół do testowania istniejących gier, czy do generowania nowych gier przez agentów? To różne produkty.

## Źródła zweryfikowane 29 lipca 2026

- [godot-e2e](https://github.com/RandallLiuXin/godot-e2e)
- [EasyTestBridge-CS](https://github.com/VOID-VVK/EasyTestBridge-CS)
- [Godot WebSocketMultiplayerPeer](https://docs.godotengine.org/en/4.7/classes/class_websocketmultiplayerpeer.html)
- [Godot Input.parse_input_event](https://docs.godotengine.org/en/4.3/classes/class_input.html)
- [GDSnap](https://github.com/Nokorpo/GDSnap)
- [GameCraft-Bench paper](https://arxiv.org/abs/2606.17861)
- [GameCraft-Bench repository and leaderboard](https://github.com/FreedomIntelligence/gamecraft-bench)
- [GameDevBench v2](https://arxiv.org/abs/2602.11103)
- [AutoUE](https://arxiv.org/abs/2603.07106)
