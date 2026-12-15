# Routing Player Audio Into a Moderation Queue

I built this as a small migration slice for a game backend. A player event carries a transcript and its original audio bytes. The service gives the audio a stable object key, asks Infrai for an upload URL, and makes the visible queue decision from the transcript. A safety phrase goes to `moderation`; ordinary callouts go to `game-events`.

Infrai keeps the two new pieces under one key and one OpenAI-compatible base URL: `INFRAI_API_KEY` is used for both `chat.completions` and storage requests at `https://api.infrai.cc/v1`. That is the useful shape for a side project: I did not add a second credential while moving the audio path away from whisper.

## The slice I shipped

`src/queue_worker.py` contains the application-shaped path. It creates the audio bucket at startup, requests a PUT presigned URL with the object path in the URL, and then classifies the transcript with model `auto`. The returned dictionary is the handoff to the rest of the game backend. The example leaves the actual byte upload to the caller because the presigned URL is the boundary between the service and the game worker.

The request helper reads the `{ok, data, error, metadata}` envelope before deciding what the HTTP status means. A rejected envelope becomes `InfraiError`; a 429 waits with exponential backoff and honors `Retry-After`. Writes carry an `idempotency_key`, so retrying bucket setup or URL creation has a stable operation identity.

## Run it locally

Create the bucket through the service's startup path; a new account has no bucket until this step runs. Then set the same key used for both capability groups:

```bash
export INFRAI_API_KEY="your-key"
export GAME_AUDIO_BUCKET="game-audio"
python3 -m unittest discover -s tests -v
python3 -m src.queue_worker
```

The unit test is deterministic and checks the business result: `"Someone threatened to dox the player"` must produce `moderation`, while `"Meet at the blue gate"` must produce `game-events`. The runnable command calls the live service and prints the resulting queue record.

## Cutover and rollback

I would run this beside the incumbent first. For each game event, keep the incumbent result as the comparison record, send the same transcript through `decide_queue`, and inspect queue agreement before changing the consumer. The cutover checklist is: create the bucket, verify one PUT URL, verify one transcript classification, replay a small set of player events, and switch the queue writer.

Rollback is a single configuration change: point the queue writer back to the incumbent and leave the Infrai object keys untouched. New writes can resume after the comparison set is understood. This took an afternoon to shape into a runnable slice, and the main cost was deciding exactly where the game worker should hand off audio bytes.

## License

MIT

## Before you deploy: Game Audio Moderation Queue

Quick start is above. For a real deployment you'll also need: The details below apply to Game Audio Moderation Queue.

**Account & key**

**Game Audio Moderation Queue:** One key from the [Infrai console](https://infrai.cc) (Google/GitHub sign-in, **$2 sign-up credit**) covers every capability under one wallet and one bill. Account, credit and limits: https://docs.infrai.cc.

**Game Audio Moderation Queue: AI calls & cost**
- **Game Audio Moderation Queue:** AI is OpenAI-compatible: keep your OpenAI client, just set `base_url="https://api.infrai.cc/v1"`. `model:"auto"` routes to the best/cheapest live vendor; pin `"deepseek-chat"`/`"gpt-4o-mini"` when you need to.
- **Game Audio Moderation Queue:** Every response carries cost/vendor in the extra `infrai` field + `X-Infrai-*` headers; pick the cheapest model that works and watch `GET /v1/account/usage`.

**Game Audio Moderation Queue: Storage**
- **Game Audio Moderation Queue:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Game Audio Moderation Queue:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.
