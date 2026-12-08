//! Read-only access to the ALAS embedded Selig corpus and reviewed usage metadata.
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::collections::BTreeMap;
use std::fs;
use std::path::Path;

pub struct Catalog {
    pub profiles: BTreeMap<String, Value>,
    pub sha256: String,
}

const METADATA: &str = include_str!("../data/airfoil_usage.json");
const SOURCE_URL: &str = "https://m-selig.web.engr.illinois.edu/ads/coord_database.html";

impl Catalog {
    pub fn load(path: &Path) -> Result<Self, String> {
        load(path)
    }
}

pub fn load(path: &Path) -> Result<Catalog, String> {
    let bytes = fs::read(path).map_err(|e| format!("No se puede leer {}: {e}", path.display()))?;
    let sha256 = format!("{:x}", Sha256::digest(&bytes));
    let metadata: Value = serde_json::from_str(METADATA.trim_start_matches('\u{feff}'))
        .map_err(|e| format!("Metadatos de perfiles inválidos: {e}"))?;
    let metadata = metadata.get("profiles").unwrap_or(&metadata);
    let mut profiles = BTreeMap::new();
    let content = String::from_utf8_lossy(&bytes);
    let mut name = String::new();
    let mut lines: Vec<String> = Vec::new();
    let mut finish = |name: &str, lines: &[String]| {
        if name.is_empty() {
            return;
        }
        let profile = parse_profile(name, lines, metadata);
        profiles.insert(name.to_lowercase(), profile);
    };
    for line in content.lines() {
        if let Some(next) = line.strip_prefix('@') {
            finish(&name, &lines);
            name = next.trim().to_owned();
            lines.clear();
        } else if !name.is_empty() {
            lines.push(line.to_owned());
        }
    }
    finish(&name, &lines);
    if profiles.is_empty() {
        return Err("El catálogo no contiene bloques @perfil de ALAS".into());
    }
    Ok(Catalog { profiles, sha256 })
}

fn parse_profile(name: &str, lines: &[String], metadata: &Value) -> Value {
    let title = lines
        .first()
        .map(|s| s.trim())
        .filter(|s| !s.is_empty())
        .unwrap_or(name);
    let mut coords = Vec::<(f64, f64)>::new();
    let mut malformed = false;
    for line in lines.iter().skip(1) {
        let tokens: Vec<_> = line.split_whitespace().collect();
        if tokens.len() < 2 || line.trim_start().starts_with('#') {
            continue;
        }
        if let (Ok(x), Ok(y)) = (tokens[0].parse::<f64>(), tokens[1].parse::<f64>()) {
            // Lednicer's initial upper/lower point counts are not coordinates.
            if coords.is_empty() && x > 10.0 && y > 10.0 && x.fract() == 0.0 && y.fract() == 0.0 {
                continue;
            }
            if !x.is_finite() || !y.is_finite() {
                malformed = true;
                continue;
            }
            coords.push((x, y));
        }
    }
    let (thickness, camber, mut valid, mut reason) = geometric_metrics(&coords);
    if malformed {
        valid = false;
        reason = "Coordenadas no finitas".into();
    }
    let meta = metadata
        .get(name.to_lowercase())
        .cloned()
        .unwrap_or_else(|| json!({}));
    let mut uses: Vec<String> = meta
        .get("intended_uses")
        .or_else(|| meta.get("uses"))
        .and_then(Value::as_array)
        .map(|v| {
            v.iter()
                .filter_map(Value::as_str)
                .map(str::to_owned)
                .collect()
        })
        .unwrap_or_default();
    let lower = title.to_lowercase();
    for (word, label) in [
        ("helicopter", "rotor"),
        ("rotor", "rotor"),
        ("propeller", "propeller"),
        ("wind turbine", "wind_turbine"),
    ] {
        if lower.contains(word) && !uses.iter().any(|u| u == label) {
            uses.push(label.into());
        }
    }
    let mut result = json!({
        "name":name,"title":title,"coordinates":coords.iter().map(|(x,y)|json!([x,y])).collect::<Vec<_>>(),
        "thickness_ratio":thickness,"camber_ratio":camber,"geometry_valid":valid,"geometry_reason":reason,
        "intended_uses":uses,"uses":uses,
        "provenance":meta.get("provenance").cloned().unwrap_or_else(|| json!(format!("ALAS embedded UIUC/Selig corpus: {title}"))),
        "provenance_url":meta.get("provenance_url").cloned().unwrap_or_else(||json!(SOURCE_URL)),
        "applicability_reviewed":meta.get("applicability_reviewed").and_then(Value::as_bool).unwrap_or(false),
        "usage_metadata":meta,"coordinate_source":"ALAS Selig corpus (read-only)","coordinate_count":coords.len()
    });
    if let Some(fields) = meta.as_object() {
        for (key, value) in fields {
            if result.get(key).is_none() {
                result[key] = value.clone();
            }
        }
    }
    result
}

