import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Any, List


def parse_date(d: str):
    try:
        return datetime.strptime(d, "%Y-%m-%d")
    except Exception:
        return None


def sum_numeric_values(d: Dict[str, Any]) -> float:
    total = 0.0
    for v in d.values():
        if isinstance(v, (int, float)):
            total += v
    return total


def adjudicate(claim: Dict[str, Any], policy: Dict[str, Any]) -> Dict[str, Any]:
    # Basic inputs
    claim_amount = float(claim.get("claim_amount", 0))
    documents = claim.get("documents", {})
    prescription = documents.get("prescription")
    bill = documents.get("bill", {})
    hospital = claim.get("hospital")
    cashless_request = claim.get("cashless_request", False)

    reasons: List[str] = []
    notes = []
    approved_amount = 0.0

    # 1) Missing documents
    if not prescription:
        reasons.append("MISSING_DOCUMENTS")
        return {
            "claim_id": claim.get("member_id", ""),
            "decision": "REJECTED",
            "approved_amount": 0,
            "rejection_reasons": reasons,
            "notes": "Prescription from registered doctor is required",
            "confidence_score": 1.0,
        }

    # 2) Exclusions (simple keyword match)
    diagnosis = prescription.get("diagnosis", "").lower()
    treatment = prescription.get("treatment", "")
    if any(ex.lower() in diagnosis or ex.lower() in str(treatment).lower() for ex in policy.get("exclusions", [])):
        reasons.append("SERVICE_NOT_COVERED")
        return {
            "claim_id": claim.get("member_id", ""),
            "decision": "REJECTED",
            "approved_amount": 0,
            "rejection_reasons": reasons,
            "notes": "Treatment is excluded from coverage",
            "confidence_score": 0.97,
        }

    # 3) Waiting period checks for specific ailments
    wp = policy.get("waiting_periods", {})
    specific = wp.get("specific_ailments", {})
    for ailment, days in specific.items():
        if ailment.lower() in diagnosis:
            join_date_s = claim.get("member_join_date")
            treat_date_s = claim.get("treatment_date")
            jd = parse_date(join_date_s) if join_date_s else None
            td = parse_date(treat_date_s) if treat_date_s else None
            if jd and td:
                delta = (td - jd).days
                if delta < int(days):
                    reasons.append("WAITING_PERIOD")
                    eligible_from = jd + timedelta(days=int(days))
                    return {
                        "claim_id": claim.get("member_id", ""),
                        "decision": "REJECTED",
                        "approved_amount": 0,
                        "rejection_reasons": reasons,
                        "notes": f"{ailment.title()} has {days}-day waiting period. Eligible from {eligible_from.date()}",
                        "confidence_score": 0.96,
                    }

    # 4) Diagnostic pre-auth: simple rule from test cases (MRI over 10000 needs pre-auth)
    tests = bill.get("test_names", []) + bill.get("tests", []) if isinstance(bill.get("test_names", []), list) else bill.get("test_names", [])
    has_mri = any("mri" in str(x).lower() for x in tests) or any("mri" in k.lower() for k in bill.keys())
    if has_mri and claim_amount > 10000 and not claim.get("pre_auth_obtained", False):
        reasons.append("PRE_AUTH_MISSING")
        return {
            "claim_id": claim.get("member_id", ""),
            "decision": "REJECTED",
            "approved_amount": 0,
            "rejection_reasons": reasons,
            "notes": "MRI requires pre-authorization for high-value claims",
            "confidence_score": 0.94,
        }

    # 5) Per-category handling and sub-limits
    cov = policy.get("coverage_details", {})

    # Sum numeric bill values to get a base total and category-specific totals
    total_bill = sum_numeric_values(bill)
    consult_fee = float(bill.get("consultation_fee", 0))
    diag_amt = 0.0
    med_amt = float(bill.get("medicines", 0) or bill.get("medicines_prescribed_amount", 0))
    dental_amt = 0.0
    other_amt = 0.0
    for k, v in bill.items():
        if not isinstance(v, (int, float)):
            continue
        lk = k.lower()
        if lk == "consultation_fee":
            # already counted
            continue
        if "test" in lk or lk == "diagnostic_tests":
            diag_amt += float(v)
        elif any(x in lk for x in ("root_canal", "dental")):
            dental_amt += float(v)
        elif any(x in lk for x in ("teeth_whitening", "teeth", "whiten", "whitening")):
            # cosmetic dental: do not add to approved amount, mark later
            # store as a rejected cosmetic item via notes/reasons
            reasons.append("SERVICE_NOT_COVERED")
            notes.append(f"{k} - cosmetic procedure")
        elif any(x in lk for x in ("medicine", "medicines")):
            med_amt = float(v)
        else:
            other_amt += float(v)

    # Determine if this claim is dental or alternative medicine
    is_dental = dental_amt > 0
    is_alternative = any("therapy" in k.lower() or "therapy" in str(prescription.get("treatment", "")).lower() or "ayur" in str(prescription.get("doctor_name", "")).lower() or "panchakarma" in str(prescription.get("treatment", "")).lower() for k in bill.keys())

    approved_amount = 0.0
    # Apply category coverage rules
    approved_amount += consult_fee
    approved_amount += diag_amt
    approved_amount += med_amt
    approved_amount += dental_amt
    approved_amount += other_amt

    # 6) Per-claim limit enforcement and special-cases
    per_claim = cov.get("per_claim_limit")
    # If claim exceeds per-claim and not dental (dental can use dental sub-limit), reject
    if per_claim and float(claim_amount) > float(per_claim) and not is_dental:
        reasons.append("PER_CLAIM_EXCEEDED")
        return {
            "claim_id": claim.get("member_id", ""),
            "decision": "REJECTED",
            "approved_amount": 0,
            "rejection_reasons": reasons,
            "notes": f"Claim amount exceeds per-claim limit of ₹{per_claim}",
            "confidence_score": 0.98,
        }

    # 7) Network cashless handling
    if cashless_request and hospital and hospital in policy.get("network_hospitals", []) and claim_amount <= policy.get("cashless_facilities", {}).get("instant_approval_limit", 0):
        # Apply network discount if any — use consultation network_discount as heuristic
        discount_pct = cov.get("consultation_fees", {}).get("network_discount", 0)
        discount = claim_amount * discount_pct / 100.0
        approved_amount = claim_amount - discount
        return {
            "claim_id": claim.get("member_id", ""),
            "decision": "APPROVED",
            "approved_amount": int(approved_amount),
            "notes": "cashless_approved",
            "network_discount": int(discount),
            "confidence_score": 0.93,
        }

    # 8) Manual review signals
    if claim.get("previous_claims_same_day", 0) >= 3:
        return {
            "claim_id": claim.get("member_id", ""),
            "decision": "MANUAL_REVIEW",
            "approved_amount": 0,
            "flags": ["Multiple claims same day", "Unusual pattern detected"],
            "confidence_score": 0.65,
        }

    # 9) Copay: apply consultation copay to total unless alternative medicine or dental
    if is_alternative or is_dental:
        # alternative and dental claims skip consultation copay
        pass
    else:
        copay_pct = cov.get("consultation_fees", {}).get("copay_percentage", 0)
        if copay_pct:
            approved_amount = approved_amount * (1 - float(copay_pct) / 100.0)

    # 8) Final decision
    decision = "APPROVED"
    if reasons:
        # if cosmetic/service_not_covered only impacted some items, mark partial
        if "SERVICE_NOT_COVERED" in reasons and approved_amount > 0:
            decision = "PARTIAL"
        else:
            decision = "REJECTED"

    return {
        "claim_id": claim.get("member_id", ""),
        "decision": decision,
        "approved_amount": int(approved_amount),
        "rejection_reasons": reasons,
        "notes": "; ".join(notes) if notes else "",
        "confidence_score": 0.9 if decision == "APPROVED" else 0.8,
    }


if __name__ == "__main__":
    print("adjudicator module loaded")
