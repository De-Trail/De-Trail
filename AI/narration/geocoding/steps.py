"""Operation map for this stage; public execution is owned by its manager."""
from narration.domain import StepDescription

STEPS = (
    StepDescription("validate_position", "Validate the supplied GPS coordinates."),
    StepDescription("resolve_context", "Resolve administrative context through the provider and cache."),
)
