# Unit libraries for Python

Use one of these at the boundary of a project, where data comes in and results
go out. Inside tight numerical loops, plain floats in one agreed system are
usually faster and clearer. Check the library's documentation for the installed
version; the snippets below show the basic shape only.

## pint

A general-purpose units library, common in chemistry, engineering and lab code.

```python
import pint
ureg = pint.UnitRegistry()
delay = 250 * ureg.millisecond
rate = 0.3 / ureg.second
print((rate * delay).to("dimensionless"))   # 0.075
(3 * ureg.meter + 2 * ureg.second)          # raises DimensionalityError
```

Keep one registry for the whole program; quantities from two registries cannot
be combined. Offset units such as degrees Celsius need care: pint refuses
ambiguous arithmetic like adding two Celsius temperatures, which is what you want.

## astropy.units

The standard in astronomy, and integrated with astropy's constants, tables
and coordinates.

```python
import astropy.units as u
from astropy import constants as const
d = 1 * u.au
t = (d / const.c).to(u.min)     # about 8.3 minutes
angle = 30 * u.deg
import numpy as np
np.sin(angle)                    # converts degrees to radians correctly
```

Equivalencies handle conversions that need physics, such as wavelength to
frequency: `(500 * u.nm).to(u.THz, equivalencies=u.spectral())`.

## unyt

Used by yt and some simulation codes. Its arrays subclass NumPy arrays, so
existing NumPy code usually keeps working.

## Without a library

- Choose one internal system (SI unless the field has a strong convention).
- Convert at input and output only, in functions named for what they convert (`ms_to_s`).
- Suffix every variable that is not in the internal system (`delay_ms`).
- Keep conversion constants in one module, with names and sources.
