"""Shared research execution and early source publication."""
import asyncio
from dataclasses import asdict
from narration.research.domain import ResearchResult
from narration.geocoding.provider_domain import LocationContext

def provider_location(location):
    return LocationContext(lat=location.position.lat,lon=location.position.lon,**{k:getattr(location,k) for k in ('country','region','city','district','neighbourhood')})

async def _thread_call(function, *args):
    work = asyncio.create_task(asyncio.to_thread(function, *args))
    try:
        return await asyncio.shield(work)
    except asyncio.CancelledError:
        # Thread cancellation is not HTTP cancellation. Resource owners must wait
        # until the synchronous call stops using their sessions and repository.
        while not work.done():
            try:
                await asyncio.shield(work)
            except asyncio.CancelledError:
                continue
            except Exception:
                break
        if not work.cancelled():
            work.exception()  # retrieve a possible exception after cancellation
        raise


async def run_worker(factory,request,on_source_ready=None,*,wikipedia=False):
    worker=await _thread_call(factory)
    try:
        if wikipedia:
            prepared=await _thread_call(worker.prepare_sources,provider_location(request.location))
            if on_source_ready: await on_source_ready(ResearchResult('wikimedia',reports=(asdict(prepared.report),),stored=True))
            async with asyncio.TaskGroup() as tasks:
                extraction = tasks.create_task(_thread_call(worker.extract_facts, prepared))
                tasks.create_task(_thread_call(worker.publish_images, prepared))
            report = extraction.result()
        else:
            report=await _thread_call(worker.run,provider_location(request.location))
        result=ResearchResult(report.worker,errors=tuple(report.errors),reports=(asdict(report),),stored=True)
        if on_source_ready: await on_source_ready(result)
        return result
    finally:
        for resource in (getattr(worker,'client',None),getattr(worker,'provider',None),getattr(worker,'model',None)):
            if getattr(resource,'session',None): resource.session.close()
