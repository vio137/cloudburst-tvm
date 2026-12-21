"""Convective indices from a radiosonde profile.

Input is a list of levels ordered from the surface upward, each a dict with
p (hPa), z (m), t (C), td (C). All formulas are named in the docstrings so the
README can point at the source for each one.

Conventions: pressures in hPa, temperatures in C on input and K internally,
heights in m, wind in m/s, angles in degrees.
"""
import math

RD = 287.04        # J kg-1 K-1, dry air
RV = 461.5         # J kg-1 K-1, water vapour
CPD = 1005.7       # J kg-1 K-1
LV = 2.501e6       # J kg-1, latent heat of vaporisation at 0 C
G = 9.81
EPS = RD / RV      # 0.622
KAPPA = RD / CPD   # 0.2854


def esat(t_c):
    """Saturation vapour pressure (hPa). Bolton (1980) eq. 10."""
    return 6.112 * math.exp(17.67 * t_c / (t_c + 243.5))


def mixing_ratio(p, td_c):
    """Saturation mixing ratio at dewpoint (g/kg)."""
    e = esat(td_c)
    return 622.0 * e / max(p - e, 1e-6)


def rh_from_td(t_c, td_c):
    return 100.0 * esat(td_c) / esat(t_c)


def td_from_rh(t_c, rh):
    e = esat(t_c) * max(rh, 0.1) / 100.0
    ln = math.log(max(e, 1e-6) / 6.112)
    return 243.5 * ln / (17.67 - ln)


def theta(t_c, p):
    return (t_c + 273.15) * (1000.0 / p) ** KAPPA


def lcl_temp(t_c, td_c):
    """Temperature of the LCL (C). Bolton (1980) eq. 15."""
    tk, tdk = t_c + 273.15, td_c + 273.15
    return 1.0 / (1.0 / (tdk - 56.0) + math.log(tk / tdk) / 800.0) + 56.0 - 273.15


def lcl_pressure(t_c, p, t_lcl_c):
    """Pressure at the LCL from the dry adiabat: p_lcl = p (T_lcl/T)^(1/kappa)."""
    return p * ((t_lcl_c + 273.15) / (t_c + 273.15)) ** (1.0 / KAPPA)


def moist_lapse(t_k, p):
    """dT/dp along a pseudoadiabat (K hPa-1). Standard form of the moist lapse rate."""
    rs = 622.0 * esat(t_k - 273.15) / max(p - esat(t_k - 273.15), 1e-6) / 1000.0
    num = RD * t_k + LV * rs
    den = p * (CPD + LV * LV * rs * EPS / (RD * t_k * t_k))
    return num / den


def parcel_profile(p_start, t_start, td_start, p_levels, n_steps=120):
    """Temperature (C) of a lifted parcel at each pressure in p_levels (descending p)."""
    t_lcl = lcl_temp(t_start, td_start)
    p_lcl = lcl_pressure(t_start, p_start, t_lcl)
    p_lcl = min(max(p_lcl, min(p_levels)), p_start)
    out = {}
    # dry adiabatic below the LCL
    for p in p_levels:
        if p >= p_lcl:
            out[p] = (t_start + 273.15) * (p / p_start) ** KAPPA - 273.15
    # pseudoadiabat above the LCL, integrated in log pressure
    above = [p for p in p_levels if p < p_lcl]
    if above:
        lo, hi = min(above), p_lcl
        steps = max(20, n_steps)
        dp = (math.log(hi) - math.log(lo)) / steps
        t_k, p = t_lcl + 273.15, hi
        cache = {hi: t_k}
        for i in range(steps):
            p_next = math.exp(math.log(p) - dp)
            t_k = t_k + moist_lapse(t_k, p) * (p_next - p)
            p = p_next
            cache[p] = t_k
        keys = sorted(cache)          # ascending pressure: top of layer first
        for pb in above:
            if pb >= keys[-1]:
                out[pb] = cache[keys[-1]] - 273.15
                continue
            if pb <= keys[0]:
                out[pb] = cache[keys[0]] - 273.15
                continue
            for a, b in zip(keys, keys[1:]):
                if a <= pb <= b:
                    w = (math.log(pb) - math.log(a)) / (math.log(b) - math.log(a))
                    out[pb] = (cache[a] * (1 - w) + cache[b] * w) - 273.15
                    break
    return out, t_lcl, p_lcl


