"""Operation map for this stage; public execution is owned by its manager."""
from narration.domain import StepDescription

STEPS = (
    StepDescription("search_sources", "Search local district/city sources."),
    StepDescription("extract_facts", "Extract claims and supporting contexts from the bounded input."),
)
