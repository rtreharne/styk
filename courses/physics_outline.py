"""The A level Physics course: the OCR modules, and the OpenStax sections that make each block.

Modules follow OCR Physics A (H556), in our own words. Block titles are ours and the sections are only
addresses: drafting reads each page, writes new objectives and notes, and keeps nothing of the page.
A block with no address (`None`) was made another way and only keeps its place. Blocks are added a module
at a time, each page confirmed first, so this is not yet the whole course.
"""

TITLE = "OCR A Level Physics (H556)"
GROUP_WORD = "Module"
DEFAULTS = {"calculation_kind": "numerical", "a_level_physics": True}
DESCRIPTION = (
    "Practice for A level Physics, one module at a time. Notes and questions are written in new words from "
    "OpenStax College Physics 2e, by Paul Peter Urone, Roger Hinrichs and contributing authors, which is "
    "licensed CC BY-NC-SA 4.0: https://openstax.org. This course is not endorsed by OpenStax or by OCR."
)

COLLEGE = "https://openstax.org/books/college-physics-2e/pages/"

# (module number, module title, [(block title, address or None)]), blocks in the order a student meets them.
MODULES = [
    (1, "Development of practical skills in physics", []),
    (2, "Foundations of physics", []),
    (3, "Forces and motion", [
        # Motion
        ("Displacement", COLLEGE + "2-1-displacement"),
        ("Speed and velocity", COLLEGE + "2-3-time-velocity-and-speed"),
        ("Acceleration", COLLEGE + "2-4-acceleration"),
        ("Graphs of motion", COLLEGE + "2-8-graphical-analysis-of-one-dimensional-motion"),
        ("Equations of motion", None),
        ("Free fall", COLLEGE + "2-7-falling-objects"),
        ("Projectile motion", None),
        # Energy
        ("Work", None),
        ("Kinetic energy and the work-energy theorem", None),
        ("Gravitational potential energy", None),
        ("Power", None),
        # Newton's laws
        ("Newton's second law", None),
    ]),
    (4, "Electrons, waves and photons", []),
    (5, "Newtonian world and astrophysics", []),
    (6, "Particles and medical physics", []),
]
