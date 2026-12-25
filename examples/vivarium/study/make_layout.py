"""Writes the tour study's layout.json: its panels in four groups of tabs, named so slides can open them."""
import json
from pathlib import Path

STUDY = Path(__file__).parent / "vivarium-tour.study"

# The three views of the events must show the same events: one set of rules.
RULES = [
    {"id": "added", "action": "show", "enabled": True,
     "expression": '$.topic == "document-added"'},
    # an exception goes above the rule it is an exception to
    {"id": "photos", "action": "hide", "enabled": True,
     "expression": '$.topic == "document-modified" and $.payload.documentType == "PHOTO"'},
    {"id": "modified", "action": "show", "enabled": True,
     "expression": '$.topic == "document-modified"'},
]
COLUMNS = [("Topic", "$.topic"), ("Claim", "$.key"), ("File", "$.payload.fileName"), ("Offset", "$.offset")]
SAME = {"filterRules": RULES, "filterFallback": "hide"}


def events(name, title, **params):
    return f"events:{name}", "events", title, params


def file(kind, name, title, **params):
    return f"{kind}:{title}", kind, title, {"file": name, **params}


GROUPS = [
    [events("all", "All events", filterRules=[
        {"id": "clients", "action": "hide", "enabled": True,  # the Kafka client's chatter
         "expression": '$.type == "log" and $.logger =~ /^o\\.a\\.k/'}]),
     events("list", "Document events", view="all", **SAME),
     events("table", "As a table", view="table",
            columns=[{"id": n, "name": n, "path": p} for n, p in COLUMNS], **SAME),
     events("first", "First only", view="first", **SAME)],
    [file("story", "A document is added.story.md", "A document is added"),
     file("notes", "Why two topics.md", "Why two topics")],
    [file("query", "All claims.sql", "All claims", mode="run"),
     file("query", "Claims and policies.sql", "Claims and policies", mode="run"),
     file("query", "Claim documents.sql", "Claim documents", mode="run")],
    [file("requests", "Claims.http", "Claims"),
     file("kafka", "Document added.kafka", "Document added"),
     # open already: created by the first ▶, they would end the slide's view of one panel
     ("http-responses", "httpResponses", "HTTP responses", None),
     ("kafka-messages", "kafkaMessages", "Sent Kafka messages", None)],
]
STRIP = [("studies", "studies", "Studies", None), ("resources", "resources", "Resources", None)]

W, H = 1400, 800


def leaf(i, group):
    return {"type": "leaf", "size": H // 2,
            "data": {"views": [p[0] for p in group], "activeView": group[0][0], "id": str(i)}}


def panel(p):
    pid, component, title, params = p
    out = {"id": pid, "contentComponent": component, "tabComponent": "props.defaultTabComponent", "title": title}
    return pid, out | ({"params": params} if params else {})


leaves = [leaf(i, g) for i, g in enumerate(GROUPS, 1)]
strip = lambda edge, size, views: {
    "size": size, "visible": True, "collapsed": True, "collapsedSize": 35,
    "group": {"views": views, **({"activeView": views[0]} if views else {}), "id": f"edge-{edge}", "headerPosition": edge}}
layout = {
    "grid": {"root": {"type": "branch", "size": H, "data": [
        {"type": "branch", "size": W // 2, "data": leaves[:2]},
        {"type": "branch", "size": W // 2, "data": leaves[2:]}]},
        "width": W, "height": H, "orientation": "HORIZONTAL"},
    "panels": dict(panel(p) for g in [*GROUPS, STRIP] for p in g),
    "activeGroup": "2",
    "edgeGroups": {"left": strip("left", 300, [p[0] for p in STRIP]),
                   "right": strip("right", 360, []), "bottom": strip("bottom", 240, [])},
}
(STUDY / "layout.json").write_text(json.dumps({"version": 1, "layout": layout}, indent=2) + "\n")
