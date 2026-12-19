# Parcel feed

The sorting station and delivery worker have drifted apart during a wire format migration. Restore compatibility for all three actions. Existing downstream readers rely on the exact field and type names below.

Run `node --experimental-strip-types --test test/contract.test.ts` with Node 22.6+ and Python 3. No installation is needed.

Both programs use UTF-8 JSON Lines on standard input and output. Run a batch with
`node --experimental-strip-types producer.ts < batch.jsonl | python3 consumer.py`.
Preserve input order, repeated parcel IDs, empty batches and values exactly.

| Input action | Wire type | Payload field | Value |
| --- | --- | --- | --- |
| scan | parcel.scanned | station | String |
| delay | parcel.delayed | minutes | Nonnegative integer, including zero |
| deliver | parcel.delivered | signed_by | String or null for contactless delivery |

Each entry in `events.json` maps an action to its wire `type` and payload `field`. Both programs read this catalog. Reject unknown actions or types and missing payload fields with a nonzero exit code.

Example input, wire event and worker output, respectively

```jsonl
{"parcelId":"0042","action":"scan","value":"east"}
{"type":"parcel.scanned","parcel_id":"0042","payload":{"station":"east"}}
{"parcelId":"0042","action":"scan","value":"east"}
```
