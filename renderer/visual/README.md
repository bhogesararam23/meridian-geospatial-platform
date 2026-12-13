# Renderer visual + label regression (GEO-0011 M9-F)

The web map's `config.js` `apiKey` is a **publishable** key: set
`allowed_origins` to the map origin. Never paste an operator key
(empty `allowed_origins`) into `MERIDIAN_BROWSER_API_KEY`.

Real Chromium (SwiftShader WebGL2), the real engine, and a committed
real-coordinate fixture (`fixtures/scene.pmtiles`, regenerate with
`python renderer/fixtures/make_scene_pmtiles.py` — byte-deterministic).

```
cd renderer && npm run test:visual            # check
cd renderer && node visual/run.mjs --update   # rewrite the golden (review the PNG diff!)
```

What it checks (22 checks):

* **Geometry pixel golden** (`golden/alps-geometry.png`): <= 25 px may differ
  by > 8/255. SwiftShader output was bit-identical across runs here.
* **Label placement invariants** (never pixel goldens — label pixels depend on
  host fonts): no two placed labels overlap; every dropped label is blocked by a
  placed label of >= priority; Zürich (402k) displaces Dübendorf (28k, ~4 px
  away); Milano (1.37M) is placed; text pixels reach the canvas (labels-on vs
  labels-off render differ around Zürich).
* **Script coverage**: Latin/Greek/Cyrillic/Hebrew/Arabic render with real
  glyphs; tofu (missing-glyph) labels are reported by `textMissing()` and
  are NOT counted in `textCoverage()`.
* **Layer contribution**: fill, road line and point layers each change pixels;
  a `line` layer over polygon features draws nothing (deliberate guard from the
  GEO-0006 review, finding #1).

Mutation-tested: inverting label priority and widening the road line each make
the run fail.

Limits: not run in CI (needs a browser); the geometry golden is bound to this
Chromium/SwiftShader build — regenerate it on a new environment; only one
fixture scene; text shaping quality (as opposed to glyph presence) is not
judged.
