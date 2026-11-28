# Performance

No performance benchmark is available. Analysis and API serving currently load JSONL records into memory; use bounded extracts. Processing the full NYC history requires columnar storage, chunked execution, indexed queries, pagination, and measured resource budgets. A published benchmark should report the machine, dataset snapshot, cold or warm cache state, and elapsed time.
