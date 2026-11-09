"""Operation map for this stage; public execution is owned by its manager."""
from narration.domain import StepDescription

STEPS = (
    StepDescription("enqueue", "Assign a monotonically increasing completion sequence."),
    StepDescription("take_next", "Deliver POI FIFO, followed by area FIFO."),
    StepDescription("signal_ready", "Notify waiting consumers without waiting for GPS."),
)
