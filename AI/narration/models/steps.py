"""Operation map for this stage; public execution is owned by its manager."""
from narration.domain import StepDescription

STEPS = (
    StepDescription("complete", "Send a bounded request through the configured provider."),
    StepDescription("encode", "Reuse one loaded encoder and its model identity."),
)
