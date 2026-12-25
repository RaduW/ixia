## Developing with AI <!-- @start -->
How to keep up with AI-generated code

## Development problems

### Software development now <!-- @currentStatus -->
- **plan the feature** (manual, mostly)
- write the ticket (manual, or assisted)
- implement: code and tests (automatic)
- **review** (manual and assisted)
- **check** (manual, mostly)

### Bottlenecks <!-- @bottlenecks -->
- understand
- review
- check

### Conclusion

<!-- @conclusion -->
How can we speed up the bottlenecks?

## Understanding

## How we understand software today <!-- @understanding -->

## Panes: methods

<!-- @methods -->
**We**
- read the documentation

<!-- reveal -->
- look at diagrams

- read the code

- read the tests

- ask Claude to explain it to us

### Method problems

<!-- @methodProblems -->
**But**
- it gets out of date

- so do they

- it is overwhelming

- the setup hides the point

- you have to trust it

## Documentation <!-- @documentation -->

## Panes: documentation

<!-- @documentationGood -->
**Good for**
- the why, told as a story
- a first look

<!-- @documentationBad -->
**Problems**
- gets out of sync with the code
- slow to read
- never the right level: too superficial or too detailed
- not interactive: no follow-up questions, nothing to try

## Diagrams <!-- @diagrams -->

## Panes: diagrams

<!-- @diagramsGood -->
**Good for**
- the big picture
- a quick look, if they are well made

<!-- @diagramsBad -->
**Problems**
- is it still current?
- you always want more detail, or less
- bad at conveying the details

## Reading code <!-- @code -->

## Panes: code

<!-- @codeGood -->
**Good for**
- exactly what happens
- finding one detail

<!-- @codeBad -->
**Problems**
- overwhelming
- takes a very, very long time to read
- super hard to get the big picture
- terrible for system-level understanding

## Reading tests <!-- @tests -->

## Panes: tests

<!-- @testsGood -->
**Good for**
- how the code is meant to be used
- they run, so they are current

<!-- @testsBad -->
**Problems**
- hard to see what is going on: the setup gets in the way
- full of details, like mocks, that are not central to what is tested
- worst in static languages with heavy frameworks

## Asking Claude to explain <!-- @claude -->

## Panes: claude

<!-- @claudeGood -->
**Good for**
- you set the level of detail
- you can ask for further explanation
- it reflects the current code (hopefully)

<!-- @claudeBad -->
**Problems**
- not persistent: if we persist it, it becomes documentation
- you don't see the live system, just an explanation
- it can be quite time-consuming

## Explore it while it runs: the REPL <!-- @repl -->

## Panes: repl

<!-- @replGood -->
**A powerful way to explore**
- quite pleasant in Python
- excellent in Lisp dialects: Racket, Clojure
- transforms how you develop, explore and debug

<!-- @replBad -->
**Not available everywhere**
- Java and Kotlin make it very hard
- Spring Boot, with its dependency injection, makes it a non-starter

## The next best thing: a companion CLI <!-- @cli -->

## Panes: cli

<!-- @cliGood -->
**A command line for your system**
- talks to the system, or to parts of it
- the closest to a REPL for Spring Boot and Kotlin
- cheap, compared with debug side channels in a web service

<!-- @cliBad -->
**The price**
- only the interactions you provide
- one more thing to maintain, along with the program

## What a REPL and a CLI both lack <!-- @sessions -->

## Panes: sessions

### Data <!-- @sessionsData -->
Complex structures quickly become hard to handle in a terminal

### Memory <!-- @sessionsMemory -->
The session is gone when you finish. In a few weeks not even you can recreate it

### Meaning <!-- @sessionsMeaning -->
Even a replay doesn't tell what the person running it had in mind

## Nothing does it all <!-- @scores -->

| | Current | Big picture | Details | Interactive | Persists |
|---|---|---|---|---|---|
| Documentation | – | **✓** | some | – | **✓** |
| Diagrams | – | **✓** | – | – | **✓** |
| Code | **✓** | – | **✓** | – | **✓** |
| Tests | **✓** | some | **✓** | some | **✓** |
| AI conversation | **✓** | **✓** | **✓** | some | – |
| REPL | **✓** | – | **✓** | **✓** | – |
| CLI | **✓** | some | **✓** | **✓** | – |

## Can one tool combine the good parts? <!-- @wishes -->

<!-- reveal -->
- **Tell a story** that can be read later, with details to dive into
- **Be dynamic:** change the story, see what happens, prove it is still correct
- **Run against a live system,** like a REPL
- **Read and write data easily,** with formatted output and room for custom viewers
- **Leave a living, verifiable trace,** between documentation and system tests
- **Versioned**, saved next to the code, with diffs readable by a human
- **Be generated automatically,** from a ticket or simply a request to Claude

