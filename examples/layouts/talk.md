## Layouts <!-- @intro -->

Regions in a slide, drawn in the deck file.

## Pros <!-- @pros -->

- Producers and consumers decouple
- Bursts are absorbed
- Retries are cheap

## Cons <!-- @cons -->

- One more thing to run
- Ordering needs care
- Harder to debug

## In short <!-- @in-short -->

A queue trades **latency** for **resilience**. Use one when the consumer can't keep up with the producer,
or must survive the producer's restarts.

## The flow <!-- @flow -->

Each message goes from the producer to the queue and on to one consumer.

## The fix <!-- @fix -->

```python
def handle(message):
    with transaction():
        process(message)
        ack(message)
```

## Why it works <!-- @why-it-works -->

The acknowledgement commits with the work, so a crash redelivers the message instead of losing it.

## Six petals <!-- @petals -->

An ixia flower opens into a six-pointed star around a dark eye. It's the icon in the browser tab.

## Step by step <!-- @steps -->

A slide can be built one click at a time.

<!-- pause -->

<!-- reveal -->
- `<!-- pause -->`: the rest comes on the next click
- `<!-- reveal -->`: the next list comes item by item
- `reveal: items` in the deck does it without markers

<!-- pause -->

**→** the next step · **Shift+→** the next slide
