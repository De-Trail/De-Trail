"""Operation map for this stage; public execution is owned by its manager."""
from narration.domain import StepDescription

STEPS = (
    StepDescription("find_subject", "Choose the closest POI within one radius, or area ancestry."),
    StepDescription("rank_facts", "Rank unused claims by preferences and tags."),
    StepDescription("select_material", "Use an active source excerpt when atomic facts are unavailable."),
)
