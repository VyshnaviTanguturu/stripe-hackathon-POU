"""ProofOfUse SDK client."""
import time
import httpx
from dataclasses import dataclass
from typing import List, Optional

from proofofuse_sdk.seal import canonical, seal_hash, output_hash, GENESIS, to_utc_iso


@dataclass
class SealResult:
    seal_id: str
    seq: int
    seal_hash: str
    notary_sig: str
    notary_received_at: str


@dataclass
class ForwardResult:
    identifier: str
    status: str
    claimed_seal_ids: list
    mode: str


class AgentNowLocalStore:
    """Interface to store seals in agentnow.local_seals."""

    def __init__(self, db_session):
        self.db = db_session

    def get_last_seal(self, buyer_ref: str):
        from app.models import AgentNowLocalSeal
        return (
            self.db.query(AgentNowLocalSeal)
            .filter(AgentNowLocalSeal.buyer_ref == buyer_ref)
            .order_by(AgentNowLocalSeal.seq.desc())
            .first()
        )

    def save_seal(self, seal_data: dict):
        from app.models import AgentNowLocalSeal
        row = AgentNowLocalSeal(**seal_data)
        self.db.add(row)
        self.db.flush()


class ProofOfUseClient:
    """SDK client that AgentNow's backend calls."""

    def __init__(self, base_url: str, sdk_key: str, tenant_id: str, local_store: AgentNowLocalStore):
        self.base_url = base_url.rstrip("/")
        self.sdk_key = sdk_key
        self.tenant_id = tenant_id
        self.local_store = local_store
        self.http = httpx.Client(
            base_url=self.base_url,
            headers={"X-POU-Key": sdk_key, "Content-Type": "application/json"},
            timeout=30.0,
        )

    def seal_job(self, buyer_ref: str, stripe_customer_id: str, job: dict) -> SealResult:
        """Seal a single job."""
        results = self.seal_jobs(buyer_ref, stripe_customer_id, [job])
        return results[0]

    def seal_jobs(self, buyer_ref: str, stripe_customer_id: str, jobs: list) -> List[SealResult]:
        """Seal multiple jobs in one HTTP call."""
        # Get last local seal for chain
        last = self.local_store.get_last_seal(buyer_ref)
        prev_seq = last.seq if last else 0
        prev_h = last.seal_hash if last else GENESIS

        seals_payload = []
        for i, job in enumerate(jobs):
            seq = prev_seq + 1 + i
            seal_id = f"seal_{buyer_ref}_{seq:06d}"
            tokens_str = f"{job['tokens']:.3f}"

            record = {
                "tenant_id": self.tenant_id,
                "stripe_customer_id": stripe_customer_id,
                "buyer_ref": buyer_ref,
                "seq": seq,
                "job_id": job["id"],
                "batch_id": job.get("batch_id"),
                "tokens": tokens_str,
                "model": job["model"],
                "input_tokens": job["input_tokens"],
                "output_tokens": job["output_tokens"],
                "tool_calls": job["tool_calls"],
                "completed_at": to_utc_iso(job["completed_at"]),
                "api_key_id": job["api_key_id"],
                "ip": job["ip"],
                "project": job["project"],
                "output_hash": output_hash(job["id"], tokens_str),
            }

            canon = canonical(record)
            s_hash = seal_hash(prev_h, canon)

            seals_payload.append({
                "seal_id": seal_id,
                "seq": seq,
                "job_id": job["id"],
                "batch_id": job.get("batch_id"),
                "tokens": tokens_str,
                "model": job["model"],
                "input_tokens": job["input_tokens"],
                "output_tokens": job["output_tokens"],
                "tool_calls": job["tool_calls"],
                "completed_at": to_utc_iso(job["completed_at"]),
                "api_key_id": job["api_key_id"],
                "ip": job["ip"],
                "project": job["project"],
                "output_hash": record["output_hash"],
                "prev_hash": prev_h,
                "seal_hash": s_hash,
                "canonical": canon,
            })
            prev_h = s_hash

        # Send to notary with retry
        body = {
            "tenant_id": self.tenant_id,
            "buyer_ref": buyer_ref,
            "stripe_customer_id": stripe_customer_id,
            "seals": seals_payload,
        }

        resp = self._post_with_retry("/api/sdk/seals", body)
        items = resp["items"]

        # Save to local store
        results = []
        for sp, item in zip(seals_payload, items):
            self.local_store.save_seal({
                "seal_id": sp["seal_id"],
                "buyer_ref": buyer_ref,
                "seq": sp["seq"],
                "canonical_json": sp["canonical"],
                "prev_hash": sp["prev_hash"],
                "seal_hash": sp["seal_hash"],
                "notary_sig": item["notary_sig"],
                "notary_received_at": item["notary_received_at"],
            })
            results.append(SealResult(
                seal_id=sp["seal_id"],
                seq=sp["seq"],
                seal_hash=sp["seal_hash"],
                notary_sig=item["notary_sig"],
                notary_received_at=item["notary_received_at"],
            ))

        return results

    def report_usage(
        self,
        identifier: str,
        stripe_customer_id: str,
        buyer_ref: str,
        value: str,
        seal_ids: List[str],
        timestamp: str,
        source: str = "sdk",
    ) -> ForwardResult:
        """Forward usage to Stripe through ProofOfUse."""
        body = {
            "tenant_id": self.tenant_id,
            "buyer_ref": buyer_ref,
            "stripe_customer_id": stripe_customer_id,
            "identifier": identifier,
            "value": value,
            "seal_ids": seal_ids,
            "timestamp": timestamp,
            "source": source,
        }
        resp = self._post_with_retry("/api/sdk/meter-events", body)
        return ForwardResult(
            identifier=resp["identifier"],
            status=resp["status"],
            claimed_seal_ids=resp.get("claimed_seal_ids", []),
            mode=resp.get("mode", "observe"),
        )

    def _post_with_retry(self, path: str, body: dict, retries: int = 3) -> dict:
        delays = [0.5, 1.0, 2.0]
        last_err = None
        for attempt in range(retries):
            try:
                resp = self.http.post(path, json=body)
                if resp.status_code in (200, 201):
                    return resp.json()
                if resp.status_code == 409:
                    data = resp.json()
                    detail = data.get("detail", data)
                    if isinstance(detail, dict):
                        raise Exception(f"Conflict: {detail.get('code', 'UNKNOWN')} - {detail.get('message', '')}")
                    raise Exception(f"Conflict: {detail}")
                resp.raise_for_status()
            except Exception as e:
                last_err = e
                if attempt < retries - 1:
                    time.sleep(delays[attempt])
        raise last_err or Exception("SDK request failed after retries")
