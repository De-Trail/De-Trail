"""Operation map for this stage; public execution is owned by its manager."""
from narration.domain import StepDescription

STEPS = (
    StepDescription("find_articles", "Search from the most specific area to country."),
    StepDescription("publish_excerpts", "Publish source text before invoking the model."),
    StepDescription("extract_facts", "Extract atomic facts with generated supporting contexts."),
)
