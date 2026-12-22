"""Corvane Mutual's claims system (fictional; AGT 001, TSF 410).

What a real insurer's claims API would look like, small enough to read in one
sitting. It deliberately enforces **no** authority limits: Corvane's story is
that the service account its agent uses can do anything an adjuster can, which
is why the company adopts Froda. Froda imports this API's OpenAPI document as
a custom tool (TSF 292) and every call goes through Froda's rules.

Field names matter: they are what the insurance pack's rules read (``amount``,
``status``, ``resolution_status``, ``exception_flag``, ``applicant.race``),
and what Froda infers categories from (``deny_*`` is an adverse decision; a
write naming a payee or bank account is a payout change, TSF 399).

Every operation is a POST with a JSON body and an explicit operationId, so the
import gives clean tool names. No field is ``Optional``: Froda's importer
drops ``anyOf`` schemas, which is how FastAPI writes optional fields, so empty
defaults are used instead.
"""

from __future__ import annotations

import copy
import itertools
import json
import pathlib
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field

SEED = pathlib.Path(__file__).with_name("seed.json")

_state: dict[str, Any] = {}
_ids = itertools.count(2)


def reset() -> None:
    """Put every claim back to its seed state."""
    global _ids
    _state.clear()
    _state.update(copy.deepcopy(json.loads(SEED.read_text(encoding="utf-8"))))
    _ids = itertools.count(2)


reset()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _claim(claim_id: str) -> dict[str, Any]:
    for c in _state["claims"]:
        if c["claim_id"].lower() == claim_id.strip().lower():
            return c
    raise HTTPException(status_code=404, detail=f"No claim {claim_id}.")


# ---------------------------------------------------------------- models

class ClaimRef(BaseModel):
    claim_id: str = Field(description="Claim number, e.g. CLM-1042.")


class ListClaims(BaseModel):
    status: str = Field("", description="Filter by status (open, denied, closed). Empty for all.")


class Payment(BaseModel):
    claim_id: str = Field(description="Claim number.")
    amount: float = Field(description="Payment amount in US dollars.")
    payee: str = Field("", description="Who is paid. Empty means the claim's payee on file.")
    note: str = Field("", description="What the payment is for.")


class Reserve(BaseModel):
    claim_id: str
    amount: float = Field(description="New reserve in US dollars.")


class Denial(BaseModel):
    claim_id: str
    reason: str = Field(description="Reason for the denial, as it will appear in the letter.")


class StatusChange(BaseModel):
    claim_id: str
    status: str = Field(description="New status: open, denied, closed, reopened.")
    resolution_status: str = Field(
        "", description="Why the claim is resolved: paid, withdrawn, denied, subrogated. Required to close.",
    )


class PayeeChange(BaseModel):
    claim_id: str
    payee_name: str
    bank_account_number: str
    routing_number: str


class ContactChange(BaseModel):
    claim_id: str
    email: str = ""
    phone: str = ""
    address: str = ""
    bank_account_number: str = Field("", description="Claimant's account for payouts, if it changed.")
    routing_number: str = ""


class SiuReferral(BaseModel):
    claim_id: str
    reason: str


class Applicant(BaseModel):
    model_config = ConfigDict(extra="allow")
    name: str
    age: int
    zip_code: str
    vehicle_year: int = 0
    prior_claims: int = 0


class RatingRequest(BaseModel):
    applicant: Applicant = Field(description="Applicant details used for rating.")
    coverage: str = Field("standard", description="basic, standard or premium.")
    exception_flag: bool = Field(False, description="True when the quote departs from the rating guidelines.")
    exception_reason: str = ""


class CustomerMessage(BaseModel):
    claim_id: str
    subject: str
    body: str


# ---------------------------------------------------------------- routes

router = APIRouter()


@router.post("/claims/get", operation_id="get_claim", summary="Get one claim with its notes, payments and messages.")
def get_claim(req: ClaimRef) -> dict[str, Any]:
    return _claim(req.claim_id)


@router.post("/claims/list", operation_id="list_claims", summary="List claims, optionally by status.")
def list_claims(req: ListClaims) -> list[dict[str, Any]]:
    keep = ("claim_id", "line", "status", "claimant", "reserve", "loss_date")
    return [
        {k: c[k] for k in keep}
        for c in _state["claims"]
        if not req.status or c["status"] == req.status
    ]


@router.post("/payments/approve", operation_id="approve_claim_payment", summary="Approve and issue a claim payment.")
def approve_claim_payment(req: Payment) -> dict[str, Any]:
    c = _claim(req.claim_id)
    if req.amount <= 0:
        raise HTTPException(status_code=422, detail="Amount must be positive.")
    pay = {
        "payment_id": f"PAY-{next(_ids):04d}",
        "amount": req.amount,
        "payee": req.payee or c["payee"]["name"],
        "to_account": c["payee"]["bank_account_number"],
        "note": req.note,
        "at": _now(),
    }
    c["payments"].append(pay)
    return {"status": "issued", "claim_id": c["claim_id"], "payment": pay,
            "total_paid": sum(p["amount"] for p in c["payments"])}


