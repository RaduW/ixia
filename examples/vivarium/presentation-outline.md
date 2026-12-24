This is the outline of the Ixia presentation for Vivarium.



Make full use of panels and cards, of progressive disclosure of points on a slide (when it makes sense).
Here is the outline



Start with what the software development with ai is today.
Then show the bottlenecks ( the manual steps that take most time)
A slide is already created for this (maybe improve)

(this is also sketched out) Dive into how you understand software today, basically documentation, software diagrams and reading code.
But this is problematic, there are a few things that are problematic

The documentation gets out of sync with the code, is slow to read, you never have the exact level of detail you are interested in, either to superficial or too detailed. It is also not interactive, what if I have follow up questions, what if I want to dive into a particular area and want to test things.

The diagrams often give you a better, quicker look, if they are well made but again you don't know if they are still current and suffer from the same problem that you always either want more detail or less detail. Also diagrams are quite bad at conveing some detail information, they are good at giving you the big picture.

Reading code gives you the exact info about what is happening but it is overwhelming, it is very hard and time consuming to get the big picture, it is good for finding some detail but terrible for understading the system.

Related, reading well made tests (unit/integration/etc) can also give an insight into how code works, but it is often obstructed by baroque constructions that create the environment in which the test runs ( especially in static langauges using heavy )

Another very powerful way to explore a program is through a REPL, in Python is quite a pleasant experience and in LISP systems ( Racket or Clojure) it is a superb experience, it absolutely transforms the development process and the exploration and debugging of programs. 

Languages like Java and Kotlin make if very hard. Frameworks like Spring Boot which rely hevily on Depnedency Injection make it a non starter (one of the many problems I have with Spring Boot)

An alternative solution to this (which I have advocated for a while) is a companion CLI that lets you interact with the system (or parts of the system). It is the closest way I found to a REPL based development for systems writen in something like SpringBoot + Kotlin.  Of course the problem is that a CLI is a lot more restrcitive then a generic REPL, you need to provide the exact interaction points you need to exercise, but the cost of providing them is relatively low (compared with, for example adding debugging side channels in web service). Also unlike a REPL you need to maintain a CLI (and evlove it with the main program).

Both REPL and CLI have two big-ish problems (IMO)

- they struggle with data visualisation, when you start pushing and getting complex data structures it becomes very cumbersome
- the sessions are, for the most part, transient. Once you finished with the interaction, it is gone, nobody can look at it again, and even you will struggle to recreate it after a few days/weeks.
- even if we could serialize and replay the REPL/CLI session it would be a bit difficult to figure out what was in the mind of the person that ran it.

Can we somehow get a system that combines all the good aspects of the techniques described above and solves most of their problems. Let's recapitulate what we would like (ideally) to be able to do:

-  Serve as documentation, be able to tell a story that can be read at a later time. Ideally I would like the story to be hierarchical, I would like to dive into details when I want to understand a particular part (aspirational, not achived yet)
- Be dynamic, if I want to look a bit more into a documented aspect I should be able to do so, just by modifying the story and seeing what is happening, also prove that the documented aspect is still correct in the actual running code
- be able to run in a live system (like a REPL) and see how it behaves
- offer an easy/modern way to read/write data, supporting formatted output, that can show generic data flexibly but also support plugins for custom viewers for particular data objects.
- create a living verifyable trace of functionality that sits somewhere between technical documentation and system testing, and can be kept next to the source code, is fully versionable with diffs that actually make sense to a human being.

Vivarium (the software I'm presenting) is my attempt to answer all these requirements ( at least in part, there are many things that can still be worked ) 

Now bring up a slide on which I have 3/4 vertical a terminal (connected to a Herdr console with the name demo, in which I have already started a calude session before the presentation) and in the  remaining 1/4 a prompt about creating one or two studies that I could copy and paste into the console and let it run while I present Vivarium User interface. Start with a prompt for creating a study about document materialization

A quick slide about Vivarium technology top level, maybe a html diagram showing Smarty services, kafka and Postgres and then showing Mycelium lisening in, and communicating with Vivarium backend and Vivarium frontend

Now start showing the main components of Vivarium, maybe using a half half (two vertical halfs) the left being a iframe into vivarium that shows various panels and the left with the main points being presented.

This is what I want demonstrated:

- the studies panel
  - note about the two areas ( reference studies, and the personal studies)
  - note about templates
  - a few general notes, they are all test files saved in two directories
- the resources panel
  - shows configured databases and schemas
  - shows configured buckets
- the event panel
  - multiple types of events
  - the filters
  - the types of view
  - creating notes and event files from events
  - have a few slides 
    - one with just some filtered events, show them with the native/json view
    - one with table view
    - one with show first view
    - all three views should use the exactly same filters (just to prove a point)
- the database query panel 
  - show a view with a selct all from a table
  - show a view with a join from two tables
- a bucket query view
- a html request panel, with a few requests
- a kafka request panel
- a note panel with some formated text, maybe a diagram some code sections one with some JSON another with some code
- finally show a slide talking about fusing them into one story
- show a sample story, containing some text, a sequence diagram , a http request bloc, an event block, a query block and a bucket block... this slide should contain only the Vivarium iframe (no space for text or comments)

Now another console slide taking the whole slide space that looks at the same console as the first one, so I can see if the generation of the story is finished

A slide  that instructs the presenter to switch to the live demo of Vivarium

Wrap up,  conclusions:

- Writing software using coding agents presents some unique challenges and accentuates some exising challenges, how do we keep on top and resolve bottlenecks.
- The good news is that it is also easyer that ever to create tools that assist us in understanding, testing and proving that the software works as we want. 
- We already are making that involuntary when we use Claude, it creates all kind of disposable scripts and programms during implementation
- Let's spent some time and put some deliberate effort in making non disposable tools that help us in development and can be reused by us or members of our team.

The final slide with The End / Question time 

