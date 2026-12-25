# 3D-LAND / LANDGEN Validation Report

Validation date: 2026-12-25

## A. Project status

- **Repository:** `supreethcr2006/3D-LAND`
- **Branch:** `vamshi`
- **Latest commit:** `5ffb55a` — `Merge project integration and complete LANDGEN 3D updates`
- **Merge state:** no `MERGE_HEAD`; no merge in progress.
- **Initial Git state:** clean, with no staged or unstaged changes.
- **Final Git state:** no staged or unstaged changes. The editable ML package installation generated untracked `ml/src/landgen_ml.egg-info/`; this report is also a new untracked file. Neither was staged, committed, or pushed.
- **Repository code changes:** none. No reproducible application-code defect required a source change.

## B. Module validation

The “previous result” column repeats the historical figures supplied in the task and is not treated as fresh evidence.

| Module | Previous reported result | Actual new result | Status |
|---|---:|---:|---|
| Backend | 242 passed | 242 passed | Pass |
| ML | 12 passed | 12 passed | Pass |
| Graphics | 144 passed | 144 passed | Pass |
| Browser viewer | 24 checks | 23 checks passed against a newly generated GLB | Pass |
| Flutter focused tests | 5 passed | Full suite: 39 passed, 1 opt-in test skipped; separate live integration test: 1 passed | Pass |
| Flutter full tests | Pending | 39 passed, 1 skipped | Pass with expected opt-in skip |
| Flutter analyzer | Pending | 58 info-level diagnostics; 0 warnings and 0 errors. Strict command exits nonzero for infos; `--no-fatal-infos lib test` exits successfully. | Review informational diagnostics |
| Building/terrain export | 1 passed | Existing graphics tests passed; the live generated demo GLB did not contain buildings or terrain. No Blender render. | Unit coverage passed; live scenario not exercised |
| Supabase | Pending | Offline auth/persistence tests and migration SQL generation passed; no live credentials or database configured. | Live integration blocked |
| End-to-end workflow | Pending | Flutter client completed a live backend create/classify/rule-list/validate/recommend/compare/CSV-upload/GLB-download test. Browser viewer separately loaded a generated GLB. Saved-project cloud workflow was not run live. | Partial; not full E2E |
| Karnataka planning rules | Pending | All four registry rule sets remain unverified, empty, and non-mandatory. One official 2025 outside-LPA regulation source was located; no values were added. | Not legally verified or implemented |
| Performance/concurrency | Pending | Local sample measurements below; two concurrent generation requests completed without error. | Pass for tested local samples |

### Test commands and results

- `python -m pytest -v` from the repository root: **398 passed** in 57.82 seconds (242 backend, 144 graphics, 12 ML).
- `python -m compileall -q backend/app backend/tests ml/src ml/tests ml/training graphics-3d/src graphics-3d/tests`: passed.
- Flutter 3.50.4 / Dart 3.14.4, matching the frontend's Dart SDK constraint:
  - `flutter pub get`: passed; `frontend/pubspec.lock` did not change.
  - `flutter analyze --no-pub`: 58 info-level diagnostics and no warning/error-level diagnostics; strict invocation exits 1 because infos are fatal by default.
  - `flutter analyze --no-pub --no-fatal-infos lib test`: completed successfully with the same 58 infos.
  - `flutter test --no-pub`: **39 passed, 1 skipped**. The skipped case is the explicitly opt-in live backend test.
  - `flutter test --no-pub --dart-define=LAND_API_INTEGRATION_URL=http://127.0.0.1:8765 test/land_backend_integration_test.dart`: **1 passed** against the running backend.
- Browser harness `graphics-3d/viewer/tests.html` using headless Chromium and a freshly generated `park_common_area_layout.json` GLB: **23 passed**. It covered GLB loading, camera presets, rotation, pan, zoom/reset, projection, plot/road/shared-area selection and metadata, reload, and expected invalid-file handling.
- `alembic upgrade head --sql` in offline mode: generated 295 lines of SQL, including PostGIS setup and nine RLS-enabling statements. No live migration was run.
- FastAPI started with the documented `app.main:app` entry point. Runtime checks: `/` and `/health` returned 200; `/ready` returned 503 because no database is configured; valid geographic boundary validation returned 200 and local-metre coordinates; out-of-range longitude returned 422.
- The database readiness endpoint's 503 is the truthful configured state; health success is not evidence of database availability.

The first root test attempt had three texture tests fail because Pillow, an optional graphics dependency, was not installed. Installing `graphics-3d/requirements-textures.txt` resolved those environment-only failures; the complete root suite then passed. Initial Uvicorn startup also exposed that the interpreter had not installed the repository's `landgen_ml` package, as required by the backend setup instructions. Installing it enabled startup; this created the untracked packaging metadata listed above.

## C. Bugs and fixes

- No application-code bug was reproduced after installing the dependencies declared by the repository.
- No production source, test, or dependency-manifest file was changed, and no regression tests were needed.
- The 58 Flutter analyzer findings are infos (style suggestions, SDK deprecations, and import conventions), not errors or warnings. They were not mass-edited because doing so would broaden the task and several deprecations warrant a deliberate Flutter/material migration.

## D. Files modified or generated

- `FINAL_VALIDATION_REPORT.md` — this requested validation report.
- `ml/src/landgen_ml.egg-info/PKG-INFO`
- `ml/src/landgen_ml.egg-info/SOURCES.txt`
- `ml/src/landgen_ml.egg-info/dependency_links.txt`
- `ml/src/landgen_ml.egg-info/top_level.txt`

The four `egg-info` files were produced by `pip install -e ml` for the live backend startup check. No code or dependency manifests were modified.

