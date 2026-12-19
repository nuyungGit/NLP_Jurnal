"""
src/extract/base.py
===================
Definisi BaseHarvester sebagai kelas dasar abstrak untuk seluruh konektor
pangkalan data publikasi (Crossref, OpenAlex, DOAJ, OAI-PMH).
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
import os
import json
from datetime import datetime, timezone
import httpx

from src.extract.rate_limiter import TokenBucketRateLimiter, handle_exponential_backoff
from config.settings import settings


class BaseHarvester(ABC):
    """
    Kelas dasar abstrak untuk mesin penarik metadata (Harvester Engine).
    Menangani HTTP client asinkron, rate limiting, retry backoff, dan raw data staging.
    """

    def __init__(
        self,
        source_name: str,
        rate_limit_rps: Optional[float] = None,
        timeout_sec: float = 30.0,
        max_retries: int = 4
    ):
        self.source_name = source_name
        rps = rate_limit_rps or float(settings.harvester_rate_limit_rps)
        self.rate_limiter = TokenBucketRateLimiter(rate_limit_rps=rps)
        self.timeout_sec = timeout_sec
        self.max_retries = max_retries
        self._client: Optional[httpx.AsyncClient] = None

    async def get_client(self) -> httpx.AsyncClient:
        """
        Mengembalikan atau menginisialisasi sesi HTTP client asinkron.
        """
        if self._client is None or self._client.is_closed:
            headers = {
                "User-Agent": settings.harvester_user_agent,
                "Accept": "application/json"
            }
            self._client = httpx.AsyncClient(
                headers=headers,
                timeout=httpx.Timeout(self.timeout_sec),
                follow_redirects=True
            )
        return self._client

    async def close(self) -> None:
        """
        Menutup koneksi client HTTP secara bersih.
        """
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()

    async def fetch_page(
        self,
        url: str,
        params: Optional[Dict[str, Any]] = None,
        extra_headers: Optional[Dict[str, str]] = None
    ) -> Dict[str, Any]:
        """
        Melakukan HTTP GET request asinkron dengan kontrol rate-limit dan retry logic.
        """
        client = await self.get_client()

        for attempt in range(1, self.max_retries + 1):
            await self.rate_limiter.acquire()

            try:
                response = await client.get(url, params=params, headers=extra_headers)

                # Tangani Rate Limiting (429) dan Service Unavailable (503)
                if response.status_code in (429, 503):
                    retry_after_header = response.headers.get("Retry-After")
                    retry_after_val = (
                        float(retry_after_header)
                        if retry_after_header and retry_after_header.isdigit()
                        else None
                    )
                    if attempt < self.max_retries:
                        await handle_exponential_backoff(attempt, retry_after=retry_after_val)
                        continue
                    else:
                        response.raise_for_status()

                # Tangani server error sementara (500, 502, 504)
                if response.status_code in (500, 502, 504):
                    if attempt < self.max_retries:
                        await handle_exponential_backoff(attempt)
                        continue
                    else:
                        response.raise_for_status()

                response.raise_for_status()
                return response.json()

            except (httpx.RequestError, httpx.HTTPStatusError) as exc:
                if attempt >= self.max_retries:
                    raise RuntimeError(
                        f"[{self.source_name}] Gagal request ke {url} setelah {self.max_retries} percobaan: {exc}"
                    ) from exc
                await handle_exponential_backoff(attempt)

        raise RuntimeError(f"[{self.source_name}] Request gagal tanpa respon.")

    def save_raw_cache(self, records: List[Dict[str, Any]]) -> str:
        """
        Menyimpan rekod mentah ke storage/raw/<tanggal>_<sumber>.jsonl sebagai data staging.
        Contoh: storage/raw/2026-11-10_openalex.jsonl
        """
        storage_dir = os.path.join("storage", "raw")
        os.makedirs(storage_dir, exist_ok=True)

        date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        clean_source = self.source_name.lower().replace(" ", "_")
        filename = f"{date_str}_{clean_source}.jsonl"
        filepath = os.path.join(storage_dir, filename)

        # Mode append ('a') agar rekod yang disedot pada tanggal yang sama diakumulasikan
        with open(filepath, "a", encoding="utf-8") as f:
            for record in records:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")

        return filepath

    @abstractmethod
    async def harvest(
        self,
        query: str,
        max_records: int = 100,
        year: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        Metode abstrak untuk menarik data publikasi dari pangkalan data target.
        """
        pass
