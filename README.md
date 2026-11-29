# Financial conditions for household electrification in Great Britain

Computational source code accompanying the article by Efstathios-Al. Tingas. Numerical baseline: v1.0.0. This is a code-only distribution. Source datasets and historical derived input files are not bundled. MCS installation counts were obtained from the [MCS Data Dashboard](https://datadashboard.mcscertified.com/). Historical input filenames, provider URLs where recorded, and SHA-256 checksums are in `metadata/input_inventory.csv`.

## Execution

Use Python 3.13.5 or 3.13.16. The numerical runner requires the standard library only. Obtain the exact input files through lawful access routes, then place them under `external/` according to the `input_path` column. A provider link does not guarantee that a historical version is still obtainable. Historical author-generated inputs also require access to the original archived files. No file is downloaded automatically or substituted with a later release.

```sh
python verify_package.py
python reproduce.py --external external --out full_results
```

For a subset, append `--modules A01 A05 A07 A09 A12` (or select other module IDs). All required inputs must be supplied even for a subset. The runner rejects missing or altered input files, and compares calculated outputs against the frozen hashes. The full runner writes 36 numerical files, including lineage. A13 and certain A11 historical estimates are imported and verified rather than refitted. Full independent reproducibility is conditional on access to the exact 79 input files. The code-only archive does not provide them.

For original production display outputs (not the final manuscript layout):

```sh
python -m pip install -r requirements-p7.lock
python render_production.py --results full_results --out display_results
```

Rendering compares 48 original display file hashes. Platform and font differences may affect figure hashes. The final manuscript Figure 1 is an editorial redraw. Full locally generated outputs can contain third-party counts; do not redistribute them without appropriate permission. No MCS exports, MCS count tables, wholesale market data, property records or original correspondence are included in this archive.

## Attribution and rights

Source publications, providers and analytical procedures are documented in the article and supplement. Source rights remain with their respective owners. The source registry retains historical file identifiers and checksums for exact lineage verification; it does not include those files. No third-party data licence is granted. A software licence may be added by the author when creating the GitHub repository; public visibility alone does not grant an open-source licence.
