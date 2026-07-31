"""oneline -- print an object as a single continuous extrusion.

Connected Fermat spirals (Zhao et al., SIGGRAPH Asia 2016) over a spiral-contour
spanning tree, emitted for a printer learned from a gcode it already printed.
"""
from .machine import learn, layer_preamble          # noqa: F401
from .emit import emit, centre_on_bed               # noqa: F401
from . import path                                  # noqa: F401

__version__ = "0.1.0"
