"""
src/load/dispatcher.py
======================
Modul Pengiriman Data Massal (Batch Dispatcher) ke Web Utama Laravel UIM.
Memvalidasi data menggunakan skema Pydantic BatchImportPayload,
membaginya menjadi batch (maksimal 50 item per batch), dan mengirimkan via
HTTP POST menggunakan pustaka 'requests' dengan proteksi Bearer Token dan retry policy.
"""

from typing import List, Dict, Any, Union, Optional
import time
import requests
import httpx
from pydantic import ValidationError

from src.load.schema import PublicationItem, BatchImportPayload
from config.settings import settings


class BatchDispatcher:
    """
    Dispatcher pengirim paket batch data publikasi ke endpoint Laravel
    (POST http://127.0.0.1:8000/api/crawling/import).
    """

    DEFAULT_ENDPOINT = "http://127.0.0.1:8000/api/crawling/import"
    DEFAULT_TOKEN = "test_token_123"

    def __init__(
        self,
        endpoint_url: Optional[str] = None,
        api_token: Optional[str] = None,
        batch_size: int = 50,
        max_retries: int = 3,
        timeout_sec: int = 30
    ):
        self.endpoint_url = endpoint_url or self.DEFAULT_ENDPOINT
        self.api_token = api_token or self.DEFAULT_TOKEN
        self.batch_size = min(50, max(1, batch_size))
        self.max_retries = max_retries
        self.timeout_sec = timeout_sec

    def chunk_records(
        self,
        records: List[PublicationItem]
    ) -> List[List[PublicationItem]]:
        """
        Membagi data ke dalam potongan batch (maksimal 50 item per batch).
        """
        chunks = []
        for i in range(0, len(records), self.batch_size):
            chunks.append(records[i:i + self.batch_size])
        return chunks

    # Alias untuk kompatibilitas
    chunk_items = chunk_records

    def _normalize_to_publication_item(
        self,
        record: Union[Dict[str, Any], PublicationItem]
    ) -> PublicationItem:
        """
        Memastikan setiap rekod berupa objek PublicationItem yang valid.
        """
        if isinstance(record, PublicationItem):
            return record
        elif isinstance(record, dict):
            if "status" not in record or not record["status"]:
                record["status"] = "pending"
            return PublicationItem.model_validate(record)
        else:
            raise ValueError(f"Format rekod tidak didukung: {type(record)}")

    def dispatch(
        self,
        records: List[Union[Dict[str, Any], PublicationItem]],
        pacing_delay: float = 0.5
    ) -> Dict[str, Any]:
        """
        Memvalidasi data menggunakan skema Pydantic BatchImportPayload,
        membagi menjadi batch (maksimal 50 item/batch), dan mengirimkannya
        ke endpoint Mock Server menggunakan library requests.

        :param records: List rekod (bisa berupa dictionary atau PublicationItem).
        :param pacing_delay: Jeda dalam detik antar pengiriman batch.
        :return: Ringkasan hasil pengiriman batch.
        """
        if not records:
            print("[BatchDispatcher] Tidak ada rekod untuk dikirim (list kosong).")
            return {
                "total_records": 0,
                "total_batches": 0,
                "successful_records": 0,
                "failed_records": 0,
                "batch_results": []
            }

        # 1. Validasi setiap rekod individual ke PublicationItem
        validated_items: List[PublicationItem] = []
        for idx, rec in enumerate(records):
            try:
                item = self._normalize_to_publication_item(rec)
                validated_items.append(item)
            except ValidationError as val_err:
                print(f"[BatchDispatcher Error] Validasi gagal pada item #{idx}: {val_err}")
                continue

        if not validated_items:
            print("[BatchDispatcher Error] Tidak ada rekod yang lolos validasi skema.")
            return {
                "total_records": len(records),
                "total_batches": 0,
                "successful_records": 0,
                "failed_records": len(records),
                "batch_results": []
            }

        # 2. Bagi ke dalam batch maksimal 50 item
        chunks = self.chunk_records(validated_items)
        print(f"[BatchDispatcher] Mengirimkan {len(validated_items)} rekod dalam {len(chunks)} batch ke {self.endpoint_url}...")

        headers = {
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "application/json",
            "Accept": "application/json"
        }

        successful_count = 0
        failed_count = 0
        batch_results: List[Dict[str, Any]] = []

        # 3. Kirim setiap batch menggunakan requests.post dengan retry policy
        for batch_idx, chunk in enumerate(chunks, 1):
            batch_payload = BatchImportPayload(items=chunk)
            payload_dict = batch_payload.model_dump()

            sent = False
            error_message = None
            response_data = None
            status_code = None

            for attempt in range(1, self.max_retries + 1):
                try:
                    response = requests.post(
                        self.endpoint_url,
                        json=payload_dict,
                        headers=headers,
                        timeout=self.timeout_sec
                    )
                    status_code = response.status_code

                    if status_code in (200, 201):
                        sent = True
                        response_data = response.json()
                        break
                    elif status_code in (401, 403, 422):
                        error_message = f"HTTP {status_code}: {response.text}"
                        break
                    else:
                        error_message = f"Server merespons status {status_code}: {response.text}"

                except requests.RequestException as req_err:
                    error_message = f"Kesalahan koneksi (percobaan {attempt}/{self.max_retries}): {req_err}"
                    time.sleep(1.0 * attempt)

            if sent:
                successful_count += len(chunk)
                print(f" -> [Batch {batch_idx}/{len(chunks)}] Berhasil dikirim! ({len(chunk)} item) - Status: 200 OK")
                batch_results.append({
                    "batch_index": batch_idx,
                    "status": "success",
                    "status_code": status_code,
                    "count": len(chunk),
                    "response": response_data
                })
            else:
                failed_count += len(chunk)
                print(f" -> [Batch {batch_idx}/{len(chunks)}] Gagal dikirim: {error_message}")
                batch_results.append({
                    "batch_index": batch_idx,
                    "status": "failed",
                    "status_code": status_code,
                    "count": len(chunk),
                    "error": error_message
                })

            if batch_idx < len(chunks) and pacing_delay > 0:
                time.sleep(pacing_delay)

        return {
            "total_records": len(validated_items),
            "total_batches": len(chunks),
            "successful_records": successful_count,
            "failed_records": failed_count,
            "batch_results": batch_results
        }

    async def send_single_batch(
        self,
        client: httpx.AsyncClient,
        batch: List[PublicationItem],
        batch_index: int = 1,
        total_batches: int = 1
    ) -> Dict[str, Any]:
        """
        Metode asinkron pendukung untuk integrasi pengujian langsung (mock app).
        """
        payload = BatchImportPayload(items=batch)
        headers = {
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "application/json",
            "Accept": "application/json"
        }
        res = await client.post(self.endpoint_url, json=payload.model_dump(), headers=headers)
        return {
            "batch_index": batch_index,
            "status": "success" if res.status_code in (200, 201) else "failed",
            "status_code": res.status_code,
            "count": len(batch),
            "response": res.json()
        }
