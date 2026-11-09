"""Operation map for this stage; public execution is owned by its manager."""
from narration.domain import StepDescription

STEPS = (
    StepDescription("build_input", "Use one fact, bounded contexts and playback history."),
    StepDescription("complete", "Request one model completion."),
    StepDescription("validate_output", "Validate narration text and cited material IDs."),
)
