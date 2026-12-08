from narration.research.execution import run_worker

class WikipediaResearchManager:

    def __init__(self, worker_factory):
        self.worker_factory = worker_factory

    async def collect(self, request, *, on_source_ready=None):
        return await run_worker(self.worker_factory, request, on_source_ready, wikipedia=True)
