# Full-flow diagnostics

Open `pipeline.ipynb` with the `zpi` kernel. The notebook calls the public
`NarrationManager` API for construction, session start, position
updates, waiting narration delivery, acknowledgement, diagnostics and closure.

The first cell contains API keys, backend/DSN/path, research switch,
model settings, context/token/time budgets, manual geocoding, preferences and walk
timing. JSON mode needs no database. PostgreSQL applies pending migrations when storage opens.
After changing implementation code, restart the notebook kernel.

`DEMO_MODE=True` explicitly uses synthetic knowledge, a deterministic demonstration
encoder and labelled model responses, without external calls. Demo scores do not
evaluate semantic ranking or LLM quality. Live mode uses real providers and never
falls back automatically. Existing knowledge can be tested with research disabled.

The receiver runs independently of the GPS producer and continues after the finite
route up to its configured fragment limit. The report includes full research and
narrator inputs/outputs, selected candidates, queue order, history and errors.
Keys and the database URL are not exported. Generated reports and executed notebooks
are stored under the git-ignored `output/` folder.


## Backend integration

`backend_integration.ipynb` exercises unchanged Redis payloads, catalog discovery,
sequential narration without playback acknowledgements, area route-point output,
preference refresh and complete manager/model diagnostics. Start in explicit demo
mode, then choose live providers and optionally real Redis. The notebook keeps
credentials in input fields and excludes them from exported diagnostic reports.

JSON and PostgreSQL are independent stores. Demo data is inserted directly through repository operations; no snapshot import or conversion is provided. Stage settings live in config/config.py.
