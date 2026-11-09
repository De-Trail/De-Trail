# Standalone narration pipeline

`NarrationManager` is the application API. It owns process services and isolated
session state. Each stage is used through its public manager; private clients,
algorithms and synchronous research writers remain implementation details.

```python
from narration import NarrationManager, Position, Preferences
from narration.config import NarrationConfig

manager = NarrationManager.build(
    NarrationConfig(), api_key='...', web_api_key='...'
)
session = await manager.start_session(Preferences('architecture', ('architecture',)))
await manager.update_position(session.session_id, Position(51.11, 17.03))
item = await manager.next_narration(session.session_id, timeout_s=30)
if item:
    # Deliver and play item.text before acknowledging completion.
    await manager.acknowledge(session.session_id, item.narration_id)
await manager.close()
```

The example above is the standalone playback-aware API. The production Redis
adapter uses `reserve_next_narration`, `confirm_delivery` and `release_delivery`.
It tracks delivered text, not confirmed listening, and can issue the next fragment
without a playback acknowledgement. A reserved delivery contains the narration and
its actual POI metadata. `discover_places(position, preferences)` provides a separate
catalog-only planner path. `update_preferences` invalidates undelivered buffers.

`next_narration` waits for readiness independently of GPS and permits one receiver
or unacknowledged playback per session. Taking an item frees the preparation slot.
Acknowledgement marks a fact used; `completed=False` releases it without adding it
to completed history. Used IDs remain for the session, while narrative history and
diagnostic buffers are bounded. Closed session diagnostics have a bounded cache.

| Folder | Public class | Responsibility |
|---|---|---|
| root | `NarrationManager` | Sessions, preparation, delivery reservations and optional playback API |
| `discovery` | `DiscoveryManager` | Catalog-only planner POI selection and persistence |
| `geocoding` | `GeocodingManager` | Cached GPS-to-administrative context |
| `research` | `ResearchManager` | Three concurrent, bounded research lanes |
| `research/wikipedia` | `WikipediaResearchManager` | Immediate excerpts followed by atomic extraction |
| `research/area` | `AreaResearchManager` | District/city sources excluding Wikipedia |
| `research/poi` | `PoiResearchManager` | Overture discovery and selected-POI research |
| `research/web` | `WebResearchManager` | Shared Tavily/DDGS adapter construction and page reads |
| `storage` | `StorageManager` | JSON/PostgreSQL reads, canonical writes and seed import |
| `retrieval` | `RetrievalManager` | Nearest POI, area ancestry and preference ranking |
| `generation` | `GenerationManager` | One self-contained fragment per fact and bounded contexts |
| `queueing` | `QueueManager` | Ready POI FIFO, then area FIFO |
| `models` | `ModelManager` | Independent chat clients and one shared encoder |

`manager.py` is the entry point, `domain.py` defines shared or stage-local values,
`config.py` owns prompts and limits, and `steps.py` names the operations or holds
shared execution helpers. Root `config.py` composes stage configuration. Research
worker implementation is reused in one internal module so shared tool handling
and structural validation are not duplicated across stages.

```text
GPS/preferences -> geocoding -> retrieval -> generation -> queueing -> receiver
                      |             ^
                      +-> research -> storage
```

Research publishes Wikipedia excerpts before its model call. Newly available
material notifies preparation without waiting for GPS. Concurrent updates carry
revisions so an older geocoding response cannot overwrite a newer position.
Research is refreshed when administrative context changes or the user moves
beyond half the discovery radius; updates are coalesced while a run is in flight.

One configurable radius (100 m) selects the nearest POI for future generation.
An exhausted closest POI leaves the area lane available. There is one preparation
task and at most one ready item per lane. Completed POI items always precede area
items, with FIFO completion order within each lane. GPS never removes ready items.
The current playback is not interrupted. Old in-flight work finishes normally,
and the next generation uses the latest context.

Narration uses one claim, its generated supporting contexts, preferences, the last
completed fragment and a snapshot of current playback. Raw source pages are not
sent to the narrator. Emergency excerpts use their own content. Provider prompts
request general descriptions without assumed visibility or direction.

JSON and PostgreSQL canonical writes use same-subject cosine merging at 0.8 and
combine contexts, tags and source references. Original observations are retained.
This experimental threshold can merge conflicting claims; it is not factual
verification. Claim embeddings are reused during retrieval, with a bounded cache
for missing vectors and preference descriptions. No global store snapshot is
required for each GPS tick. JSON remains a single-process adapter; PostgreSQL is
required for independent concurrent writer processes.

`close_session` wakes waiting receivers and cancels its async jobs; `close`
then closes storage and models. Synchronous HTTP calls are bounded by provider
timeouts and cannot be interrupted safely while their threads still run. A failed
generation releases reservations and excludes that fact for this session; errors
are visible in diagnostics rather than replaced by fabricated output.

`diagnostics(session_id)` exports detached JSON-compatible events, research
conversations, selected material, queue state, history and session-filtered model
calls. It excludes configured API keys and the database DSN. Use the notebook for
full-flow inspection. Redis/backend delivery is implemented in `workers/redis_narration`; use its
manager and the backend integration notebook for delivery-confirmed sessions.
Speech synthesis remains in the backend; persisted session recovery is not implemented.
