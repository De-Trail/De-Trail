"""Operation map for this stage; public execution is owned by its manager."""
from narration.domain import StepDescription

STEPS = (
    StepDescription("discover_pois", "Discover nearby Overture objects."),
    StepDescription("select_pois", "Select relevant objects with authoritative coordinates."),
    StepDescription("research_selected", "Gather sources and extract facts for selected IDs."),
)
