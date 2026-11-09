"""Operation map for this stage; public execution is owned by its manager."""
from narration.domain import StepDescription

STEPS = (
    StepDescription("search", "Run bounded provider search."),
    StepDescription("read_page", "Extract page content within configured budgets."),
)
