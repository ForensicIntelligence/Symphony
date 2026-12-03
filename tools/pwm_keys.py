"""Keyboard hook for the normal PWM gates. The fast path takes six cycles."""

# Keep BIT, its branch and the resume label together in a single scheduler op.
# No-key BIT/BMI takes 4+2 cycles even if the slow path is on another page.
KEY_POLL = (6, "bit $c000\n    bmi @key\n@resume:")

# The normal gate's patched @next jump makes this trailer unreachable without
# a pending key. Unknown keys resume exactly where this gate's poll finished.
KEY_TAIL = ("@key: jsr pwm_handle_key", "    jmp @resume")
