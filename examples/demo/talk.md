---
tags: [demo]
---

## Why

- Few words come out large.
- Many words come out small.
- A slide always fits the screen.

## A dense slide

Lorem ipsum dolor sit amet, consectetur adipiscing elit. Integer posuere erat a ante venenatis dapibus posuere velit aliquet. Donec ullamcorper nulla non metus auctor fringilla.

1. Cras mattis consectetur purus sit amet fermentum. Cras justo odio, dapibus ac facilisis in, egestas eget quam.
2. Maecenas faucibus mollis interdum. Nullam quis risus eget urna mollis ornare vel eu leo.
3. Vestibulum id ligula porta felis euismod semper. Aenean lacinia bibendum nulla sed consectetur.
4. Etiam porta sem malesuada magna mollis euismod. Donec sed odio dui.

Nulla vitae elit libero, a pharetra augue. Curabitur blandit tempus porttitor. Vivamus sagittis lacus vel augue laoreet rutrum faucibus dolor auctor. Sed posuere consectetur est at lobortis.

> Praesent commodo cursus magna, vel scelerisque nisl consectetur et. Duis mollis, est non commodo luctus, nisi erat porttitor ligula, eget lacinia odio sem nec elit.

### A subsection (part of the slide above)

Morbi leo risus, porta ac consectetur ac, vestibulum at eros. Fusce dapibus, tellus ac cursus commodo, tortor mauris condimentum nibh, ut fermentum massa justo sit amet risus.

## Code in four languages

```js
// JavaScript
const scale = (avail, natural) => Math.min(avail.w / natural.w, avail.h / natural.h);
document.addEventListener("keydown", (e) => { if (e.key === "f") toggleFullscreen(); });
```

```ts
// TypeScript
interface Size { w: number; h: number }
export function scale(avail: Size, natural: Size): number {
  return Math.min(avail.w / natural.w, avail.h / natural.h);
}
```

```python
# Python
@dataclass
class Slide:
    ref: str
    kind: str = "text"  # text, image, diagram, page

    def label(self) -> str:
        return f"{self.ref} ({self.kind})"
```

```kotlin
// Kotlin
data class Size(val w: Double, val h: Double)

fun scale(avail: Size, natural: Size): Double =
    minOf(avail.w / natural.w, avail.h / natural.h)
```

## Code and a table

```python
def scale(available, natural):
    return min(available.width / natural.width,
               available.height / natural.height)
```

| Words | Size |
|---|---|
| few | large |
| many | small |

## A diagram in the text

```mermaid
flowchart LR
  md[Markdown] --> build[ixia build] --> dir[presentation directory] --> browser
```

## Images

Standard: ![the flower](img/corn-lily.svg) and Obsidian: ![[corn-lily.svg|120]]

### One word

Bloom.