def cape_cin(levels, parcel_t, p_start, p_lcl=None, r0=None):
    """CAPE and CIN (J/kg) by integrating buoyancy in log pressure.

    CAPE = Rd * integral of (Tv_parcel - Tv_env) d(ln p), over layers where the
    parcel is warmer; CIN is the same integral where it is colder, below the LFC.
    """
    prof = [l for l in levels if l['p'] <= p_start]
    prof = sorted(prof, key=lambda l: -l['p'])
    cape = cin = 0.0
    lfc = el = None
    pos_layers = []
    seen_positive = False
    for a, b in zip(prof, prof[1:]):
        if a['p'] not in parcel_t or b['p'] not in parcel_t:
            continue
        if a.get('tv') is None or b.get('tv') is None:
            continue
        tpa = parcel_t[a['p']] + 273.15
        tpb = parcel_t[b['p']] + 273.15
        # parcel virtual temperature: constant mixing ratio below the LCL,
        # saturation mixing ratio above it
        def parcel_r(p, tk):
            if p_lcl is not None and p >= p_lcl and r0 is not None:
                return r0
            e = esat(tk - 273.15)
            return 622.0 * e / max(p - e, 1e-6) / 1000.0
        rpa = parcel_r(a['p'], tpa)
        rpb = parcel_r(b['p'], tpb)
        tvp_a = tpa * (1 + 0.61 * rpa)
        tvp_b = tpb * (1 + 0.61 * rpb)
        buoy_a = tvp_a - a['tv']
        buoy_b = tvp_b - b['tv']
        dlnp = math.log(a['p'] / b['p'])
        contrib = RD * 0.5 * (buoy_a + buoy_b) * dlnp
        if contrib > 0:
            seen_positive = True
            pos_layers.append((a['p'], b['p'], contrib))
            cape += contrib
        elif not seen_positive:
            # inhibition is only counted below the level of free convection
            cin += contrib
    if pos_layers:
        lfc = pos_layers[0][0]
        el = pos_layers[-1][1]
    return cape, cin, lfc, el


def parcel_at(parcel, p_target):
    """Parcel temperature (C) at a pressure, interpolated in log p from the parcel profile."""
    if p_target in parcel:
        return parcel[p_target]
    keys = sorted(parcel)
    if p_target > keys[-1] or p_target < keys[0]:
        return None
    for a, b in zip(keys, keys[1:]):
        if b <= p_target <= a:
            w = (math.log(p_target) - math.log(b)) / (math.log(a) - math.log(b))
            return parcel[b] + w * (parcel[a] - parcel[b])
    return None


def height_at_p(levels, p_target):
    """Interpolate height (m) at a pressure, using the observed heights."""
    pts = [l for l in levels if l.get('z') is not None]
    if len(pts) < 2:
        return None
    pts.sort(key=lambda l: -l['p'])
    if p_target >= pts[0]['p']:
        return pts[0]['z']
    if p_target <= pts[-1]['p']:
        return pts[-1]['z']
    for a, b in zip(pts, pts[1:]):
        if b['p'] <= p_target <= a['p']:
            w = (math.log(p_target) - math.log(b['p'])) / (math.log(a['p']) - math.log(b['p']))
            return b['z'] + w * (a['z'] - b['z'])
    return None


def value_at_p(levels, p_target, key):
    """Interpolate any level variable at a pressure, linear in log p."""
    pts = [l for l in levels if l.get(key) is not None]
    if not pts:
        return None
    pts.sort(key=lambda l: -l['p'])
    if p_target >= pts[0]['p']:
        return pts[0][key]
    if p_target <= pts[-1]['p']:
        return pts[-1][key]
    for a, b in zip(pts, pts[1:]):
        if b['p'] <= p_target <= a['p']:
            w = (math.log(p_target) - math.log(b['p'])) / (math.log(a['p']) - math.log(b['p']))
            return b[key] + w * (a[key] - b[key])
    return None


def wind_at(levels, p_target):
    """Wind vector (u, v) in m/s interpolated to a pressure level."""
    pts = [l for l in levels if l.get('wdir') is not None and l.get('wspd') is not None]
    if len(pts) < 2:
        return None
    pts.sort(key=lambda l: -l['p'])
    u = value_at_p(pts, p_target, 'u')
    v = value_at_p(pts, p_target, 'v')
    return (u, v) if u is not None and v is not None else None


def p_at_height(levels, z_target):
    """Pressure (hPa) at a height, interpolated between observed levels."""
    pts = [l for l in levels if l.get('z') is not None]
    if len(pts) < 2:
        return None
    pts.sort(key=lambda l: l['z'])
    if z_target <= pts[0]['z']:
        return pts[0]['p']
    if z_target >= pts[-1]['z']:
        return None
    for a, b in zip(pts, pts[1:]):
        if a['z'] <= z_target <= b['z']:
            w = (z_target - a['z']) / (b['z'] - a['z'])
            return a['p'] + w * (b['p'] - a['p'])
    return None


