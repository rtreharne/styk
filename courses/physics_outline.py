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
    "OpenStax College Physics 2e (Paul Peter Urone, Roger Hinrichs), University Physics Volume 1 (Samuel J. "
    "Ling, Jeff Sanny, William Moebs) and Astronomy 2e (Andrew Fraknoi, David Morrison, Sidney C. Wolff), "
    "with contributing authors, all licensed CC BY-NC-SA 4.0: https://openstax.org. This course is not "
    "endorsed by OpenStax or by OCR."
)

COLLEGE = "https://openstax.org/books/college-physics-2e/pages/"
UNIVERSITY = "https://openstax.org/books/university-physics-volume-1/pages/"
ASTRONOMY = "https://openstax.org/books/astronomy-2e/pages/"

# Where each section of a module starts: the title of its first block. A section runs until the next one
# starts, and a module with none has none.
SECTIONS = {
    3: {"Displacement": "Motion", "Work": "Energy", "Newton's second law": "Newton's laws"},
    5: {
        "Temperature and absolute zero": "Thermal physics",
        "Angular velocity and the radian": "Circular motion",
        "Period and frequency of oscillations": "Oscillations",
        "Newton's law of gravitation": "Gravitational fields",
        "Star formation": "Stars",
        "Photons and photon energy": "Radiation from stars",
        "Astronomical distances and parallax": "Cosmology",
    },
}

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
        ("Work", COLLEGE + "7-1-work-the-scientific-definition"),
        ("Kinetic energy and the work-energy theorem", COLLEGE + "7-2-kinetic-energy-and-the-work-energy-theorem"),
        ("Gravitational potential energy", COLLEGE + "7-3-gravitational-potential-energy"),
        ("Power", COLLEGE + "7-7-power"),
        # Newton's laws
        ("Newton's second law", None),
    ]),
    (4, "Electrons, waves and photons", []),
    (5, "Newtonian world and astrophysics", [
        # Thermal physics
        ("Temperature and absolute zero", COLLEGE + "13-1-temperature"),
        ("Internal energy and heat", COLLEGE + "14-1-heat"),
        ("Specific heat capacity", COLLEGE + "14-2-temperature-change-and-heat-capacity"),
        ("Specific latent heat", COLLEGE + "14-3-phase-change-and-latent-heat"),
        ("The ideal gas equation", COLLEGE + "13-3-the-ideal-gas-law"),
        ("Kinetic theory of gases", COLLEGE + "13-4-kinetic-theory-atomic-and-molecular-explanation-of-pressure-and-temperature"),
        # Circular motion
        ("Angular velocity and the radian", COLLEGE + "6-1-rotation-angle-and-angular-velocity"),
        ("Centripetal acceleration", COLLEGE + "6-2-centripetal-acceleration"),
        ("Centripetal force", COLLEGE + "6-3-centripetal-force"),
        # Oscillations
        ("Period and frequency of oscillations", COLLEGE + "16-2-period-and-frequency-in-oscillations"),
        ("Simple harmonic motion", COLLEGE + "16-3-simple-harmonic-motion-a-special-periodic-motion"),
        ("The simple pendulum", COLLEGE + "16-4-the-simple-pendulum"),
        ("Circular motion and simple harmonic motion", COLLEGE + "16-6-uniform-circular-motion-and-simple-harmonic-motion"),
        ("Energy in simple harmonic motion", COLLEGE + "16-5-energy-and-the-simple-harmonic-oscillator"),
        ("Damped oscillations", COLLEGE + "16-7-damped-harmonic-motion"),
        ("Forced oscillations and resonance", COLLEGE + "16-8-forced-oscillations-and-resonance"),
        # Gravitational fields
        ("Newton's law of gravitation", UNIVERSITY + "13-1-newtons-law-of-universal-gravitation"),
        ("Gravitational field strength", UNIVERSITY + "13-2-gravitation-near-earths-surface"),
        ("Gravitational potential energy and escape velocity",
         UNIVERSITY + "13-3-gravitational-potential-energy-and-total-energy"),
        ("Satellite orbits", UNIVERSITY + "13-4-satellite-orbits-and-energy"),
        ("Kepler's laws of planetary motion", UNIVERSITY + "13-5-keplers-laws-of-planetary-motion"),
        # Stars
        ("Star formation", ASTRONOMY + "21-1-star-formation"),
        ("The Hertzsprung-Russell diagram", ASTRONOMY + "18-4-the-h-r-diagram"),
        ("Stars becoming red giants", ASTRONOMY + "22-1-evolution-from-the-main-sequence-to-red-giants"),
        ("The death of low-mass stars", ASTRONOMY + "23-1-the-death-of-low-mass-stars"),
        ("Massive stars and supernovae", ASTRONOMY + "23-2-evolution-of-massive-stars-an-explosive-finish"),
        ("Neutron stars", ASTRONOMY + "23-4-pulsars-and-the-discovery-of-neutron-stars"),
        ("Black holes", ASTRONOMY + "24-5-black-holes"),
        # Radiation from stars
        ("Photons and photon energy", COLLEGE + "29-3-photon-energies-and-the-electromagnetic-spectrum"),
        ("Energy levels and spectral lines", COLLEGE + "30-3-bohrs-theory-of-the-hydrogen-atom"),
        ("Continuous, emission and absorption spectra", ASTRONOMY + "5-5-formation-of-spectral-lines"),
        ("Black-body radiation: Wien's and Stefan's laws", ASTRONOMY + "5-2-the-electromagnetic-spectrum"),
        ("The brightness and luminosity of stars", ASTRONOMY + "17-1-the-brightness-of-stars"),
        ("The radius of a star", ASTRONOMY + "18-3-diameters-of-stars"),
        # Cosmology
        ("Astronomical distances and parallax", ASTRONOMY + "19-1-fundamental-units-of-distance"),
        ("The Doppler effect and redshift", ASTRONOMY + "5-6-the-doppler-effect"),
        ("Hubble's law and the expanding universe", ASTRONOMY + "26-5-the-expanding-universe"),
        ("The age of the universe", ASTRONOMY + "29-1-the-age-of-the-universe"),
        ("The Big Bang", ASTRONOMY + "29-3-the-beginning-of-the-universe"),
        ("The cosmic microwave background", ASTRONOMY + "29-4-the-cosmic-microwave-background"),
        ("Dark matter", ASTRONOMY + "25-3-the-mass-of-the-galaxy"),
        ("Models of the universe", ASTRONOMY + "29-2-a-model-of-the-universe"),
    ]),
    (6, "Particles and medical physics", []),
]
