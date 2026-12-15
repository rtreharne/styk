"""Units, constants and plausible sizes. All from these tables, never from the model.

A dimension is the powers of (m, kg, s, A, K, mol).
"""

import math

NONE = (0, 0, 0, 0, 0, 0)


def _d(m=0, kg=0, s=0, A=0, K=0, mol=0):
    return (m, kg, s, A, K, mol)


LENGTH, TIME, MASS = _d(m=1), _d(s=1), _d(kg=1)
SPEED, ACCELERATION, FREQUENCY = _d(m=1, s=-1), _d(m=1, s=-2), _d(s=-1)
FORCE, ENERGY, POWER = _d(1, 1, -2), _d(2, 1, -2), _d(2, 1, -3)
PRESSURE, DENSITY, MOMENTUM = _d(-1, 1, -2), _d(-3, 1), _d(1, 1, -1)
CHARGE, CURRENT, VOLTAGE = _d(s=1, A=1), _d(A=1), _d(2, 1, -3, -1)
RESISTANCE, CAPACITANCE, RESISTIVITY = _d(2, 1, -3, -2), _d(-2, -1, 4, 2), _d(3, 1, -3, -2)
FLUX_DENSITY, FLUX = _d(0, 1, -2, -1), _d(2, 1, -2, -1)
FIELD, SPRING, INTENSITY = _d(1, 1, -3, -1), _d(0, 1, -2), _d(0, 1, -3)
TEMPERATURE, AMOUNT, AREA, VOLUME = _d(K=1), _d(mol=1), _d(m=2), _d(m=3)
HEAT_CAPACITY, SPECIFIC_HEAT, LATENT = _d(2, 1, -2, K=-1), _d(2, 0, -2, K=-1), _d(2, 0, -2)

# name: (factor to SI, dimension, LaTeX inside \mathrm{})
UNITS = {"": (1, NONE, ""), "%": (0.01, NONE, r"\%"), "rad": (1, NONE, "rad"), "°": (math.pi / 180, NONE, "°")}


def _units(dimension, *entries):
    for name, factor, latex in entries:
        UNITS[name] = (factor, dimension, latex)


_units(LENGTH, ("m", 1, "m"), ("cm", 1e-2, "cm"), ("mm", 1e-3, "mm"), ("um", 1e-6, r"\mu m"),
       ("nm", 1e-9, "nm"), ("km", 1e3, "km"), ("AU", 1.496e11, "AU"), ("ly", 9.461e15, "ly"),
       ("pc", 3.086e16, "pc"), ("kpc", 3.086e19, "kpc"), ("Mpc", 3.086e22, "Mpc"),
       ("Mly", 9.461e21, "Mly"), ("Gly", 9.461e24, "Gly"))
_units(TIME, ("s", 1, "s"), ("ms", 1e-3, "ms"), ("us", 1e-6, r"\mu s"), ("ns", 1e-9, "ns"),
       ("min", 60, "min"), ("h", 3600, "h"), ("yr", 3.156e7, "yr"), ("Gyr", 3.156e16, "Gyr"))
_units(FREQUENCY, ("Hz", 1, "Hz"), ("kHz", 1e3, "kHz"), ("MHz", 1e6, "MHz"), ("GHz", 1e9, "GHz"),
       ("km s^-1 Mpc^-1", 1e3 / 3.086e22, r"km\,s^{-1}\,Mpc^{-1}"),
       ("km s^-1 Mly^-1", 1e3 / 9.461e21, r"km\,s^{-1}\,Mly^{-1}"),
       ("s^-1", 1, "s^{-1}"), ("rad s^-1", 1, r"rad\,s^{-1}"), ("Bq", 1, "Bq"), ("kBq", 1e3, "kBq"))
_units(SPEED, ("m s^-1", 1, r"m\,s^{-1}"), ("km s^-1", 1e3, r"km\,s^{-1}"))
_units(ACCELERATION, ("m s^-2", 1, r"m\,s^{-2}"), ("N kg^-1", 1, r"N\,kg^{-1}"))
_units(MASS, ("kg", 1, "kg"), ("g", 1e-3, "g"))
_units(FORCE, ("N", 1, "N"), ("kN", 1e3, "kN"))
_units(ENERGY, ("J", 1, "J"), ("kJ", 1e3, "kJ"), ("MJ", 1e6, "MJ"), ("N m", 1, r"N\,m"),
       ("eV", 1.602e-19, "eV"), ("keV", 1.602e-16, "keV"), ("MeV", 1.602e-13, "MeV"))
