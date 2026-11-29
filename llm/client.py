"""The only module that talks to the model provider.

Nothing here logs or stores prompts or replies: they can contain a creator's uploaded text.
"""

import base64
import json
import re

import anthropic
from django.conf import settings
from pydantic import ValidationError

from llm import budget, pricing

# Allowance for the schema and message framing when estimating a prompt's size.
OVERHEAD_TOKENS = 2_000
# Generous: a page is sent as both its text and a picture of it.
TOKENS_PER_PDF_PAGE = 5_000
# Not tab or line ends. In a reply these are usually a damaged LaTeX command, such as \frac.
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


class ModelError(Exception):
    """The call produced nothing usable."""


class Refused(ModelError):
    """The model declined. This is never a judgement on anyone's work."""


class Unavailable(ModelError):
    """The service could not be reached or rejected the request."""


def _client(timeout, retries):
    return anthropic.Anthropic(timeout=timeout, max_retries=retries)


def ask(task, *, system, user, schema, payer, max_tokens, effort="low", timeout=120, retries=1,
        pdf=None, pdf_pages=0):
    """Make one structured call within the budget and return a validated `schema` instance.

    A PDF is sent inside the request, never to the provider's file storage.
    """
    model = settings.LLM_MODELS[task]
    # A token is at least one byte, so the byte length can only overestimate the tokens.
    most_input = len(system.encode()) + len(user.encode()) + OVERHEAD_TOKENS
    content = user
    if pdf:
        most_input += pdf_pages * TOKENS_PER_PDF_PAGE
        source = {"type": "base64", "media_type": "application/pdf", "data": base64.b64encode(pdf).decode()}
        content = [{"type": "document", "source": source}, {"type": "text", "text": user}]
    call = budget.reserve(payer, task, model, pricing.cost_microusd(model, most_input, max_tokens))
    try:
        reply = _client(timeout, retries).messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": content}],
            output_config={
                "effort": effort,
                "format": {"type": "json_schema", "schema": anthropic.transform_schema(schema)},
            },
        )
    except anthropic.APIStatusError as error:
        # A rejected request is not billed. After a server error that is unknown, so keep the charge.
        if error.status_code < 500:
            budget.settle(call, 0, 0, 0, f"error {error.status_code}")
        raise Unavailable(f"status {error.status_code}") from None
    except anthropic.APIError as error:
        raise Unavailable(type(error).__name__) from None

    usage = reply.usage
    input_tokens = (
        usage.input_tokens
        + (usage.cache_creation_input_tokens or 0)
        + (usage.cache_read_input_tokens or 0)
    )
    cost = pricing.cost_microusd(model, input_tokens, usage.output_tokens)
    budget.settle(call, cost, input_tokens, usage.output_tokens, reply.stop_reason or "")

    if reply.stop_reason == "refusal":
        raise Refused("refusal")
    if reply.stop_reason != "end_turn":
        raise ModelError(f"stopped: {reply.stop_reason}")
    text = "".join(block.text for block in reply.content if block.type == "text")
    try:
        data = json.loads(text)
        if _has_control_characters(data):
            raise ModelError("reply contained control characters")
        return schema.model_validate(data)
    except (ValueError, ValidationError):
        raise ModelError("reply did not match the schema") from None


def _has_control_characters(value):
    if isinstance(value, str):
        return bool(CONTROL.search(value))
    if isinstance(value, dict):
        value = list(value.values())
    return isinstance(value, list) and any(map(_has_control_characters, value))
