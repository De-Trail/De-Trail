"""Operation map for this stage; public execution is owned by its manager."""
from narration.domain import StepDescription

STEPS = (
    StepDescription("save_sources", "Persist source versions and early excerpts."),
    StepDescription("encode_fact", "Compute the claim embedding outside the transaction."),
    StepDescription("merge_or_insert", "Serialize by subject and merge at the configured threshold."),
    StepDescription("attach_contexts", "Union contexts and source links with an audit record."),
)
