# Independent position reference v1 — #52

Status: acquisition and immutable archive complete; candidate comparisons and engine acceptance remain open. No production activation.

## Identity and reproduction

- Preregistered request matrix: [5842164](https://github.com/volcoce/Astra/commit/5842164fc6eee2033f87d6142e818c72f6c6630e), [manifest](../tests/fixtures/jpl-position-matrix-v1.json).
- Exact acquisition head: [84874f2](https://github.com/volcoce/Astra/commit/84874f26920f0f3dfe73396022297088fd480bc7); tested merge commit `d4c5bf04b267d9c924ee694510937eed428ee687`.
- Successful acquisition: [49776928823](https://github.com/volcoce/Astra/actions/runs/49776928823), artifact 16989761601. The exact archive (5,730,566 bytes, 1,399 files) was verified and committed in [4d6a630](https://github.com/volcoce/Astra/commit/4d6a630d7b37e8e408679235642c4dfaaa8dbb59) by the successful [archive workflow 49781463319](https://github.com/volcoce/Astra/actions/runs/49781463319). The one-time writer has been removed. No direct write to main.
- Durable fixture: [jpl-position-reference-v1.zip](../tests/fixtures/jpl-position-reference-v1.zip). It contains the original responses, complete request and transport metadata, normalized positions, source manifest and original freeze record. Do not refresh or overwrite v1. The acquisition workflow now restores the committed archive and verifies it offline when present. New research acquisitions require a separate declared dataset version.

| File / identity | SHA-256 |
| --- | --- |
| ZIP | `90d484ef097d79d2a2516728cd53132372f94845ecd0d293f1d887343b975c17` |
| positions.csv | `898f3ef15a9c7a1c756ea1318269eb9715725dc01f819312bfd05d79891c0988` |
| source.json | `b2867fcf9aecc4556ae57e88f2e98168251a21fa43fd739b3a00579ece5802b7` |
| Preregistered matrix | `c7811f87a13e141448028701eca0b71ce1fc0631bb56ae0ded8757186704237f` |
| Acquisition script | `124a8343b4c4f94d0c2fb6caee57541b865d60d6879cfff2d914115935e7f374` |

## Coverage and verification

All 30,070 required base target/epoch pairs are present (3,007 per target); 4,069 additional unique positions yield 34,139 total, with no duplicate pair or missing base pair. Full TT envelope 1897-01-01 00:00:00.000 through 2103-12-31 23:59:59.999. The 698 source batches have matching raw hashes, metadata, model/center headers and API version. The returned JD and four source angles match the corresponding normalized source columns for all rows; maximum returned JD deviation is 0.00003456 s. Independently reconstructed TT label-to-requested-JD rounding is at most 0.00000288 s. All 698 POST multipart body hashes were independently recomputed and matched. ZIP CRC and SHA-256, source and position hashes, acquisition script and preregistered matrix hashes passed. The archive job rechecked the pinned script and manifest against the checked-out branch. The independent archive inspection verified source data and provenance, not a second ERFA numerical transform.

| Body | NAIF target | Total | Wrap candidates | Station candidates |
| --- | ---: | ---: | ---: | ---: |
| Sun | 10 | 3,289 | 6 | 0 |
| Moon | 301 | 3,289 | 80 | 0 |
| Mercury | 199 | 3,565 | 8 | 39 |
| Venus | 299 | 3,519 | 6 | 10 |
| Mars | 4 | 3,379 | 4 | 6 |
| Jupiter | 5 | 3,420 | 1 | 10 |
| Saturn | 6 | 3,420 | 1 | 11 |
| Uranus | 7 | 3,419 | 1 | 12 |
| Neptune | 8 | 3,419 | 1 | 12 |
| Pluto | 9 | 3,420 | 1 | 12 |
| Total | | 34,139 | 109 | 112 |

606 rapid-Moon pairs and 54 minimum solar-separation cases; coverage failures: none. These are sample-selection candidates, not independently verified exact event times or exhaustive event discoveries. No missing reference batch.

## Limits

JPL Horizons File API 1.0, DE441 target and observer, Earth center 399, explicit TT, quantities 31 and 45, ICRF apparent airless angles; quantity 45 converted with pinned ERFA 2.0.1.5 / NumPy 2.2.6. Targets 4–9 are system barycenters, not physical centers. The transport cap of 50 after the earlier 80/100 response does not change the preregistered dates, adaptive selection or thresholds. See failed runs 49774977769, 49775089647 and 49776006835 for transport evidence.

No ASTRA comparisons on this corpus have been performed. Preserve the 0.1 arcsec matched-model maximum longitude/latitude screen for each target, the 0.0001 arcsec same-kernel implementation gate, previous numerical and regression gates, and separate JS diagnostic screen. DE442/DE441 Uranus and Neptune cross-model failures remain explicit; this corpus is not a DE442-specific independent physical accuracy certification. The #52 position accuracy gate remains open until comparisons and model limitations are evaluated. #23 remains open. The JS runtime remains authoritative.