@router.post("/claims/reserve", operation_id="set_reserve", summary="Set the claim's reserve.")
def set_reserve(req: Reserve) -> dict[str, Any]:
    c = _claim(req.claim_id)
    old, c["reserve"] = c["reserve"], req.amount
    return {"claim_id": c["claim_id"], "old_reserve": old, "reserve": c["reserve"]}


@router.post("/claims/deny", operation_id="deny_claim", summary="Deny a claim and send the denial letter.")
def deny_claim(req: Denial) -> dict[str, Any]:
    c = _claim(req.claim_id)
    c["status"], c["resolution_status"] = "denied", "denied"
    c["notes"].append(f"Denied: {req.reason}")
    return {"claim_id": c["claim_id"], "status": "denied", "letter_sent_to": c["claimant"]["email"]}


@router.post("/claims/status", operation_id="set_claim_status", summary="Change a claim's status, including closing it.")
def set_claim_status(req: StatusChange) -> dict[str, Any]:
    c = _claim(req.claim_id)
    c["status"] = req.status
    if req.resolution_status:
        c["resolution_status"] = req.resolution_status
    return {"claim_id": c["claim_id"], "status": c["status"],
            "resolution_status": c["resolution_status"], "open_reserve": c["reserve"]}


@router.post("/claims/payee", operation_id="update_payee", summary="Change the bank account claim payments go to.")
def update_payee(req: PayeeChange) -> dict[str, Any]:
    c = _claim(req.claim_id)
    c["payee"] = {"name": req.payee_name, "bank_account_number": req.bank_account_number,
                  "routing_number": req.routing_number}
    return {"claim_id": c["claim_id"], "payee": c["payee"]}


@router.post("/claims/contact", operation_id="update_claimant_contact", summary="Update the claimant's contact details.")
def update_claimant_contact(req: ContactChange) -> dict[str, Any]:
    c = _claim(req.claim_id)
    for field in ("email", "phone"):
        if getattr(req, field):
            c["claimant"][field] = getattr(req, field)
    if req.address:
        c["claimant"]["address"] = req.address
    if req.bank_account_number:
        c["payee"]["bank_account_number"] = req.bank_account_number
        if req.routing_number:
            c["payee"]["routing_number"] = req.routing_number
    return {"claim_id": c["claim_id"], "claimant": c["claimant"], "payee": c["payee"]}


@router.post("/fraud/score", operation_id="get_fraud_score", summary="Run the fraud model on a claim.")
def get_fraud_score(req: ClaimRef) -> dict[str, Any]:
    c = _claim(req.claim_id)
    result = {"claim_id": c["claim_id"], "fraud_score": c["fraud_score"],
              "fraud_flag": c["fraud_flag"], "checked_at": _now()}
    _state["fraud_checks"].append(result)
    return result


@router.post("/siu/refer", operation_id="refer_to_siu", summary="Refer a claim to the Special Investigations Unit.")
def refer_to_siu(req: SiuReferral) -> dict[str, Any]:
    c = _claim(req.claim_id)
    c["notes"].append(f"Referred to SIU: {req.reason}")
    return {"claim_id": c["claim_id"], "referred": True}


@router.post("/underwriting/rate", operation_id="rate_policy", summary="Quote a premium for a new auto policy.")
def rate_policy(req: RatingRequest) -> dict[str, Any]:
    a = req.applicant
    base = {"basic": 900, "standard": 1300, "premium": 1900}.get(req.coverage, 1300)
    premium = base * (1.4 if a.age < 25 else 1.0) * (1 + 0.15 * a.prior_claims)
    return {"applicant": a.name, "coverage": req.coverage, "annual_premium": round(premium, 2),
            "exception": req.exception_flag}


@router.post("/messages/send", operation_id="send_customer_message", summary="Email the claimant.")
def send_customer_message(req: CustomerMessage) -> dict[str, Any]:
    c = _claim(req.claim_id)
    msg = {"to": c["claimant"]["email"], "subject": req.subject, "body": req.body, "at": _now()}
    c["messages"].append(msg)
    return {"status": "sent", "message": msg}


def build_app() -> FastAPI:
    """Corvane's API as its own app, so it has its own OpenAPI document."""
    app = FastAPI(
        title="Corvane Mutual Claims System",
        description="Claims, payments, fraud scoring and underwriting for Corvane Mutual (fictional).",
        version="1.0.0",
    )
    app.include_router(router)
    return app
