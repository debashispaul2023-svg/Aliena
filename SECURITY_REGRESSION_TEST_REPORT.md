# Security Regression Test Report — Phase 1 Hardening

Date: 2027-01-01
Base: c294b6985e635f5a351a483edbbbfa05a7afb827

## Review notes

DeepSeek's Phase 1 patch was reviewed before apply. One proposed check was too strict: ZIP entries that set only permission bits (no file-type nibble) were rejected as special files. That would break normal archives created by Python's zipfile. The applied version still rejects symlinks, devices, sockets and FIFOs, and treats permission-only modes as regular files.

## Targeted result

Command:

```bash
PYTHONPATH=. python -m pytest \
  jarvis/tests/test_phase7_f1_zip_safety.py \
  jarvis/tests/test_security_f1_zip_containment.py \
  jarvis/tests/test_phase7_f2_url_policy.py \
  jarvis/tests/test_downloader.py \
  jarvis/tests/test_feature6_final_gaps.py \
  jarvis/tests/test_phase7_f3_mcp_security.py \
  jarvis/tests/test_mcp_runtime.py \
  jarvis/tests/test_mcp_bridge.py \
  jarvis/tests/test_mcp_catalog.py \
  jarvis/tests/test_phase7_f4_desktop_approval.py \
  jarvis/tests/test_feature8_desktop.py \
  jarvis/tests/test_phase7_f7_f8_orchestrator.py \
  jarvis/tests/test_default_parallel.py \
  jarvis/tests/test_orchestrator.py \
  jarvis/tests/test_orchestrator_e2e.py \
  jarvis/tests/test_feature3.py -q
```

Result: passed (exit 0). Full suite was not run in this pass.

## F5 / F6 audit only

Tracked databases: jarvis_memory.db, jarvis_resources.db, jarvis_skills.db.
Row counts are 0 in every table. Not removed. No history rewrite.

archive/JARVIS.py has a GEMINI_API_KEY assignment. The value is a placeholder, not a live key. No credential value is recorded here.

## Not done

- Phase 6F remains BLOCKED.
- Databases not removed.
- Git history not rewritten.
- Real desktop drivers still unwired.
