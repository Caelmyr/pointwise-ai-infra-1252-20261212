# Raster reference

`register` takes `roll`, `width`, `height`, `threshold`, `pitch`, and `backlash`. Coordinates start at zero. Image width follows the carriage axis. An image row identifies one line of the strip.

`ingest` takes `roll` and `tiles`. Each tile has `x`, `y`, `width`, `height`, `revision`, row-major `values`, and an optional Boolean `valid` vector. True means measured, including a measured zero. Higher revisions supersede lower revisions per coordinate. The same coordinate and revision must agree across repeated or overlapping submissions. An invalid batch has no partial effect. Supply the same `roll` to `source`, `strip`, `intake-report`, and `source-coverage`.

For each center, use the separable `(1, 2, 1)` weights in both axes. Only measured neighbors within this roll contribute. The center is one of the neighbors. Sum intensity times weight and weight over the same contributors. A measured center qualifies when its intensity minus the resulting weighted mean is at least `threshold`. `trace` exposes supporting coordinates, revisions, and coefficients. `cut-check` compares a proposed partition to a whole-region pass. `preview` accepts `block_width` and `block_height` and can limit the emitted centers to an `x`, `y`, `width`, `height` window. Its outer centers still use the appropriate neighbors inside the roll.

`freeze` publishes the full raster and its support. Identical content reuses the current generation. `map` reads a published generation and `map-proof` verifies a center against archived source revisions. `changes` compares a published generation to current input. `map-diff` compares published generations with `before` and `after`.
