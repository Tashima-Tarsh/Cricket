# STRIKE//OS research intelligence runtime

Install the optional intelligence dependencies with `pip install -e ".[dev,intelligence]"` (install the CPU PyTorch wheel first for CPU-only use). Run `python -m pytest intelligence_tests -q`. The original backend tests remain separate.

- Catalog: `python -m gl_engine.intelligence`, or GET `/api/intelligence/models` in the existing FastAPI app.
- Local execution: `from gl_engine.intelligence import run`. The trusted Python DAG runtime uses `Call`, `Ref`, and `execute` from `gl_engine.intelligence.runtime`.
- All 36 IDs have executable reference kernels. Catalog dependencies are conceptual architecture; a caller's actual executable DAG explicitly supplies its arguments and references.
- No match data, live feeds, payments, paid entry routing, or guaranteed prediction claims. Neural networks are untrained architectures; synthetic smoke tests do not validate predictive skill.
- The reference simulator and score interpreter are simplified, not certified playing conditions/platform scoring. Roster validation is not a solver; the existing solver remains unchanged. Full player-specific model training, data integration, production workflow, model artifact storage, and scientific calibration remain separate acceptance gates. No production endpoint for remote training or arbitrary execution is exposed.