## Vivarium <!-- @vivarium -->


## The studies panel <!-- @studies -->
<!-- reveal -->
- **Project studies:** the reference, shared by the team, read-only
- **My studies:** personal, saved as you work
- **Templates:** requests, messages and queries ready to use in any study
- **A study** is a directory of **text files**
- Can live in **two places**, one versioned, the other not

## The resources panel <!-- @resources -->
<!-- reveal -->
- The **databases** Vivarium is configured for, with their schemas and tables
- The **buckets,** by store
- A click on a table or a bucket opens a query on it

## Events: what the system does <!-- @events -->
Everything Mycelium hears, in the order it happened:

<!-- reveal -->
- `http` calls and their answers
- `kafka` messages
- `db` rows inserted, updated, deleted
- `bucket` objects
- `log` lines and service `status`
- `workflow` runs in Temporal

## Filters <!-- @filters -->
Each rule is a `show` or a `hide`. They are tried from top to bottom, and the **first match** decides whether the event is shown or hidden:

```
show: $.topic == "document-added"
hide: $.topic == "document-modified"
      and $.payload.documentType
          == "PHOTO"
show: $.topic == "document-modified"
else: hide
```

So: every modified document, except the photos.

<!-- pause -->
An event opens in **its own view,** or as **JSON** with the `{}` switch: the field names to filter by.

## The same events, as a table <!-- @eventsTable -->
The same filters.

<!-- reveal -->
- One row for each event
- A column is a name and a path: `File = $.payload.fileName`
- Good for comparing many events

## The same events, first only <!-- @eventsFirst -->
Still the same filters.

<!-- reveal -->
- One event, read as a record
- ⚠ warns when there are more
- Good when a step should cause exactly one event

## Events worth keeping <!-- @eventsKeep -->
Right-click an event:

<!-- reveal -->
- **a note** about it, with its JSON, to write down what you found
- **a file** of the study: the event itself, kept after it has left the list
- **compare** it with another event

## A database query <!-- @queryAll -->
<!-- reveal -->
- Plain SQL. A comment names the database:

```sql
-- @database smarty
select *
from claims.claims
order by created_at desc
```

- Read-only: looking can't break anything
- **Edit** shows the SQL, **Run** the result

## Two tables, joined <!-- @queryJoin -->
It's PostgreSQL's own SQL, so everything works:

```sql
select c.claim_number, c.status,
       c.estimated_amount,
       p.policy_number, p.product
from claims.claims c
join claims.policies p
  on p.id = c.policy_id
```

## A bucket is a table too <!-- @bucket -->
```sql
-- @bucket docs = mock-smarty/claim-documents
select split_part(key, '/', 1) as claim,
       split_part(key, '/', 3) as file,
       size, last_modified
from docs
```

<!-- reveal -->
- The listing: names, sizes and dates, not the contents
- You can select a subdirectory when you specify the bucket

## HTTP requests <!-- @http -->
<!-- reveal -->
- The `.http` format you know from IntelliJ
- ▶ sends one request, its answer shows in **HTTP responses**
- An answer's values go into the next request: `> @claim = $.items[0].claimNumber`
- Calls go through Mycelium, so they show up as events

## Kafka messages <!-- @kafka -->
<!-- reveal -->
- The same idea: topic, key, headers, value
- ▶ sends a kafka message to the specified topic

## Notes <!-- @notes -->
<!-- reveal -->
- Markdown, formatted as you type
- Mermaid diagrams
- Code blocks: JSON, Kotlin, SQL and more
- General documentation you want to write during exploration

## Now fuse them into one story <!-- @fuse -->

<!-- reveal -->
- **Text**: says why
- **Request**: makes it happen
- **Events**: show what happened
- **Query** and **Bucket**: show the new state

<!-- pause -->
**One story:** values can be extracted from a step and passed down to be used by other steps.

A story can be read as documentation or run as a test.

## Live demo <!-- @demo -->
Switch to Vivarium: [localhost:5173](http://localhost:5173)

## Conclusions <!-- @conclusions -->
<!-- reveal -->
- Coding agents bring **new challenges and accentuate existing ones:** how do we stay on top and resolve the bottlenecks?
- Luckily, it is **easier than ever to create tools** that help us understand, test and prove that software works as intended
- Claude already creates **disposable scripts and programs** during implementation, on our behalf
- We should invest some effort in building **reusable tools**

# The End <!-- @end -->

### Questions?
