# Examples

`pdf/` contains small CDM-like PDF files for manual smoke testing and demos.

| File | Purpose |
| --- | --- |
| `cdm_high_risk_operational_case.pdf` | High-risk conjunction case. The system should extract key fields and recommend immediate avoidance when rules are met. |
| `cdm_low_quality_missing_probability_case.pdf` | Low-quality / incomplete case. The system should report insufficient data when collision probability is missing. |
| `cdm_sgp4_consistent_reference_case.pdf` | Synthetic SGP4 consistency reference. Use it only to verify the validation path. |

These files are generated from `backend/tests/fixtures/` by `scripts/generate_pdf_cases.py`.
