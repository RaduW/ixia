## Layouts

Regions in a slide, drawn in the deck file.

## Why queues

## Pros

- Producers and consumers decouple
- Bursts are absorbed
- Retries are cheap

## Cons

- One more thing to run
- Ordering needs care
- Harder to debug

## In short

A queue trades **latency** for **resilience**. Use one when the consumer can't keep up with the producer,
or must survive the producer's restarts.

## The flow

Each message goes from the producer to the queue and on to one consumer.

## The fix

```python
def handle(message):
    with transaction():
        process(message)
        ack(message)
```

## Why it works

The acknowledgement commits with the work, so a crash redelivers the message instead of losing it.

## The ixia

## Six petals

An ixia flower opens into a six-pointed star around a dark eye. It's the icon in the browser tab.
