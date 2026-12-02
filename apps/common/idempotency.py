import hashlib
import json

from django.db import IntegrityError, transaction
from rest_framework.exceptions import ValidationError

from apps.common.exceptions import Conflict
from apps.common.models import IdempotencyRecord


def get_idempotency_key(request):
    key = request.headers.get("Idempotency-Key", "").strip()
    if not key:
        raise ValidationError(
            {"Idempotency-Key": "This header is required for this request."}
        )
    if len(key) > 128:
        raise ValidationError(
            {"Idempotency-Key": "This header must be 128 characters or fewer."}
        )
    return key


@transaction.atomic
def create_idempotently(*, actor, key, operation, payload, model, create):
    request_hash = _request_hash(payload)
    try:
        with transaction.atomic():
            record = IdempotencyRecord.objects.create(
                actor=actor,
                operation=operation,
                key=key,
                request_hash=request_hash,
                target_type=model._meta.label_lower,
            )
    except IntegrityError:
        record = IdempotencyRecord.objects.get(
            actor=actor,
            operation=operation,
            key=key,
        )
        if record.request_hash != request_hash:
            raise Conflict(
                "This Idempotency-Key was already used with a different request."
            )
        if record.target_id is None:
            raise Conflict("The original request has not completed.")
        try:
            return model.objects.get(pk=record.target_id), False
        except model.DoesNotExist as exc:
            raise Conflict("The original resource is no longer available.") from exc

    resource = create()
    record.target_id = resource.pk
    record.save(update_fields=("target_id",))
    return resource, True


def _request_hash(payload):
    serialized = json.dumps(
        payload,
        default=lambda value: str(value.pk) if hasattr(value, "pk") else str(value),
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()