def shear(levels, p_bottom, p_top):
    """Bulk shear (m/s) between two pressure levels."""
    a = wind_at(levels, p_bottom)
    b = wind_at(levels, p_top)
    if a is None or b is None:
        return None
    return math.hypot(b[0] - a[0], b[1] - a[1])


def indices(levels_raw):
    """All indices for one sounding. Returns a dict (values may be None)."""
    levels = []
    for l in levels_raw:
        if l.get('p') is None:
            continue
        l = dict(l)
        l['p'] = float(l['p'])
        if l.get('t') is not None:
            l['t'] = float(l['t'])
        if l.get('td') is None and l.get('rh') is not None and l.get('t') is not None:
            l['td'] = td_from_rh(l['t'], l['rh'])
        if l.get('td') is not None:
            l['td'] = float(l['td'])
        if l.get('wdir') is not None and l.get('wspd') is not None:
            rad = math.radians(float(l['wdir']))
            l['u'] = -float(l['wspd']) * math.sin(rad)
            l['v'] = -float(l['wspd']) * math.cos(rad)
        levels.append(l)
    levels.sort(key=lambda l: -l['p'])
    # de-duplicate pressures, keep the first
    seen, dedup = set(), []
    for l in levels:
        if l['p'] in seen:
            continue
        seen.add(l['p'])
        dedup.append(l)
    levels = dedup
    if len(levels) < 5:
        return None
    # virtual temperature of the environment
    for l in levels:
        if l.get('t') is None:
            l['tv'] = None
            continue
        r = mixing_ratio(l['p'], l['td']) / 1000.0 if l.get('td') is not None else 0.0
        l['tv'] = (l['t'] + 273.15) * (1 + 0.61 * r)

    sfc = levels[0]
    out = {'n_levels': len(levels), 'p_sfc': sfc['p'], 't_sfc': sfc.get('t'), 'td_sfc': sfc.get('td')}
    if sfc.get('t') is None or sfc.get('td') is None:
        return None
    p_levels = [l['p'] for l in levels if l['p'] <= sfc['p']]

    # --- surface-based parcel
    sb, t_lcl, p_lcl = parcel_profile(sfc['p'], sfc['t'], sfc['td'], p_levels)
    r0_sb = mixing_ratio(sfc['p'], sfc['td']) / 1000.0
    out['cape_sb'], out['cin_sb'], out['lfc_p'], out['el_p'] = cape_cin(levels, sb, sfc['p'], p_lcl, r0_sb)
    out['lcl_p'] = p_lcl
    out['lcl_t'] = t_lcl
    out['lcl_z'] = height_at_p(levels, p_lcl)

    # --- mixed-layer parcel over the lowest 100 hPa (pressure weighted mean T and Td)
    low = [l for l in levels if l['p'] >= sfc['p'] - 100 and l.get('t') is not None and l.get('td') is not None]
    if low:
        wt = sum(l['p'] for l in low)
        ml_t = sum(l['t'] * l['p'] for l in low) / wt
        ml_td = sum(l['td'] * l['p'] for l in low) / wt
        ml, _, ml_lcl = parcel_profile(sfc['p'], ml_t, ml_td, p_levels)
        r0_ml = mixing_ratio(sfc['p'], ml_td) / 1000.0
        out['cape_ml'], out['cin_ml'], _, _ = cape_cin(levels, ml, sfc['p'], ml_lcl, r0_ml)
        out['ml_t'] = ml_t
        out['ml_td'] = ml_td

    # --- most unstable parcel in the lowest 300 hPa
    cands = [l for l in levels if l['p'] >= sfc['p'] - 300 and l.get('t') is not None and l.get('td') is not None]
    best = (-1e9, -1e9, None)
    for l in cands[:12]:
        pr, _, pr_lcl = parcel_profile(l['p'], l['t'], l['td'], [p for p in p_levels if p <= l['p']])
        c, ci, _, _ = cape_cin(levels, pr, l['p'], pr_lcl, mixing_ratio(l['p'], l['td']) / 1000.0)
        if c > best[0]:
            best = (c, ci, l['p'])
    if best[2] is not None:
        out['cape_mu'], out['cin_mu'], out['mu_p'] = best

    # --- lifted index and parcel temperature at 500 hPa
    t500 = value_at_p(levels, 500, 't')
    t500_parcel = parcel_at(sb, 500)
    if t500 is not None and t500_parcel is not None:
        out['lifted_index'] = t500 - t500_parcel
        out['t500'] = t500
    out['t500_parcel'] = t500_parcel

    # --- classic composite indices
    t850, td850 = value_at_p(levels, 850, 't'), value_at_p(levels, 850, 'td')
    t700, td700 = value_at_p(levels, 700, 't'), value_at_p(levels, 700, 'td')
    d850, d700 = value_at_p(levels, 850, 'wdir'), value_at_p(levels, 700, 'wdir')
    s850, s700, s500 = (value_at_p(levels, 850, 'wspd'), value_at_p(levels, 700, 'wspd'),
                        value_at_p(levels, 500, 'wspd'))
    out['t850'], out['td850'], out['t700'], out['td700'] = t850, td850, t700, td700
    if None not in (t850, td850, t500, t700, td700):
        out['k_index'] = (t850 - t500) + td850 - (t700 - td700)
        out['total_totals'] = t850 + td850 - 2 * t500
        out['cross_totals'] = (td850 - t500)
        out['vertical_totals'] = t850 - t500
    if out.get('total_totals') is not None and None not in (d850, d700, s850, s700):
        tt = out['total_totals']
        sweat = 12 * max(td850, 0) + 20 * max(tt - 49, 0)
        sweat += 2 * min(s850, 40) + min(s700, 40)
        if 130 <= d850 <= 250 and 210 <= d700 <= 310:
            sweat += 125 * (math.sin(math.radians(d700 - d850)) + 0.2)
        out['sweat'] = sweat
    # Showalter index: 850 hPa parcel lifted to 500
    if None not in (t850, td850, t500):
        pr, _, _ = parcel_profile(850, t850, td850, [850, 700, 600, 500])
        pt500 = parcel_at(pr, 500)
        if pt500 is not None:
            out['showalter'] = t500 - pt500

    # --- precipitable water
    # summed over the layers that carry humidity. A profile whose humidity stops at
    # 300 hPa (NCEP R1 only reports it up to there) still gets a PW for the column
    # below that level rather than losing the feature entirely; `pw_top` records the
    # highest level that contributed so the value is never mistaken for a full column.
    pw = 0.0
    contributed = False
    pw_top = None
    for a, b in zip(levels, levels[1:]):
        if a.get('td') is None or b.get('td') is None:
            continue
        ra = mixing_ratio(a['p'], a['td']) / 1000.0
        rb = mixing_ratio(b['p'], b['td']) / 1000.0
        pw += 0.5 * (ra + rb) * (a['p'] - b['p']) * 100.0 / G
        contributed = True
        pw_top = b['p']
    out['precipitable_water'] = pw if contributed else None
    out['pw_top_pressure'] = pw_top

    # --- lapse rates
    def lapse(p1, p2):
        t1, t2 = value_at_p(levels, p1, 't'), value_at_p(levels, p2, 't')
        z1, z2 = height_at_p(levels, p1), height_at_p(levels, p2)
        if None in (t1, t2, z1, z2) or abs(z2 - z1) < 1:
            return None
        return (t1 - t2) / (z2 - z1) * 1000.0
    out['lapse_850_500'] = lapse(850, 500)
    out['lapse_700_500'] = lapse(700, 500)
    out['lapse_sfc_700'] = lapse(sfc['p'], 700)
    out['lapse_sfc_500'] = lapse(sfc['p'], 500)

    # --- shear
    z_sfc = height_at_p(levels, sfc['p'])
    out['shear_0_6km'] = out['shear_0_3km'] = out['shear_0_1km'] = None
    if z_sfc is not None:
        for km, key in ((6, 'shear_0_6km'), (3, 'shear_0_3km'), (1, 'shear_0_1km')):
            p_top = p_at_height(levels, z_sfc + 1000 * km)
            if p_top is not None:
                out[key] = shear(levels, sfc['p'], p_top)

    # --- freezing level
    z0 = height_at_p(levels, sfc['p'])
    fz = None
    for a, b in zip(levels, levels[1:]):
        if a.get('t') is None or b.get('t') is None:
            continue
        if a['t'] >= 0 > b['t']:
            w = a['t'] / (a['t'] - b['t'])
            za = a.get('z') if a.get('z') is not None else height_at_p(levels, a['p'])
            zb = b.get('z') if b.get('z') is not None else height_at_p(levels, b['p'])
            if za is not None and zb is not None:
                fz = za + w * (zb - za)
            break
    out['freezing_level'] = fz

    # --- moisture and wind details
    out['rh_sfc'] = rh_from_td(sfc['t'], sfc['td'])
    out['mixr_sfc'] = mixing_ratio(sfc['p'], sfc['td'])
    out['dd_700'] = (t700 - td700) if None not in (t700, td700) else None
    out['dd_500'] = (t500 - value_at_p(levels, 500, 'td')) if t500 is not None else None
    out['dd_850'] = (t850 - td850) if None not in (t850, td850) else None
    out['wind850'] = s850
    out['wind500'] = s500
    out['dir850'] = d850
    out['dir500'] = value_at_p(levels, 500, 'wdir')
    out['pw'] = out['precipitable_water']
    return out
