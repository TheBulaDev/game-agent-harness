# VisualProbe V1

VisualProbe V1 jest opcjonalnym kontraktem dla projektu Godot, przeznaczonym do
testów modeli i renderów przez `game-agent-harness` 0.2.0. Normatywne definicje
JSON są w `protocol/manifest.schema.json` i `protocol/visual-probe.schema.json`.

## Manifest

Gra zwraca go przez `agent_get_manifest()`:

```yaml
protocol_version: "0.1.0"
capabilities: [domain_action]
visual_probe:
  version: 1
  targets:
    solar_panel:
      views: [front, back, left, right, top]
      render_passes: [beauty, silhouette]
      max_resolution: {width: 1280, height: 720}
      variants:
        tilt:
          type: number
          default: 0.0
          minimum: -1.0
          maximum: 1.0
```

`capabilities` to wyłącznie lista unikatowych stringów. Nie jest nośnikiem
konfiguracji VisualProbe; obiekt `visual_probe` występuje tylko top-level.
Nazwy targetów mają 1–64 znaki `[A-Za-z][A-Za-z0-9_-]*`.

## Publiczne metody

| Metoda | Parametry | Wynik |
| --- | --- | --- |
| `agent_get_manifest()` | brak | Manifest protokołu. |
| `agent_prepare_visual_capture(request)` | `target`, niepuste unikatowe `views` i `render_passes`, `resolution`, `projection: orthographic` | `{ok: true, count}`; przygotowuje kolejkę obrazów. |
| `agent_read_visual_capture()` | brak | Jeden obraz `{ok: true, images: [image], renderer}`. Wywoływać aż do `count`. |
| `agent_inspect_geometry({target})` | target z manifestu | `{ok: true, geometry_snapshot}`. |
| `agent_apply_visual_variant({target, values})` | tylko zarejestrowane wartości o właściwym typie i zakresie | `{ok: true, token}`. Jedna aktywna wariacja naraz. |
| `agent_restore_visual_variant({token})` | token z apply | `{ok: true}`. |

`image` zawiera `key`, `view`, `render_pass`, `width`, `height` i PNG jako
`png_base64`. `renderer` zawiera `projection: orthographic`,
`source: SubViewport`, `godot_version` oraz `platform`. Maksimum V1 to pięć
widoków, sześć passów, 30 par i 1280×720 pikseli. Harness przyjmuje maksymalnie
10 MiB zdekodowanego PNG na obraz oraz 40 MiB na komplet capture.

V1 nie publikuje `agent_capture_visual`; capture jest celowo dwufazowe, aby
render SubViewport dostał klatki pomiędzy kolejnymi odczytami.

## Błędy i izolacja

Błąd ma `{ok: false, error: {code, message}}`, gdzie `code` jest jednym z:
`visual_probe_unavailable`, `unknown_visual_target`, `unsupported_view`,
`unsupported_render_pass`, `invalid_visual_variant`, `invalid_visual_request`,
`visual_capture_failed`, `visual_capture_not_ready`.

Każdy scenariusz VisualProbe uruchamia osobny proces Godot. Błąd capture kończy
sesję; serwer czyści kolejkę i przywraca wariant po timeoutcie lub rozłączeniu
klienta. Transport wymaga losowego tokenu E2E, binduje `127.0.0.1` i po 10 s
bez handshake rozłącza klienta. W tym trybie zdalnie nie są dostępne ogólne
`set_property`, `call_method`, `change_scene`, `batch` ani `screenshot`.

## Baseline i artefakty

Baseline to `scenarios/baselines/<id>/metadata.json` oraz PNG pod
`images/<target>/<view>-<pass>.png`. `metadata.json` wymaga wersji
VisualProbe, wersji Godot, platformy, renderera, rozdzielczości oraz mapy
`<target>:<view>:<pass>` → względna ścieżka PNG. Niezgodne metadane kończą
porównanie jako błąd konfiguracji przed analizą pikseli.

Artefakty runu trafiają do `visual/targets/<target>/`; warianty do
`visual/targets/<target>/variants/<id>/`. Harness czyta wyłącznie ograniczone
rozmiarem zwykłe pliki, bez podążania za symlinkami.

`gameplay`, perspektywa, Compatibility renderer, ścieżki węzłów, zdalne nazwy
metod, ścieżki zapisu klienta oraz automatyczne generowanie baseline nie są
obsługiwane przez V1.
