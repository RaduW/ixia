## Layouts <!-- @layouts -->

The next slides put several things on one slide: a shell, Vivarium and notes, side by side.

## Try it in the shell <!-- @shell-notes -->

- `hc ls`: the terminals herdr-core keeps
- `just replay samples/claim-created.jsonl` (in Vivarium): send events
- Anything else: it's your shell

The shell is live: whatever runs keeps running after the slide.

## Testing against mock-smarty <!-- @testing -->

Vivarium sends what a real client sends and shows what comes back, next to what happened inside.

## What we send <!-- @send -->

- HTTP requests, from `.http` files
- Kafka messages, from `.kafka` files
- Replayed events, at any speed

## What we check <!-- @check -->

- The responses, as they arrive
- The events they cause, live
- The database and the buckets, by query

## Events as they happen <!-- @events-notes -->

Every event mock-smarty emits shows up on the left within a second.

Send a request or replay a file, then watch the list.

## Request <!-- @request -->

A claim is created through mock-smarty's API.

## Event <!-- @event -->

An event goes out on Kafka.

## Check <!-- @check-step -->

The claim is in the database, its documents in the bucket.
