"""The A level Physics course: the OCR modules, and the OpenStax sections that make each block.

Modules follow OCR Physics A (H556), in our own words. Block titles are ours and the sections are only
addresses: drafting reads each page, writes new objectives and notes, and keeps nothing of the page.
A block with no address (`None`) was made another way and only keeps its place. Module 1 and the practical
skills of section 2.2 are not listed: they wait for the owner's outlines.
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
    3: {
        "Displacement": "Motion",
        "Forces and free-body diagrams": "Forces in action",
        "Work": "Energy",
        "Springs and Hooke's law": "Materials",
        "Newton's first law": "Newton's laws and momentum",
    },
    4: {
        "Electric current and charge": "Charge and current",
        "Resistance and Ohm's law": "Energy, power and resistance",
        "Series and parallel circuits": "Electrical circuits",
        "Wave motion": "Waves",
        "Quantisation of energy": "Quantum physics",
    },
    5: {
        "Temperature and absolute zero": "Thermal physics",
        "Angular velocity and the radian": "Circular motion",
        "Period and frequency of oscillations": "Oscillations",
        "Newton's law of gravitation": "Gravitational fields",
        "Star formation": "Stars",
        "Photons and photon energy": "Radiation from stars",
        "Astronomical distances and parallax": "Cosmology",
    },
    6: {
        "Capacitors and capacitance": "Capacitors",
        "Coulomb's law": "Electric fields",
        "Magnetic fields": "Electromagnetism",
        "The nuclear atom": "Nuclear and particle physics",
        "X-rays": "Medical imaging",
    },
}

# (module number, module title, [(block title, address or None)]), blocks in the order a student meets them.
MODULES = [
    (1, "Development of practical skills in physics", []),
    (2, "Foundations of physics", [
        ("Physical quantities and SI units", COLLEGE + "1-2-physical-quantities-and-units"),
        ("Scalars and vectors", COLLEGE + "3-2-vector-addition-and-subtraction-graphical-methods"),
        ("Resolving vectors", COLLEGE + "3-3-vector-addition-and-subtraction-analytical-methods"),
    ]),
    (3, "Forces and motion", [
        # Motion
        ("Displacement", COLLEGE + "2-1-displacement"),
        ("Speed and velocity", COLLEGE + "2-3-time-velocity-and-speed"),
        ("Acceleration", COLLEGE + "2-4-acceleration"),
        ("Graphs of motion", COLLEGE + "2-8-graphical-analysis-of-one-dimensional-motion"),
        ("Equations of motion", None),
        ("Free fall", COLLEGE + "2-7-falling-objects"),
        ("Projectile motion", None),
        # Forces in action
        ("Forces and free-body diagrams", COLLEGE + "4-1-development-of-force-concept"),
        ("Weight, normal contact force and tension", COLLEGE + "4-5-normal-tension-and-other-examples-of-forces"),
        ("Friction", COLLEGE + "5-1-friction"),
        ("Drag and terminal velocity", COLLEGE + "5-2-drag-forces"),
        ("Equilibrium of forces", COLLEGE + "9-1-the-first-condition-for-equilibrium"),
        ("Moments, couples and torque", COLLEGE + "9-2-the-second-condition-for-equilibrium"),
        ("Density", COLLEGE + "11-2-density"),
        ("Pressure", COLLEGE + "11-3-pressure"),
        ("Pressure in fluids", COLLEGE + "11-4-variation-of-pressure-with-depth-in-a-fluid"),
        ("Upthrust and Archimedes' principle", COLLEGE + "11-7-archimedes-principle"),
        # Energy
        ("Work", COLLEGE + "7-1-work-the-scientific-definition"),
        ("Kinetic energy and the work-energy theorem", COLLEGE + "7-2-kinetic-energy-and-the-work-energy-theorem"),
        ("Gravitational potential energy", COLLEGE + "7-3-gravitational-potential-energy"),
        ("Conservation of energy", COLLEGE + "7-6-conservation-of-energy"),
        ("Power", COLLEGE + "7-7-power"),
        # Materials
        ("Springs and Hooke's law", COLLEGE + "16-1-hookes-law-stress-and-strain-revisited"),
        ("Stress, strain and the Young modulus", COLLEGE + "5-3-elasticity-stress-and-strain"),
        # Newton's laws and momentum
        ("Newton's first law", COLLEGE + "4-2-newtons-first-law-of-motion-inertia"),
        ("Newton's second law", None),
        ("Newton's third law", COLLEGE + "4-4-newtons-third-law-of-motion-symmetry-in-forces"),
        ("Linear momentum", COLLEGE + "8-1-linear-momentum-and-force"),
        ("Impulse", COLLEGE + "8-2-impulse"),
        ("Conservation of momentum", COLLEGE + "8-3-conservation-of-momentum"),
        ("Elastic collisions", COLLEGE + "8-4-elastic-collisions-in-one-dimension"),
        ("Inelastic collisions", COLLEGE + "8-5-inelastic-collisions-in-one-dimension"),
        ("Collisions in two dimensions", COLLEGE + "8-6-collisions-of-point-masses-in-two-dimensions"),
    ]),
    (4, "Electrons, waves and photons", [
        # Charge and current
        ("Electric current and charge", COLLEGE + "20-1-current"),
        # Energy, power and resistance
        ("Resistance and Ohm's law", COLLEGE + "20-2-ohms-law-resistance-and-simple-circuits"),
        ("Resistivity", COLLEGE + "20-3-resistance-and-resistivity"),
        ("Electrical energy and power", COLLEGE + "20-4-electric-power-and-energy"),
        # Electrical circuits
        ("Series and parallel circuits", COLLEGE + "21-1-resistors-in-series-and-parallel"),
        ("E.m.f. and internal resistance", COLLEGE + "21-2-electromotive-force-terminal-voltage"),
        ("Kirchhoff's laws", COLLEGE + "21-3-kirchhoffs-rules"),
        ("Voltmeters and ammeters", COLLEGE + "21-4-dc-voltmeters-and-ammeters"),
        # Waves
        ("Wave motion", COLLEGE + "16-9-waves"),
        ("Intensity of waves", COLLEGE + "16-11-energy-in-waves-intensity"),
        ("The electromagnetic spectrum", COLLEGE + "24-3-the-electromagnetic-spectrum"),
        ("Polarisation", COLLEGE + "27-8-polarization"),
        ("Refraction", COLLEGE + "25-3-the-law-of-refraction"),
        ("Total internal reflection", COLLEGE + "25-4-total-internal-reflection"),
        ("Superposition and interference", COLLEGE + "16-10-superposition-and-interference"),
        ("The double-slit experiment", COLLEGE + "27-3-youngs-double-slit-experiment"),
        ("Diffraction gratings", COLLEGE + "27-4-multiple-slit-diffraction"),
        ("Stationary waves", COLLEGE + "17-5-sound-interference-and-resonance-standing-waves-in-air-columns"),
        # Quantum physics
        ("Quantisation of energy", COLLEGE + "29-1-quantization-of-energy"),
        ("The photoelectric effect", COLLEGE + "29-2-the-photoelectric-effect"),
        ("Wave-particle duality", COLLEGE + "29-6-the-wave-nature-of-matter"),
    ]),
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
    (6, "Particles and medical physics", [
        # Capacitors
        ("Capacitors and capacitance", COLLEGE + "19-5-capacitors-and-dielectrics"),
        ("Capacitors in series and parallel", COLLEGE + "19-6-capacitors-in-series-and-parallel"),
        ("Energy stored by a capacitor", COLLEGE + "19-7-energy-stored-in-capacitors"),
        ("Charging and discharging capacitors", COLLEGE + "21-6-dc-circuits-containing-resistors-and-capacitors"),
        # Electric fields
        ("Coulomb's law", COLLEGE + "18-3-coulombs-law"),
        ("Electric field strength", COLLEGE + "18-4-electric-field-concept-of-a-field-revisited"),
        ("Electric field lines", COLLEGE + "18-5-electric-field-lines-multiple-charges"),
        ("Uniform electric fields", COLLEGE + "19-2-electric-potential-in-a-uniform-electric-field"),
        ("Electric potential", COLLEGE + "19-3-electrical-potential-due-to-a-point-charge"),
        # Electromagnetism
        ("Magnetic fields", COLLEGE + "22-3-magnetic-fields-and-magnetic-field-lines"),
        ("The force on a moving charge",
         COLLEGE + "22-4-magnetic-field-strength-force-on-a-moving-charge-in-a-magnetic-field"),
        ("Charged particles in magnetic fields",
         COLLEGE + "22-5-force-on-a-moving-charge-in-a-magnetic-field-examples-and-applications"),
        ("The force on a current-carrying conductor",
         COLLEGE + "22-7-magnetic-force-on-a-current-carrying-conductor"),
        ("Magnetic flux and induced e.m.f.", COLLEGE + "23-1-induced-emf-and-magnetic-flux"),
        ("Faraday's and Lenz's laws", COLLEGE + "23-2-faradays-law-of-induction-lenzs-law"),
        ("Alternating current generators", COLLEGE + "23-5-electric-generators"),
        ("Transformers", COLLEGE + "23-7-transformers"),
        # Nuclear and particle physics
        ("The nuclear atom", COLLEGE + "30-2-discovery-of-the-parts-of-the-atom-electrons-and-nuclei"),
        ("Radioactivity", COLLEGE + "31-1-nuclear-radioactivity"),
        ("The structure of the nucleus", COLLEGE + "31-3-substructure-of-the-nucleus"),
        ("Nuclear decay equations", COLLEGE + "31-4-nuclear-decay-and-conservation-laws"),
        ("Half-life and activity", COLLEGE + "31-5-half-life-and-activity"),
        ("Mass defect and binding energy", COLLEGE + "31-6-binding-energy"),
        ("Nuclear fission", COLLEGE + "32-6-fission"),
        ("Nuclear fusion", COLLEGE + "32-5-fusion"),
        ("Particles and antiparticles", COLLEGE + "33-4-particles-patterns-and-conservation-laws"),
        ("Quarks", COLLEGE + "33-5-quarks-is-that-all-there-is"),
        # Medical imaging
        ("X-rays", COLLEGE + "30-4-x-rays-atomic-origins-and-applications"),
        ("Diagnostic imaging with radioactive tracers", COLLEGE + "32-1-diagnostics-and-medical-imaging"),
        ("Ultrasound", COLLEGE + "17-7-ultrasound"),
    ]),
]
