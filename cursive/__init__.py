"""cursive -- writing without lifting the pen.

Named on Aug 1 2026. The project was called `oneline`, and that name promised
something it does not deliver: the bead DOES break, wherever the object itself
is in separate pieces. What it really means is narrower and truer --

    the bead breaks only where the object does

which is exactly what cursive handwriting is. Letters joined, the pen lifted
only between words. Not a metaphor stretched to fit; the same property.

Connected Fermat spirals (Zhao et al., SIGGRAPH Asia 2016) over a spiral-contour
spanning tree, emitted for a printer learned from a gcode it already printed.
"""
from .machine import learn, layer_preamble          # noqa: F401
from .emit import emit, centre_on_bed               # noqa: F401
from . import path                                  # noqa: F401

__version__ = "0.1.0"