/// Curvatura máxima de la línea media, en fracción de cuerda, de un perfil simétrico.
const SYMMETRIC_CAMBER: f64 = 5e-4;

/// Supercríticos o transónicos sin choque del catálogo cuyo título no lo indica.
const SUPERCRITICAL_IDS: &[&str] = &["rae2822", "cast102", "dfvlrr4", "k1", "k2", "k3", "nlr7301"];

/// Familias con las que se acota la selección. No prueban la idoneidad del perfil.
pub fn families(id: &str, meta: &Value) -> Vec<&'static str> {
    let title = meta["title"].as_str().unwrap_or("").to_lowercase();
    let mut out = vec![];
    if title.contains("supercritical")
        || title.contains("sc(2)-")
        || SUPERCRITICAL_IDS.contains(&id)
    {
        out.push("supercritical");
    }
    if meta["camber_ratio"]
        .as_f64()
        .is_some_and(|c| c < SYMMETRIC_CAMBER)
    {
        out.push("symmetric");
    }
    out
}

fn sorted_surface(points: &[(f64, f64)]) -> Vec<(f64, f64)> {
    let mut points = points.to_vec();
    points.sort_by(|a, b| a.0.total_cmp(&b.0));
    let mut out: Vec<(f64, f64)> = Vec::new();
    let mut counts: Vec<usize> = Vec::new();
    for (x, y) in points {
        if let Some(last) = out.last_mut().filter(|p| (p.0 - x).abs() < 1e-9) {
            let n = counts.last_mut().expect("parallel surface counts");
            last.1 = (last.1 * *n as f64 + y) / (*n + 1) as f64;
            *n += 1;
        } else {
            out.push((x, y));
            counts.push(1);
        }
    }
    out
}

fn interpolate(points: &[(f64, f64)], x: f64) -> f64 {
    if x <= points[0].0 {
        return points[0].1;
    }
    for pair in points.windows(2) {
        if x <= pair[1].0 {
            return pair[0].1 + (pair[1].1 - pair[0].1) * (x - pair[0].0) / (pair[1].0 - pair[0].0);
        }
    }
    points[points.len() - 1].1
}

