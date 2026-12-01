"""Example MOM-8 programs for the in-game terminal.

Ports are the six faces of the terminal block, numbered from ``port_base``
(usually 0):

0 +U, 1 -U, 2 +V, 3 -V, 4 outward, 5 inward.

A switch on that face is the input byte (1 or 0). A lamp on that face lights
when the output byte is non-zero. Wires and junctions between the terminal
and the lamp count too.
"""

COUNTER_TO_LAMPS = """\
; Low bit of a counter on the +U lamp (OUT 0).
; F7 runs a slice each frame, so the lamp blinks.
LDI 0
STA 0xF0
LDI 1
STA 0xF1
loop:
LDA 0xF0
ADD 0xF1
STA 0xF0
AND 0xF1
OUT 0
JMP loop
"""

ADD_TWO_SWITCHES = """\
; Switch on +U is IN 0, switch on -U is IN 1.
; Lamp on +V (OUT 2) lights when the sum is not zero.
IN 0
STA 0xE0
IN 1
ADD 0xE0
OUT 2
HLT
"""

EXAMPLES = (
    ("Counter to lamp", COUNTER_TO_LAMPS),
    ("Add two switches", ADD_TWO_SWITCHES),
)