_units(POWER, ("W", 1, "W"), ("mW", 1e-3, "mW"), ("kW", 1e3, "kW"), ("MW", 1e6, "MW"))
_units(PRESSURE, ("Pa", 1, "Pa"), ("kPa", 1e3, "kPa"), ("MPa", 1e6, "MPa"), ("GPa", 1e9, "GPa"))
_units(DENSITY, ("kg m^-3", 1, r"kg\,m^{-3}"))
_units(MOMENTUM, ("kg m s^-1", 1, r"kg\,m\,s^{-1}"), ("N s", 1, r"N\,s"))
_units(CHARGE, ("C", 1, "C"), ("uC", 1e-6, r"\mu C"), ("nC", 1e-9, "nC"))
_units(CURRENT, ("A", 1, "A"), ("mA", 1e-3, "mA"), ("uA", 1e-6, r"\mu A"))
_units(VOLTAGE, ("V", 1, "V"), ("mV", 1e-3, "mV"), ("kV", 1e3, "kV"))
_units(RESISTANCE, ("Ω", 1, r"\Omega"), ("kΩ", 1e3, r"k\Omega"), ("MΩ", 1e6, r"M\Omega"))
_units(CAPACITANCE, ("F", 1, "F"), ("uF", 1e-6, r"\mu F"), ("nF", 1e-9, "nF"), ("pF", 1e-12, "pF"))
_units(RESISTIVITY, ("Ω m", 1, r"\Omega\,m"))
_units(FLUX_DENSITY, ("T", 1, "T"), ("mT", 1e-3, "mT"))
_units(FLUX, ("Wb", 1, "Wb"))
_units(FIELD, ("V m^-1", 1, r"V\,m^{-1}"), ("N C^-1", 1, r"N\,C^{-1}"))
_units(SPRING, ("N m^-1", 1, r"N\,m^{-1}"))
_units(INTENSITY, ("W m^-2", 1, r"W\,m^{-2}"))
_units(TEMPERATURE, ("K", 1, "K"))
_units(AMOUNT, ("mol", 1, "mol"))
_units(AREA, ("m^2", 1, "m^{2}"), ("cm^2", 1e-4, "cm^{2}"), ("mm^2", 1e-6, "mm^{2}"))
_units(VOLUME, ("m^3", 1, "m^{3}"), ("cm^3", 1e-6, "cm^{3}"))
_units(HEAT_CAPACITY, ("J K^-1", 1, r"J\,K^{-1}"))
_units(SPECIFIC_HEAT, ("J kg^-1 K^-1", 1, r"J\,kg^{-1}\,K^{-1}"))
_units(LATENT, ("J kg^-1", 1, r"J\,kg^{-1}"))
_units(_d(m=-1), ("m^-1", 1, "m^{-1}"), ("lines mm^-1", 1e3, r"lines\,mm^{-1}"))

CONSTANTS = {
    "pi": (math.pi, NONE),
    "c": (2.998e8, SPEED),
    "g": (9.81, ACCELERATION),
    "h": (6.626e-34, _d(2, 1, -1)),
    "q_e": (1.602e-19, CHARGE),
    "m_e": (9.109e-31, MASS),
    "m_p": (1.673e-27, MASS),
    "m_u": (1.661e-27, MASS),
    "G": (6.674e-11, _d(3, -1, -2)),
    "eps0": (8.854e-12, _d(-3, -1, 4, 2)),
    "k_B": (1.381e-23, HEAT_CAPACITY),
    "N_A": (6.022e23, _d(mol=-1)),
    "R_gas": (8.314, _d(2, 1, -2, K=-1, mol=-1)),
    "sigma": (5.670e-8, _d(0, 1, -3, K=-4)),
    "b_wien": (2.898e-3, _d(1, K=1)),
    "E_hydrogen": (2.179e-18, ENERGY),
}

# Kinds whose smallest size is only a guard against absurdly tiny values: exactly zero is also fine,
# as a starting position or time.
ZERO_OK = {"length", "everyday_distance", "time"}

