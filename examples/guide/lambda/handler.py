"""Example adapter Lambda for a step-by-step guide with buttons.

Example code, provided as is (see DISCLAIMER.md). Not production-ready: replace the
in-memory backend with calls to your own system, add authorization checks, and review
logging and error handling for your environment.

The guide flow calls this Lambda with:
  op=context                 -> flat map of strings for the main view
  op=action, action=<name>   -> runs one allowed action, returns ok and message

Rules it follows:
- Always returns a flat map of strings (Invoke Lambda block with STRING_MAP).
- Never raises: errors come back as ok="false" plus a readable message.
- Acts on the CUSTOMER contact, not on the guide contact that runs the flow.
- Refuses unknown actions before calling any backend.
"""
import logging
import os

import boto3

logger = logging.getLogger()
logger.setLevel(logging.INFO)

GUIDE_WORKLOAD = "connect:Guide"
ALLOWED_ACTIONS = {"freeze_card"}
DEFAULT_REASON = {"freeze_card": "Card freeze requested by the customer"}
MIN_REASON_LENGTH = 5

_connect = boto3.client("connect", region_name=os.environ.get("AWS_REGION"))

# Stand-in for your backend. Replace with real calls.
_FAKE_BACKEND = {}


def _segment_value(segment_attributes, key):
    value = (segment_attributes or {}).get(key) or {}
    return str(value.get("ValueString") or "") if isinstance(value, dict) else ""


def customer_contact(contact_data):
    """Return (contact_id, channel) of the customer contact behind the guide contact."""
    own_id = str(contact_data.get("ContactId") or "")
    related = str(contact_data.get("RelatedContactId") or "")
    workload = _segment_value(contact_data.get("SegmentAttributes"), "connect:WorkloadType")
    instance_id = str(contact_data.get("InstanceARN") or "").rsplit("/", 1)[-1]
    if not (workload == GUIDE_WORKLOAD and related) and own_id and instance_id:
        guide = _connect.describe_contact(InstanceId=instance_id, ContactId=own_id).get("Contact") or {}
        if _segment_value(guide.get("SegmentAttributes"), "connect:WorkloadType") == GUIDE_WORKLOAD:
            related = str(guide.get("RelatedContactId") or "")
    target = related or own_id
    channel = contact_data.get("Channel") or ""
    if target != own_id and instance_id:
        channel = (_connect.describe_contact(InstanceId=instance_id, ContactId=target)
                   .get("Contact") or {}).get("Channel", channel)
    return target, channel


def _context(contact_id, channel, notice):
    customer = _FAKE_BACKEND.setdefault(contact_id, {"name": "Test customer", "cardStatus": "active"})
    return {
        "ok": "true",
        "notice": notice if notice and notice != "-" else "Ready.",
        "customerName": customer["name"],
        "channel": channel.title() or "-",
        "cardStatus": customer["cardStatus"],
    }


def _action(contact_id, action, reason):
    if action not in ALLOWED_ACTIONS:
        return {"ok": "false", "message": "This action is not available."}
    if len(reason.strip()) < MIN_REASON_LENGTH:
        reason = DEFAULT_REASON[action]
    _FAKE_BACKEND.setdefault(contact_id, {"name": "Test customer", "cardStatus": "active"})["cardStatus"] = "frozen"
    logger.info("action %s done (reason length %d)", action, len(reason))
    return {"ok": "true", "message": "Card frozen."}


def handler(event, context):
    del context
    details = (event or {}).get("Details") or {}
    params = details.get("Parameters") or {}
    try:
        contact_id, channel = customer_contact(details.get("ContactData") or {})
        op = str(params.get("op") or "context")
        logger.info("guide op %s", op)
        if op == "context":
            result = _context(contact_id, channel, str(params.get("notice") or ""))
        elif op == "action":
            result = _action(contact_id, str(params.get("action") or ""), str(params.get("reason") or ""))
        else:
            result = {"ok": "false", "message": "Unknown operation."}
    except Exception:  # never fail in front of the agent
        logger.exception("guide adapter error")
        result = {"ok": "false", "message": "The service did not answer. Try again."}
    return {k: str(v) for k, v in result.items()}
