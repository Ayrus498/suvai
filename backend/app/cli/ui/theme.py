"""Colours and the steaming-bowl mark used by the terminal UI."""
GOLD = "#F5A524"         # brand: saffron gold, as on the website
GOLD_DEEP = "#B45309"
DIM = "grey62"
OK = "green3"
WARN = "orange3"
ERR = "red3"

# A bowl with steam, drawn with block characters (8 rows, 13 columns wide).
MARK = [
    "  ▗▖  ▗▖  ▗▖ ",
    "  ▝▘  ▐▌  ▝▘ ",
    "  ▗▖  ▝▘  ▗▖ ",
    "▄▄▄▄▄▄▄▄▄▄▄▄▄",
    "▜███████████▛",
    " ▜█████████▛ ",
    "   ▀▀▀▀▀▀▀   ",
    "             ",
]

# The phases of one response, shown as the spinner label and as one line each in the transcript.
PHASE_PREPARING = "Recipe preparing…"     # the prompt is accepted; the model is loading or getting ready
PHASE_COOKING = "Cooking…"               # the model is writing, reading files or running commands
PHASE_SERVED = "Served"                  # the result is delivered