# Plausible sizes in SI units for A level questions: kind: (dimension, smallest, largest).
# General physics knowledge, deliberately not tied to one topic of one course.
KINDS = {
    "pure_number": (NONE, -1e12, 1e12),
    "angle": (NONE, 0, 100),
    "diffraction_angle": (NONE, math.radians(0.5), math.radians(85)),
    "percentage": (NONE, 0, 10),
    "length": (LENGTH, 1e-15, 1e13),
    "everyday_distance": (LENGTH, 1e-3, 1e4),
    "visible_wavelength": (LENGTH, 3.8e-7, 7.5e-7),
    "infrared_wavelength": (LENGTH, 7.5e-7, 1e-3),
    "ultraviolet_wavelength": (LENGTH, 1e-8, 3.8e-7),
    "microwave_wavelength": (LENGTH, 5e-3, 0.3),
    "sound_wavelength": (LENGTH, 1.7e-2, 17),
    "slit_separation": (LENGTH, 5e-7, 5e-3),
    "microwave_slit_separation": (LENGTH, 1e-2, 0.5),
    "slit_to_screen_distance": (LENGTH, 0.2, 20),
    "fringe_spacing": (LENGTH, 5e-5, 0.1),
    "string_length": (LENGTH, 0.05, 10),
    "air_column_length": (LENGTH, 0.02, 3),
    "end_correction": (LENGTH, 0, 5e-2),
    "wave_amplitude": (LENGTH, 1e-9, 5),
    "grating_line_density": (_d(m=-1), 5e4, 2e6),
    "time": (TIME, 1e-12, 1e10),
    "cosmic_time": (TIME, 1e13, 1e18),
    "cosmic_distance": (LENGTH, 1e11, 1e27),
    "hubble_constant": (FREQUENCY, 1e-18, 5e-18),
    "photon_rate": (FREQUENCY, 1e6, 1e30),
    "cosmic_density": (DENSITY, 1e-30, 1e-20),
    "stellar_luminosity": (POWER, 1e23, 1e32),
    "stellar_radius": (LENGTH, 1e5, 1e13),
    "stellar_temperature": (TEMPERATURE, 2e3, 1e5),
    "peak_wavelength": (LENGTH, 1e-8, 1e-3),
    "star_mass": (MASS, 1e29, 1e32),
    "mass": (MASS, 1e-31, 1e31),
    "speed": (SPEED, -3e8, 3e8),
    "speed_of_sound_in_air": (SPEED, 320, 360),
    "speed_of_light_in_vacuum": (SPEED, 2.99e8, 3.0e8),
    "wave_speed_on_string": (SPEED, 5, 1000),
    "acceleration": (ACCELERATION, -1e4, 1e4),
    "frequency": (FREQUENCY, 1e-6, 1e22),
    "audible_frequency": (FREQUENCY, 20, 2e4),
    "microwave_frequency": (FREQUENCY, 1e9, 3e11),
    "visible_light_frequency": (FREQUENCY, 4e14, 7.9e14),
    "force": (FORCE, 1e-20, 1e23),
    "energy": (ENERGY, 1e-23, 1e20),
    "power": (POWER, 1e-9, 1e12),
    "pressure": (PRESSURE, 1e-3, 1e12),
    "density": (DENSITY, 5e-2, 2.5e4),
    "momentum": (MOMENTUM, 1e-27, 1e10),
    "charge": (CHARGE, 1e-19, 1e4),
    "current": (CURRENT, 1e-9, 1e4),
    "voltage": (VOLTAGE, 1e-6, 1e7),
    "resistance": (RESISTANCE, 1e-3, 1e9),
    "capacitance": (CAPACITANCE, 1e-13, 10),
    "resistivity": (RESISTIVITY, 1e-9, 1e17),
    "magnetic_flux_density": (FLUX_DENSITY, 1e-7, 50),
    "magnetic_flux": (FLUX, 1e-9, 1e3),
    "electric_field_strength": (FIELD, 1e-3, 1e9),
    "spring_constant": (SPRING, 1e-1, 1e7),
    "intensity": (INTENSITY, 1e-12, 1e8),
    "temperature": (TEMPERATURE, 1, 1e8),
    "amount_of_substance": (AMOUNT, 1e-6, 1e5),
    "area": (AREA, 1e-12, 1e8),
    "volume": (VOLUME, 1e-9, 1e6),
    "heat_capacity": (HEAT_CAPACITY, 1e-1, 1e7),
    "specific_heat_capacity": (SPECIFIC_HEAT, 100, 2e4),
    "specific_latent_heat": (LATENT, 1e3, 1e7),
}
