"""Prices in US dollars per million tokens, which is the same as millionths of a dollar per token."""

import math

LONG_PROMPT_TOKENS = 100_000
PRICES = {
    # model: (input, output, input for long prompts, output for long prompts)
    "claude-haiku-5-5": (0.10, 0.50, 0.50, 2.50),
}


def cost_microusd(model, input_tokens, output_tokens):
    """Rounded up. A model with no price listed raises, so it cannot be used unmetered."""
    short_in, short_out, long_in, long_out = PRICES[model]
    long = input_tokens > LONG_PROMPT_TOKENS
    total = input_tokens * (long_in if long else short_in) + output_tokens * (long_out if long else short_out)
    return math.ceil(round(total, 6))
