---
description: Run a web/UI performance audit via the web-performance-auditor persona
---

Target Streamlit UI performance, rendering overhead, caching with `@st.cache_data`, and component load times:
1. Scan UI code (`app.py`, `ui/*.py`) for structural anti-patterns (unnecessary re-runs, missing session state caching, heavy imports on every run).
2. Report findings categorized by potential impact with actionable recommendations.
