# Redis integration

`RedisNarrationManager` is the integration API. `RedisStreamWorker` only reads the
stream and schedules bounded jobs. `NarrationManager` remains independent of Redis.
Run a single AI process: session state and JSON writes are process-owned.

## Contract

Input stream: `location:events`. Fields: `session_id`, `lat`, `lng`,
`is_narration`, `include_photos` (Redis string values are parsed explicitly).
Preferences: `preferences:{session_id}`. Narration settings: `narration:{session_id}`.
Output channel: `tour:{session_id}`.

- `is_narration=false`: return `pois` with up to five catalog places, no narration.
- `is_narration=true`: reserve one fragment, publish `pois`, then `narration` with
  the same UUID, then confirm transport delivery.
- Area fragments include one route point at the latest request position, named with the reverse-geocoded address or area. This is delivery metadata, never a catalog Place.
- Each POI has exactly `name`, `photos`, `desc`, `lat`, `lng`. `desc=name` and
  `photos=[AI_MOCK_IMAGE_URL]`; `include_photos` is accepted but currently ignored.
- Errors use `{"type":"error","text":"..."}`.

The adapter reads settings on every request. Preferences are compared semantically,
without exact-tag bonuses or a fixed preference dictionary. Underscores in external
keys are converted to spaces. `language` affects generation. `detail_level`, pitch,
speed and autoplay do not change AI behavior. Backend Redis caches must be updated
for changes to become visible in an active session.

## Delivery lifecycle

Reserved fragments are not marked heard. A successful publish confirms delivery;
a failed publish releases the same fragment for retry. No playback-completed event
is required. One active narration request per session is coalesced; pending planner
requests use latest-position-wins before publication. Different sessions run
concurrently under a configured limit. GPS changes do not discard ready narration.
Preference/language changes invalidate undelivered buffers, not delivery history.

A publish with zero subscribers releases the fragment for a later retry.
Redis Pub/Sub does not acknowledge mobile receipt. A partial publish can be replayed
with the same UUID; exactly-once delivery is not guaranteed. A process restart loses
session history and buffers. The stream cursor is process-local, matching the
existing transport; it is not a durable consumer-group job queue.

The existing mobile client receives area route points through the same POI contract,
so it can show their address, image and map marker. Every narration remains a separate
route-history entry, including when the user stays at the same position. Repeated POI fragments can produce
repeated backend route-POI rows. AI does not know planned stops or actual playback
completion. Position is only as recent as the last backend event.

## Resources and diagnostics

Idle sessions are removed after `AI_SESSION_IDLE_S`; missing Redis metadata gets
at least a 60-second grace interval. Active jobs are not removed by cleanup.
Model calls are bounded process-wide with `AI_MAX_MODEL_CALLS`. Request deadlines
also cover waiting for a slot. Provider calls running in synchronous threads cannot
be forcibly interrupted: their configured network timeouts still apply at shutdown.
The graceful-shutdown budget produces a warning, not unsafe closure of HTTP sessions
or database resources while a research thread is still using them. Final drain can
therefore exceed that budget and wait for provider timeouts.
No synthetic content is used on service errors.

Use `narration/diagnostics/backend_integration.ipynb` for exact inputs/outputs,
model traces, catalog decisions, delivered history, timings, and stored records.
Its default demo uses explicit offline adapters. Real Redis mode uses a unique
namespace and subscribes to the actual output channel.
