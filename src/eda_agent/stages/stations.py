"""Station map: where a run is, as eight stations (docs/design.md). Plain code, no LLM.

A station is done when every graph node it covers has finished. The first station that is not
done is lit, or "waiting" if it is Approve and the run is paused for the user's answers.
"""

from collections.abc import Iterable
from dataclasses import dataclass

# Station -> the graph nodes it covers (build_graph in graph.py).
COVERS: dict[str, tuple[str, ...]] = {
    "Upload": ("ingest", "profiler"),
    "Issues": ("rules", "inspector"),
    "Plan": ("planner", "measure"),
    "Approve": ("approve",),
    "Clean": ("cleaner",),
    "Charts": ("chart", "totals"),
    "Claims": ("insight",),
    "Report": ("report",),
}
NAMES = list(COVERS)


@dataclass
class Station:
    name: str
    state: str  # done, lit, waiting or later


def stations(
    done_nodes: Iterable[str], *, waiting: bool = False, finished: bool = False
) -> list[Station]:
    """The eight stations for the nodes that have finished so far."""
    done = set(done_nodes)
    out, current_found = [], False
    for name, nodes in COVERS.items():
        if finished or all(node in done for node in nodes):
            out.append(Station(name, "done"))
        elif not current_found:
            current_found = True
            out.append(Station(name, "waiting" if waiting and name == "Approve" else "lit"))
        else:
            out.append(Station(name, "later"))
    return out


TOOL_NAMES = {"chart": "Chart", "sql": "SQL", "reclean": "Re-clean", "cant_do": "Can't do"}


def chat_stations(tool: str) -> list[Station]:
    """The short map under a finished chat answer: the router, the tool it picked and, for the
    tools whose numbers code checks, the claims check. A Can't do or a Re-clean has no claims
    check of its own."""
    names = ["Router", TOOL_NAMES.get(tool, tool)]
    if tool in ("chart", "sql"):
        names.append("Claims check")
    return [Station(name, "done") for name in names]
