# Storage and instrument reference

`roll` validates the strip geometry and worker windows. `tiles` stores the source journal and the latest revision per coordinate. `stencil` reconstructs separable integer totals from the selected revisions. `maps` publishes immutable generations and retains their individual source references. `stage` stores the instrument frontier and motion budget. `optics` preserves raw pulses and projects them onto the strip. `inspection` records nominations and completed photos. CLI and HTTP use the same dispatcher and transaction boundary for each operation.

## Instrument protocol

`open-stage` takes `roll`, `job`, starting `x`, row `y`, and total `stroke` in columns. A job starts facing east and references the current published map. Its position and remaining stroke represent completed travel. `turn` takes the new `direction` and increments the approach counter on a reversal. Reversing at rest does not move the probe. `forecast` accepts a list of `points` and compares visit orders. `near-stage` classifies new and removed candidates in relation to the current position.

`nominate` takes `job`, `ticket`, `x`, and `y`. It uses the job's map and direction. Issuing a nomination does not move the stage. `pulse` takes `job`, a unique `pulse` token, integer `encoder`, `direction`, `turn`, and a `sha256` checksum for the instrument capture. For a column `x`, the nominal east encoder is `x * pitch`. The nominal west encoder is `x * pitch + backlash`. `align` can diagnose a saved pulse against the current approach and optionally the supplied target `x`.

`ack` takes `job`, `ticket`, and `pulse`. A successful receipt updates position and the remaining stroke. `photos`, `photo-proof`, and `motion-log` read the accepted capture and travel history. Supply `job` to all instrument operations after opening the job.
