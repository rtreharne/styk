"""Which objectives are examined by calculation, and when a calculation is due."""

from drafting.science import block_is_mathematical

# The share is met over this many recent questions, so that a changed setting takes hold at once
# without a long run to make up for the past.
WINDOW = 40


def capable(block, objectives):
    """Ids of the objectives that calculations may be written for."""
    if not block.numerical_percent:
        return set()
    mathematical = None
    ids = set()
    for objective in objectives:
        if objective.numerical is None and not objective.no_calculation:
            if mathematical is None:
                mathematical = block_is_mathematical(block)
            if mathematical:
                ids.add(objective.pk)
        elif objective.numerical:
            ids.add(objective.pk)
    return ids


def due(kinds, percent):
    """Whether the next question should be a calculation. `kinds` is what was asked, oldest first."""
    recent = [kind for kind in kinds if kind != "waq"][-(WINDOW - 1):]
    return percent > 0 and recent.count("num") + 1 <= percent / 100 * (len(recent) + 1) + 0.5
