import asyncio
import time
import logging

logger = logging.getLogger("deltasync.rate_limiter")

class TokenBucketRateLimiter:
    def __init__(self, max_tokens: float, refill_rate: float):
        """
        max_tokens: Maximum capacity of the bucket.
        refill_rate: Rate at which tokens are added to the bucket (tokens per second).
        """
        self.max_tokens = max_tokens
        self.refill_rate = refill_rate
        self.tokens = max_tokens
        self.last_update = time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self, required_tokens: float = 1.0):
        """
        Acquires tokens from the bucket. Blocks asynchronously if not enough tokens are available.
        Releases the lock during sleep to prevent blocking the event loop.
        If required_tokens exceeds self.max_tokens, it splits the request into smaller chunks.
        """
        if required_tokens > self.max_tokens:
            logger.debug(f"Request of {required_tokens} exceeds bucket size {self.max_tokens}. Splitting...")
            while required_tokens > 0:
                chunk = min(required_tokens, self.max_tokens)
                await self._acquire_chunk(chunk)
                required_tokens -= chunk
        else:
            await self._acquire_chunk(required_tokens)

    async def _acquire_chunk(self, required_tokens: float):
        while True:
            async with self._lock:
                now = time.monotonic()
                elapsed = now - self.last_update
                self.tokens = min(self.max_tokens, self.tokens + (elapsed * self.refill_rate))
                self.last_update = now

                if self.tokens >= required_tokens:
                    self.tokens -= required_tokens
                    logger.debug(f"Acquired {required_tokens} token(s). Remaining bucket capacity: {self.tokens:.2f}")
                    return

                needed_tokens = required_tokens - self.tokens
                wait_time = needed_tokens / self.refill_rate
                logger.debug(f"Rate limit reached. Sleeping for {wait_time:.2f}s to refill {needed_tokens:.2f} token(s).")

            # Sleep outside the lock to let other async tasks yield/run
            await asyncio.sleep(wait_time)
