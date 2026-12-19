# Start <!-- @start -->
The start
# Vivarium, live <!-- @vivarium -->

The next slides are Vivarium itself, running against mock-smarty: the event list, a story, requests,
Kafka messages, a query and a bucket.

# Event filters  <!-- @filters -->
Filters are used to select interesting events
- filters can be of type: `show` or `hide`
- filters are executed **top to bottom** for each event
- the **first filter** that matches **decides** whether the event is shown or hidden
- matching is done with a `JSONPath` expression
- the last filter does not have an expression so it **always matches**
## Examples
- `$.type == "http"` - selects http events
- `$.method == "GET" and $.url contains "/api/claims"` - selects `GET` requests at `/api/claims`
# The End <!-- @end -->
### Questions ?

