"""Deterministic Redis-shaped adapter shared by tests and the diagnostic notebook."""
import json

class MemoryRedis:
    def __init__(self):
        self.values = {}
        self.published = []
        self.closed = False
        self.fail_type = None

    async def get(self, key):
        return self.values.get(key)

    async def set(self, key, value):
        self.values[key] = value

    async def publish(self, channel, body):
        message = json.loads(body)
        if message['type'] == self.fail_type:
            raise ConnectionError('Injected publication failure')
        self.published.append(dict(channel=channel, message=message))
        return 1

    async def aclose(self):
        self.closed = True
