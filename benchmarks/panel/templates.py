"""Explicit single-turn chat prefixes for the public model panel.

Only the system and user messages are used. No template code is evaluated.
"""

LETTERS = "ABCDEFGHIJKLM"


def prompt(template: str, system: str, user: str) -> str:
    if template == "chatml" or template == "qwen3":
        result = (
            f"<|im_start|>system\n{system}<|im_end|>\n"
            f"<|im_start|>user\n{user}<|im_end|>\n"
            "<|im_start|>assistant\n"
        )
        return result + ("<think>\n\n</think>\n\n" if template == "qwen3" else "")
    if template == "granite":
        return (
            f"<|start_of_role|>system<|end_of_role|>{system}<|end_of_text|>\n"
            f"<|start_of_role|>user<|end_of_role|>{user}<|end_of_text|>\n"
            "<|start_of_role|>assistant<|end_of_role|>"
        )
    if template == "danube":
        # Danube's template rejects system messages. Use one user turn.
        content = (system + "\n\n" + user).strip()
        return f"<|prompt|>{content}</s><|answer|>"
    if template == "zephyr":
        return f"<|system|>\n{system}</s>\n<|user|>\n{user}</s>\n<|assistant|>\n"
    if template == "olmo":
        return f"<|endoftext|><|system|>\n{system}\n<|user|>\n{user}\n<|assistant|>\n"
    raise ValueError("unknown single-turn chat template")


def ids(model, template: str, system: str, user: str) -> tuple[list[int], list[int]]:
    """Check every candidate in its actual context, with no automatic BOS injection."""
    text = prompt(template, system, user).encode("utf-8")
    tokens = model.tokenize(text, add_bos=False, special=True)
    choices = []
    for letter in LETTERS:
        full = model.tokenize(text + letter.encode("ascii"), add_bos=False, special=True)
        if len(full) != len(tokens) + 1 or full[:-1] != tokens:
            raise ValueError(f"{template} does not support {letter} as a single continuation")
        choices.append(full[-1])
    if len(set(choices)) != len(LETTERS):
        raise ValueError("non-unique action token ids")
    return tokens, choices
