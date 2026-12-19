"""Whether a task may start now, given the memory of this computer and the models already loaded. Pure: the numbers come in as arguments (the API layer reads them from Ollama and the system).

The rules, in order:
  1. Nothing else is active: always start (a task must never wait for ever on a computer that is too small; the model may then run slower, from RAM).
  2. The task's model is already loaded or in use by an active task: start. Ollama serves several requests from one copy, so this costs only a little context memory, never a second copy.
  3. A different model needs its own copy: start only when it fits in free memory (with a margin), else wait until an active task finishes and frees it.
Tasks that use an already loaded model are offered first, so two big models are not swapped in and out."""
from __future__ import annotations

MARGIN = 1.15                    # a model needs about its file size plus context memory
GB = 1e9


def fmt(n: float | None) -> str:
    return "unknown" if n is None else f"{n / GB:.1f} GB"


def free_memory(mem: dict) -> float | None:
    """Memory a new model could use: free VRAM when there is a GPU, else available RAM (None when unknown)."""
    gpu = mem.get("gpu")
    if gpu and gpu.get("free") is not None:
        return float(gpu["free"])
    ram = mem.get("ram_available")
    return float(ram) if ram is not None else None


def order(tasks: list[dict], model_of: dict[str, str], loaded: set[str], active_models: set[str]) -> list[dict]:
    """The ready tasks, those whose model is already in memory first (stable otherwise)."""
    warm = loaded | active_models
    return sorted(tasks, key=lambda t: 0 if model_of.get(t["id"]) in warm else 1)


def decide(model: str, sizes: dict[str, float], loaded: set[str], active_models: set[str], n_active: int, mem: dict) -> tuple[bool, str]:
    """(may start, why not). `sizes`: installed model file sizes in bytes; `loaded`: models Ollama has in memory; `active_models`: models the running tasks use."""
    if n_active == 0:
        return True, ""
    if not model or model in loaded or model in active_models:
        return True, ""
    need = sizes.get(model)
    free = free_memory(mem)
    if need is None or free is None:
        return True, ""                                            # not measurable: do not hold work back on a guess
    if need * MARGIN <= free:
        return True, ""
    return False, f"waiting for memory: {model} needs about {fmt(need * MARGIN)} and {fmt(free)} is free (it starts when a running task finishes)"


def summarize(rows: list[dict]) -> dict:
    """Totals of per-task usage rows: [{"task", "model", "prompt_tokens", "completion_tokens", "calls", "ms"}]."""
    t = {"prompt_tokens": 0, "completion_tokens": 0, "calls": 0, "ms": 0}
    for r in rows:
        for k in t:
            t[k] += int(r.get(k) or 0)
    return {**t, "tokens": t["prompt_tokens"] + t["completion_tokens"]}
