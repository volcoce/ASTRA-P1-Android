# NGC 6819 fixed-WCS residual morphology audit — #52

Preregistered in f7f5fcd7778a0c6dce6dca74d23ef6d1dae711b3. Frozen run 50060697589 at e7fe36a7a98e7fe260d3171799d4aa722406d42c. Research only; NGC 6819 remains INCONCLUSIVE. No WCS adjustment, new association, holdout-coordinate access, FGS transfer, covariance, planetary admission, threshold change or production change.

## Reproduction

Save GitHub Actions artifact ZIPs 17120348555 (source), 17121921026 (detectability), and 17100506222 (PSF) as ngc6819-source.zip, ngc6819-detectability.zip and ngc6819-psf.zip in a directory. Run:

```sh
OPENBLAS_NUM_THREADS=1 python scripts/audit-jpl-hst-ngc6819-morphology.py DIRECTORY OUTPUT
```

Local independent NumPy/SciPy implementation reads unmodified FITS arrays, and reuses frozen nominal training coordinates; no Gaia CSV or reserved positions needed. All three archive SHA256 and CRC checks passed, 12/12 FITS sizes and member digests verified, PSF member hash confirmed. Six image chips, 770 quality training exposure-source records (including three edges); all IDs verified as training partition. 7x7 stamps preserve SCI, ERR, DQ, model template, predicted model, valid mask and standardized residuals; nearest image peaks are anonymous diagnostic distances and signed vectors, not cross-identifications. The local execution was split after four chips due to an execution time limit; a resumed third visit exposed an overly restrictive local 20-pixel masked minimum, corrected back to the original 12 before processing the third visit. The first four chips already reproduced the original fit presence and numerical results. Repository script uses the original 12-pixel rule throughout. No scientific threshold was changed.

## Results

All peak and detection counts reproduced. Maximum relative discrepancy across original flux, background, uncertainty, SNR and reduced chi-square values: 1.3181e-13. Maximum distance discrepancy: 1.1369e-13 pixel.

| Visit | SCI | UVIS chip | Training occurrences | Median anonymous peak dx (px) | dy (px) | Median radial peak distance (px) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 01 | 1 | 2 | 103 | -3.6731 | 2.0449 | 4.2198 |
| 01 | 2 | 1 | 115 | -3.6768 | 2.2356 | 4.3063 |
| 02 | 1 | 2 | 139 | -5.5016 | -1.0462 | 5.6973 |
| 02 | 2 | 1 | 164 | -5.0925 | -0.6522 | 5.1376 |
| 03 | 1 | 2 | 135 | 0.5886 | 1.8984 | 2.0542 |
| 03 | 2 | 1 | 114 | 0.6206 | 2.1560 | 2.2842 |

Peak vectors computed on all training-quality occurrences with no clipping. In the 137 original high-SNR strict fits with a v1 detection within 3 px (all visit 03), median detection vectors are (0.57785,1.85144) and (0.63500,2.06539) px on SCI1/2; median signed residual dipole cosine to these vectors is 0.999234 and 0.999485, minimum 0.987130 and 0.993414. The directional alignment is strong evidence of nominal-position/template mismatch, but nearest-peak vectors are not verified star identities or absolute astrometric offsets. No shift was applied.

96 synthetic injections (48 per chip), independent raw oversampled grid sampling versus cubic spline and bilinear spatial interpolation at quarter-pixel phases: maximum template error 8.33e-17, flux error 1.10e-11 electrons, background error 1.92e-13 electrons, reduced chi-square 4.89e-26; explicit zero/one-index arithmetic agrees exactly. Intentional +1-pixel x displacement produces minimum reduced chi-square 21122.85 for the injected flux and ERR. The detector mapping agrees with Photutils 2.3.0 STDPSF reader (detector_id=1 UVIS2, 2 UVIS1); grid contains 56 planes, 101x101 samples, seven x and eight combined y grid positions, fourfold oversampling. Both SCI/ERR headers use ELECTRONS, both chips 2051x4096, LTV zero and LTM identity, active IDC_2731450pi, EXPTIME=10, gain 1.5, PCTECORR/FLATCORR/PHOTCORR COMPLETE. No unit mismatch demonstrated.

The independent FITS implementation does not recompute the full distorted celestial WCS or its one/zero-origin sky roundtrip; original frozen projections used unchanged, active IDC confirmed, no headerlet restoration needed. Matching SCI/ERR units does not validate absolute ERR calibration, PSF focus or all residual systematics. No new acceptance is warranted. Next: preregister independent nominal pointing and projection-convention audit using original metadata and training-only frozen inputs without applying any translation, testing full distorted WCS inverse/forward and observer conventions; separate guide metadata checks from FGS reconstruction. Only after independent proof consider a separate preregistered registration decision.

References: https://github.com/astropy/photutils/blob/2.3.0/photutils/psf/model_io.py and https://github.com/astropy/photutils/blob/2.3.0/photutils/psf/gridded_models.py . Keep #107 draft, #52/#23 open, JS authoritative.