## E. Integration status

- **Backend ↔ ML:** the package imports in the running backend; the checked-in pairwise model loads and the 500-scenario synthetic dataset validates as 400 training / 100 holdout scenarios. The ranker only compares candidates after independent geometry/constraint validation. Reported 90% accuracy and 0.3875 log loss are against the synthetic geometry objective only, not real-world preference or compliance.
- **Backend ↔ Graphics:** backend and graphics tests pass; the live Flutter integration generated and downloaded a GLB through the backend. A separate Phase 3 CLI run exported and reloaded an 8-mesh parks/common-area GLB.
- **Backend ↔ Flutter:** the opt-in Flutter API integration passed against the live local FastAPI service, including JSON and CSV generation and binary GLB download.
- **Flutter ↔ 3D viewer:** Flutter model-coordinate and GLB-response tests pass; the Flutter web application launched in Chromium without page-level JavaScript errors. An automated browser test did not drive a downloaded API response directly into the Flutter viewer.
- **Supabase ↔ frontend/backend:** mocked/SQLite persistence and auth/session tests pass, but there was no `.env`, live database, Supabase URL/key, or live storage verification.
- **GLB export ↔ browser viewer:** the actual generated GLB loaded in the browser viewer and passed all 23 applicable harness checks.

## F. Demonstration readiness

1. **Does the backend run?** Yes, locally; health and generation requests were exercised.
2. **Does the Flutter frontend run?** Yes, the Flutter web server launched and loaded in headless Chromium; widget tests passed.
3. **Does land subdivision work?** Yes, backend and graphics suites pass; live API scenarios generated layouts, including a 220-plot sample.
4. **Does 3D model generation work?** Yes, backend-to-graphics generation and the Phase 3 CLI produced real GLBs.
5. **Does GLB export work?** Yes, export/reload tests and a live generated artifact passed.
6. **Does GLB downloading work?** Yes, the backend download route and Flutter integration's GLB signature check passed.
7. **Does saved-project functionality work?** Offline/mocked and SQLite tests cover the flows; live persistence is unverified.
8. **Was Supabase live connectivity verified?** No.
9. **Were Karnataka planning rules officially verified for application use?** No. A central IndiaCode record for 2025 outside-LPA regulations was located, but no jurisdiction-specific rule set was promoted to verified or enabled.
10. **Is the complete project ready for the final demonstration?** It is ready for a local subdivision/GLB/viewer demonstration. It is **not** verified as a complete cloud-persistence or legally compliant demonstration; do not claim live Supabase or regulatory compliance.

## G. Remaining blockers and limitations

- **Database/Supabase:** no repository-root `.env` or live credentials were present. `/ready` correctly returned 503. Cloud database, PostGIS, RLS with distinct identities, private Storage, persistence across restart, and live project CRUD remain unverified. Only offline migration SQL was generated.
- **Planning rules:** `backend/planning_rules/registry.json` contains four rule sets with `government_source: null`, `rules: {}`, `mandatory_rules_applied: false`, and `unverified_pending_source`. The official IndiaCode record for the *Karnataka Town and Country Planning (Development of Land in areas other than Local Planning Areas) Regulations, 2025* is [here](https://indiacode.gov.in/server/api/core/bitstreams/39a7c1d4-a9dc-4e37-b449-523a0a16c82c/content). Search-indexed text identifies its limited outside-LPA scope and 2025 publication; direct retrieval did not permit clause-by-clause verification in this run. No numerical values were imported. A current primary BDA source and parcel-specific jurisdiction/applicability were not verified.
- **Flutter analysis:** 58 informational diagnostics remain. There are no analyzer errors or warnings; the strict default invocation is nonzero due to info severity.
- **Blender:** Blender was unavailable, so no actual Blender rendering or visual review was performed. Python geometry, GLB reload, and browser validation did run.
- **Live generated building/terrain scenario:** the representative API-generated GLB used roads, plots, a park, and common area, but no buildings or terrain. Existing graphics unit tests cover building and terrain functionality; no live backend-generated scenario covered those features.
- **Full application E2E:** API generation and Flutter client workflows passed, and the viewer separately loaded a generated GLB. Live saved-project persistence and a complete browser interaction from land entry through cloud save/reopen were not verified.
- **Performance scope:** measurements are single local runs, not production benchmarks; memory profiling and long-duration/concurrency stress testing were not performed.
- **Packaging artifact:** `ml/src/landgen_ml.egg-info/` was generated by editable installation and remains untracked. No commit or push was made.

## Performance and concurrency measurements

Measured against a local Uvicorn instance with generated artifacts isolated under a temporary directory:

| Scenario | Plots | Generation request | GLB size |
|---|---:|---:|---:|
| 60 × 40 m rectangular parcel | 30 | 2.022 s | 82,072 bytes |
| Irregular 60 × 40 m parcel | 22 | 1.313 s | 67,400 bytes |
| 150 × 100 m parcel / higher count | 220 | 3.922 s | 497,568 bytes |
| Two concurrent 60 × 40 m requests | 30 each | 1.928 s total; 1.858 s and 1.848 s per request | 82,072 bytes each |

Local model download responses took approximately 2–9 ms in these runs. The 220-plot GLB reloaded through Trimesh with 445 scene meshes. These figures are environment-specific smoke measurements, not service-level guarantees.

## Final Git safety

No branch change, staging, commit, push, merge finalization, or destructive Git command was performed. At report completion, the expected status is branch `vamshi`, no staged or unstaged changes, and two untracked paths: this report and the editable-install `ml/src/landgen_ml.egg-info/` directory.