/// Chord-normalized geometric screen. It does not infer operating suitability.
pub fn geometric_metrics(raw: &[(f64, f64)]) -> (Option<f64>, Option<f64>, bool, String) {
    let fail = |s: &str| (None, None, false, s.to_owned());
    if raw.len() < 12 {
        return fail("Menos de 12 puntos válidos");
    }
    if raw
        .iter()
        .any(|(x, y)| !x.is_finite() || !y.is_finite() || x.abs() > 2.0 || y.abs() > 1.0)
    {
        return fail("Geometría no normalizada o multielemento: revisar");
    }
    let (le, _) = raw
        .iter()
        .enumerate()
        .min_by(|a, b| a.1 .0.total_cmp(&b.1 .0))
        .expect("nonempty coordinates");
    let lo = raw[le].0;
    let hi = raw.iter().map(|p| p.0).fold(f64::NEG_INFINITY, f64::max);
    let chord = hi - lo;
    if !(0.9..=1.1).contains(&chord) {
        return fail("Cuerda de coordenadas no unitaria");
    }
    let jumps: Vec<usize> = (1..raw.len())
        .filter(|i| raw[i - 1].0 - raw[*i].0 > 0.4 * chord)
        .collect();
    let (a, b) = if le >= 2 && le + 2 < raw.len() {
        (&raw[..=le], &raw[le..])
    } else if jumps.len() == 1 {
        (&raw[..jumps[0]], &raw[jumps[0]..])
    } else {
        return fail("No se pueden separar extradós e intradós");
    };
    for surface in [a, b] {
        let mut signs = 0;
        let mut previous = 0;
        for pair in surface.windows(2) {
            let dx = pair[1].0 - pair[0].0;
            if dx.abs() > 0.01 * chord {
                let sign = if dx > 0.0 { 1 } else { -1 };
                if previous != 0 && sign != previous {
                    signs += 1;
                }
                previous = sign;
            }
        }
        if signs > 0 {
            return fail("Contorno no monótono o multielemento");
        }
    }
    let a = sorted_surface(a);
    let b = sorted_surface(b);
    if a.len() < 4
        || b.len() < 4
        || a[0].0.max(b[0].0) > lo + 0.03 * chord
        || a[a.len() - 1].0.min(b[b.len() - 1].0) < hi - 0.05 * chord
    {
        return fail("Superficies incompletas");
    }
    let le_y = (interpolate(&a, lo) + interpolate(&b, lo)) / 2.0;
    let te_y = (interpolate(&a, hi) + interpolate(&b, hi)) / 2.0;
    let mut thickness: f64 = 0.0;
    let mut camber: f64 = 0.0;
    let mut minimum: f64 = f64::INFINITY;
    let mut maximum: f64 = f64::NEG_INFINITY;
    for i in 0..=300 {
        let fraction = i as f64 / 300.0;
        let x = lo + fraction * chord;
        let u = interpolate(&a, x);
        let l = interpolate(&b, x);
        let delta = (u - l) / chord;
        thickness = thickness.max(delta.abs());
        camber = camber.max(((u + l) / 2.0 - le_y - (te_y - le_y) * fraction).abs() / chord);
        if (5..=295).contains(&i) {
            minimum = minimum.min(delta);
            maximum = maximum.max(delta);
        }
    }
    if minimum < -0.002 && maximum > 0.002 {
        return fail("Contorno cruzado o multielemento");
    }
    let valid = thickness > 0.005 && thickness < 0.5;
    (
        Some(thickness),
        Some(camber),
        valid,
        if valid {
            String::new()
        } else {
            "Espesor no válido".into()
        },
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn symmetric_contour_has_expected_metrics() {
        let mut p = Vec::new();
        for i in (0..=20).rev() {
            let x = i as f64 / 20.0;
            p.push((x, 0.06 * (std::f64::consts::PI * x).sin()));
        }
        for i in 1..=20 {
            let x = i as f64 / 20.0;
            p.push((x, -0.06 * (std::f64::consts::PI * x).sin()));
        }
        let (t, c, valid, reason) = geometric_metrics(&p);
        assert!(valid, "{reason}");
        assert!((t.unwrap() - 0.12).abs() < 1e-10);
        assert!(c.unwrap() < 1e-10);
    }
    #[test]
    fn families_from_title_list_and_camber() {
        let m = |title: &str, camber: f64| json!({"title":title,"camber_ratio":camber});
        assert_eq!(
            families("sc20012", &m("NASA SC(2)-0012 AIRFOIL", 1e-6)),
            ["supercritical", "symmetric"]
        );
        assert_eq!(
            families("rae2822", &m("RAE 2822 AIRFOIL", 0.013)),
            ["supercritical"]
        );
        assert_eq!(
            families("n0012", &m("NACA 0012 AIRFOILS", 0.0)),
            ["symmetric"]
        );
        assert!(families("naca2412", &m("NACA 2412", 0.02)).is_empty());
        assert!(families("x", &json!({"title":"X","camber_ratio":null})).is_empty());
    }
    #[test]
    fn rejects_nonfinite_and_multielement() {
        let p = vec![(0.0, f64::NAN); 20];
        assert!(!geometric_metrics(&p).2);
        let p = vec![(3.0, 0.0); 20];
        assert!(!geometric_metrics(&p).2);
    }
}
