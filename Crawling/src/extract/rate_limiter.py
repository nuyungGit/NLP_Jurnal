"""
src/extract/rate_limiter.py
===========================
Implementasi Token Bucket Rate Limiter dan Exponential Backoff.
Mencegah pemblokiran IP (HTTP 429 Too Many Requests) dari API pangkalan data akademik
seperti Crossref, DOAJ, dan OpenAlex.
"""

import asyncio
import time
import random
from typing import Optional


class TokenBucketRateLimiter:
    """
    Token Bucket Rate Limiter asinkron.
    Menjamin laju request tidak melampaui requests per second (RPS) yang ditentukan.
    """

    def __init__(self, rate_limit_rps: float = 5.0, capacity: Optional[float] = None):
        """
        :param rate_limit_rps: Jumlah token yang ditambahkan per detik (Requests Per Second).
        :param capacity: Kapasitas ember maksimum. Default sama dengan rate_limit_rps.
        """
        self.rate_limit_rps = max(0.1, rate_limit_rps)
        self.capacity = capacity if capacity is not None else self.rate_limit_rps
        self.tokens = self.capacity
        self.last_update = time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self, tokens_needed: float = 1.0) -> None:
        """
        Meminta token sebelum menjalankan request HTTP.
        Jika token belum cukup, tidur (sleep) asinkron hingga token tersedia.
        """
        async with self._lock:
            while True:
                now = time.monotonic()
                elapsed = now - self.last_update
                self.last_update = now

                # Tambahkan token sesuai waktu yang berlalu
                self.tokens = min(self.capacity, self.tokens + elapsed * self.rate_limit_rps)

                if self.tokens >= tokens_needed:
                    self.tokens -= tokens_needed
                    return

                # Hitung waktu tunggu hingga token berikutnya tersedia
                deficit = tokens_needed - self.tokens
                wait_time = deficit / self.rate_limit_rps
                await asyncio.sleep(wait_time)


async def handle_exponential_backoff(
    attempt: int,
    base_delay: float = 1.5,
    max_delay: float = 60.0,
    retry_after: Optional[float] = None
) -> None:
    """
    Menerapkan penundaan eksponensial (Exponential Backoff with Full Jitter).
    Dipanggil saat menerima status HTTP 429 atau 503 dari API eksternal.

    :param attempt: Percobaan ke-N (mulai dari 1).
    :param base_delay: Jeda dasar dalam detik.
    :param max_delay: Jeda maksimal yang diizinkan.
    :param retry_after: Nilai header HTTP 'Retry-After' jika peladen menyediakannya.
    """
    if retry_after is not None and retry_after > 0:
        sleep_time = min(retry_after, max_delay)
    else:
        # Full Jitter: acak antara 0 dan min(max_delay, base_delay * 2^(attempt-1))
        calculated_delay = min(max_delay, base_delay * (2 ** (attempt - 1)))
        sleep_time = random.uniform(0.5, calculated_delay)

    await asyncio.sleep(sleep_time)

