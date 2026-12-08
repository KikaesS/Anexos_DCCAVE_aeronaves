use serde_json::{json, Value};
use std::{
    env, fs,
    path::{Path, PathBuf},
};

pub const PRESETS: &[&str] = &[
    "A320-200",
    "A220-300",
    "B787-9",
    "ATR72-600",
    "A340-300",
    "A380-800",
    "DC-10",
    "E195-E2",
    "C919",
    "B747-400",
    "A400M",
    "AVE",
];

pub fn project_root() -> PathBuf {
    if let Some(p) = env::var_os("AIRFOIL_OPTIMIZER_HOME") {
        return PathBuf::from(p);
    }
    let exe = env::current_exe().unwrap_or_else(|_| PathBuf::from("."));
    let dir = exe.parent().unwrap_or(Path::new("."));
    for parent in dir.ancestors().take(4) {
        if parent.join("Cargo.toml").is_file() {
            return parent.to_owned();
        }
    }
    dir.to_owned()
}

pub fn defaults(root: &Path) -> Value {
    let user = env::var_os("USERPROFILE")
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("C:/Users/<usuario>"));
    let mut installs = Vec::new();
    for parent in [
        root.parent().unwrap_or(root).to_owned(),
        user.join("Desktop/alas"),
    ] {
        if let Ok(entries) = fs::read_dir(parent) {
            for entry in entries.flatten() {
                let path = entry.path();
                if path
                    .file_name()
                    .unwrap_or_default()
                    .to_string_lossy()
                    .starts_with("alas-")
                    && path.join("ALAS.exe").is_file()
                {
                    installs.push(path);
                }
            }
        }
    }
    installs.sort();
    let install = installs
        .pop()
        .unwrap_or_else(|| user.join("Desktop/alas/alas-v1.4.0-windows-x86_64"));
    let mut mses = install.parent().unwrap_or(&install).join("externos/MSES");
    let appdata = env::var_os("LOCALAPPDATA")
        .map(PathBuf::from)
        .unwrap_or_else(|| user.join("AppData/Local"));
    if let Ok(text) = fs::read_to_string(appdata.join("ALAS/tool-preferences.json")) {
        if let Ok(prefs) = serde_json::from_str::<Value>(text.trim_start_matches('\u{feff}')) {
            if let Some(path) = prefs["mses_dir"].as_str() {
                mses = PathBuf::from(path);
            }
        }
    }
    json!({"alas_exe":install.join("ALAS.exe"),"mses_dir":mses,
        "catalog_path":install.join("source/alas/crates/alas-geom/data/selig.txt"),"osmap_path":install.join("assets/mses/osmapDP.dat"),
        "preset":"A320-200","section":"all","mach":0.78,"altitude_m":11278.0,"alpha_halfwidth_deg":3.0,"alpha_points":13,
        "min_thickness":0.08,"max_thickness":0.20,"max_camber":0.08,"unknown_policy":"provisional",
        "scan_mode":"pilot","pilot_limit":3,"profile_names":"sc20610, sc20410, naca2410","reviewed_allowlist":[],
        "workers":1,"timeout_seconds":600,"min_valid_fraction":0.6,"n_crit":9.0,"aircraft_overlay":{},"aircraft_file":"","resume_case":"",
        "comparison_mode":"target","cl_targets":{"root":0.9,"kink":0.7,"tip":0.3},
        "conditions":[],"section_constraints":{},"ranking_constraints":{},"sensitivity_delta":0.2,
        "adaptive_sweep":{"enabled":false,"max_rounds":2,"expand_factor":1.5,"max_halfwidth_deg":10.0,"step_deg":0.5,"seek_peak":false},
        "refinement":{"enabled":false,"top_n":3,"alpha_step_deg":0.25,"mset_n":200,"n_crit_values":[9.0],"relative_tolerance":0.05},
        "combination":{"enabled":false,"top_n":2,"max_evaluations":9,"cl_tolerance":0.02},
        "shape_optimization":{"enabled":false,"max_evaluations":7,"parameters":{"airfoil_thickness_scale":[0.95,1.05],"airfoil_camber_scale":[0.95,1.05]}},
        "winglet_optimization":{"enabled":false,"max_evaluations":9,"parameters":{"cant_deg":[0.0,15.0],"toe_out_deg":[-1.0,1.0]},"cl_tolerance":0.02},
        "weights":{"cd_at_target":100.0}})
}

pub fn merge(base: &mut Value, overlay: &Value) {
    if let (Some(a), Some(b)) = (base.as_object_mut(), overlay.as_object()) {
        for (key, value) in b {
            if let Some(old) = a.get_mut(key) {
                if old.is_object() && value.is_object() {
                    merge(old, value);
                    continue;
                }
            }
            a.insert(key.clone(), value.clone());
        }
    } else {
        *base = overlay.clone();
    }
}

/// Claves del JSON de diseño de ALAS que no forman parte de la configuración
/// del avión y rompen la fusión como overlay.
const AIRCRAFT_FILE_DROP: &[&str] = &["alas_workspace"];

/// Carga `aircraft_file` (JSON de diseño de ALAS) como base de `aircraft_overlay`.
/// Las claves explícitas de `aircraft_overlay` prevalecen sobre las del fichero.
/// El preset del fichero no se valida contra `PRESETS`.
pub fn apply_aircraft_file(root: &Path, out: &mut Value) -> Result<(), String> {
    let name = match out.get("aircraft_file").and_then(Value::as_str) {
        Some(n) if !n.trim().is_empty() => n.trim().to_owned(),
        _ => return Ok(()),
    };
    let mut path = PathBuf::from(&name);
    if path.is_relative() {
        path = root.join(path);
    }
    let text = fs::read_to_string(&path)
        .map_err(|e| format!("No se puede leer aircraft_file {}: {e}", path.display()))?;
    let mut design: Value = serde_json::from_str(text.trim_start_matches('\u{feff}'))
        .map_err(|e| format!("aircraft_file no es JSON válido: {e}"))?;
    let object = design
        .as_object_mut()
        .ok_or("aircraft_file debe contener un objeto JSON")?;
    for key in AIRCRAFT_FILE_DROP {
        object.remove(*key);
    }
    if let Some(preset) = object.get("preset").and_then(Value::as_str) {
        if !preset.trim().is_empty() {
            out["preset"] = json!(preset);
        } else if let Some(stem) = path.file_stem().and_then(|s| s.to_str()) {
            // Sin preset, el caso toma el nombre del fichero del avión.
            out["case_label"] = json!(stem);
        }
    }
    let explicit = out["aircraft_overlay"].clone();
    merge(&mut design, &explicit);
    out["aircraft_overlay"] = design;
    Ok(())
}

/// Malla de MSET e iteraciones de MSES, enteros: clave, mínimo y máximo.
/// Con 81 nodos el Cd del RAE 2822 se desvía un 8 %; por eso se parte de 101.
const MESH_LIMITS: &[(&str, f64, f64)] = &[
    ("mset_n", MESH_N_MIN, MESH_N_MAX),
    ("max_iterations", 20., 400.),
];
const MESH_N_MIN: f64 = 101.;
const MESH_N_MAX: f64 = 361.;

pub fn validate(root: &Path, input: &Value) -> Result<Value, String> {
    if !input.is_object() {
        return Err("La configuración debe ser un objeto JSON".into());
    }
    let mut out = defaults(root);
    merge(&mut out, input);
    if let Some(weights) = input.get("weights") {
        out["weights"] = weights.clone();
    }
    for group in ["shape_optimization", "winglet_optimization"] {
        if let Some(parameters) = input.get(group).and_then(|v| v.get("parameters")) {
            out[group]["parameters"] = parameters.clone();
        }
    }
    for (key, min, max) in [
        ("mach", 0.02, 0.95),
        ("altitude_m", 0., 20000.),
        ("alpha_halfwidth_deg", 0.5, 20.),
        ("min_thickness", 0.01, 0.5),
        ("max_thickness", 0.01, 0.5),
        ("max_camber", 0., 0.3),
        ("timeout_seconds", 30., 86400.),
        ("n_crit", 1., 15.),
        ("min_valid_fraction", 0.1, 1.),
    ] {
        let v = out[key]
            .as_f64()
            .ok_or_else(|| format!("Valor numérico inválido: {key}"))?;
        if !v.is_finite() || v < min || v > max {
            return Err(format!("{key} debe estar entre {min} y {max}"));
        }
    }
    if out["min_thickness"].as_f64() > out["max_thickness"].as_f64() {
        return Err("El espesor mínimo supera al máximo".into());
    }
    for (key, min, max) in [
        ("alpha_points", 3, 81),
        ("pilot_limit", 1, 1665),
        ("workers", 1, 4),
    ] {
        let v = out[key]
            .as_u64()
            .ok_or_else(|| format!("Entero inválido: {key}"))?;
        if v < min || v > max {
            return Err(format!("{key} fuera de rango"));
        }
    }
    // Sin estas claves, MSES usa la malla del archivo del avión.
    for (key, min, max) in MESH_LIMITS {
        match out.get(*key).cloned() {
            None => {}
            Some(Value::Null) => {
                out.as_object_mut().expect("objeto").remove(*key);
            }
            Some(v) => {
                finite_range(&v, key, *min, *max)?;
                if v.as_u64().is_none() {
                    return Err(format!("{key} debe ser entero"));
                }
            }
        }
    }
    let n = out["alpha_points"].as_u64().unwrap_or(7);
    out["alpha_points"] = json!(if n % 2 == 0 { n + 1 } else { n });
    for (key, allowed) in [
        ("section", vec!["all", "root", "kink", "tip", "wingtip"]),
        ("scan_mode", vec!["pilot", "full"]),
        (
            "unknown_policy",
            vec!["strict", "review", "provisional", "allow"],
        ),
    ] {
        if !allowed.contains(&out[key].as_str().unwrap_or("")) {
            return Err(format!("Valor no admitido: {key}"));
        }
    }
    if !out["aircraft_overlay"].is_object() {
        return Err("La configuración del avión debe ser un objeto JSON".into());
    }
    apply_aircraft_file(root, &mut out)?;
    for key in [
        "alas_exe",
        "mses_dir",
        "catalog_path",
        "osmap_path",
        "preset",
    ] {
        if out[key].as_str().unwrap_or("").is_empty() {
            return Err(format!("Falta {key}"));
        }
    }
    let normalized = crate::scoring::normalized_weights(&out)?;
    out["weights"] = normalized;
    if let Some(weights) = out["weights"].as_object_mut() {
        for value in weights.values_mut() {
            *value = json!(value.as_f64().unwrap_or(0.0) * 100.0);
        }
    }
    validate_studies(&out)?;
    let scoring_check = crate::scoring::rank(&[], &out);
    if scoring_check["ok"] != true {
        return Err(scoring_check["error"]
            .as_str()
            .unwrap_or("Configuración de puntuación no válida")
            .to_owned());
    }
    Ok(out)
}

pub fn capabilities(config: &Value, root: &Path) -> Value {
    let mut checks = serde_json::Map::new();
    for (key, label) in [
        ("alas_exe", "ALAS"),
        ("catalog_path", "Catálogo"),
        ("osmap_path", "osmapDP"),
    ] {
        checks.insert(
            label.into(),
            json!(Path::new(config[key].as_str().unwrap_or("")).is_file()),
        );
    }
    for name in ["mset.exe", "mses.exe", "mplot.exe"] {
        checks.insert(
            name.into(),
            json!(Path::new(config["mses_dir"].as_str().unwrap_or(""))
                .join(name)
                .is_file()),
        );
    }
    let ready = checks.values().all(|v| v == true);
    let mut criteria = crate::scoring::criteria();
    if let Some(rows) = criteria.as_array_mut() {
        for item in rows {
            if item["key"] == "cm_abs_at_target" {
                let exported = crate::engine::supports_trust_option(Path::new(
                    config["alas_exe"].as_str().unwrap_or(""),
                ));
                item["available"] = json!(exported);
                item["availability_note"] = json!(if exported {
                    "Cm seccional leído de polar_diagnostics*.json (ALAS 1.5 o posterior); sin dato en un perfil, el criterio queda sin valor para él."
                } else {
                    "Esta versión de ALAS no exporta Cm seccional en sus polares; el criterio queda sin dato hasta disponer de una salida verificable."
                });
            }
        }
    }
    json!({"engine_available":ready,"checks":checks,"presets":PRESETS,"alas_exe":config["alas_exe"],"catalog_path":config["catalog_path"],"cases_dir":root.join("resultados"),
        "features":{"target_cl":true,"multi_condition":true,"adaptive_sweep":true,"refinement":true,"ranking_constraints":true,"weight_sensitivity":true,"root_tip_combination":true,"shape_optimization":true,"winglet_optimization":true},
        "criteria":criteria,
        "warnings":["MSES calcula secciones 2D en las condiciones locales de ALAS; no una solución viscosa 3D del ala.","El CL máximo muestreado no certifica la pérdida ni el CL máximo del ala."]})
}

fn finite_range(value: &Value, name: &str, min: f64, max: f64) -> Result<(), String> {
    let n = value
        .as_f64()
        .filter(|n| n.is_finite())
        .ok_or_else(|| format!("{name} debe ser numérico"))?;
    if n < min || n > max {
        return Err(format!("{name} fuera de [{min}, {max}]"));
    }
    Ok(())
}
fn validate_studies(out: &Value) -> Result<(), String> {
    if !["sample", "target"].contains(&out["comparison_mode"].as_str().unwrap_or("")) {
        return Err("comparison_mode debe ser sample o target".into());
    }
    for key in ["cl_targets", "section_constraints", "ranking_constraints"] {
        if !out[key].is_object() {
            return Err(format!("{key} debe ser un objeto"));
        }
    }
    for (section, target) in out["cl_targets"].as_object().unwrap() {
        if !["root", "kink", "tip", "wingtip"].contains(&section.as_str()) {
            return Err("Sección de Cl objetivo no admitida".into());
        }
        finite_range(target, "Cl objetivo", -2.0, 4.0)?;
    }
    finite_range(&out["sensitivity_delta"], "sensitivity_delta", 0.01, 1.0)?;
    for (section, limits) in out["section_constraints"].as_object().unwrap() {
        if !["root", "kink", "tip", "wingtip"].contains(&section.as_str()) {
            return Err(format!("Sección no admitida: {section}"));
        }
        if !limits.is_object() {
            return Err("Las restricciones seccionales deben ser objetos".into());
        }
        for (key, lo, hi) in [
            ("min_thickness", 0.01, 0.5),
            ("max_thickness", 0.01, 0.5),
            ("max_camber", 0.0, 0.3),
        ] {
            if let Some(v) = limits.get(key) {
                finite_range(v, key, lo, hi)?;
            }
        }
        if limits["min_thickness"]
            .as_f64()
            .zip(limits["max_thickness"].as_f64())
            .is_some_and(|(a, b)| a > b)
        {
            return Err("Espesores seccionales invertidos".into());
        }
    }
    let conditions = out["conditions"]
        .as_array()
        .ok_or("conditions debe ser una lista")?;
    if conditions.len() > 12 {
        return Err("Máximo doce condiciones por estudio".into());
    }
    let mut ids = std::collections::BTreeSet::new();
    for c in conditions {
        if !c.is_object() {
            return Err("Cada condición debe ser un objeto".into());
        }
        for key in c.as_object().unwrap().keys() {
            if ![
                "id",
                "label",
                "kind",
                "required",
                "weight",
                "mach",
                "altitude_m",
                "alpha_halfwidth_deg",
                "alpha_points",
                "n_crit",
                "cl_targets",
                "timeout_mset_s",
                "timeout_mses_s",
                "max_iterations",
                "mset_n",
                "mset_e",
                "xtr_upper",
                "xtr_lower",
            ]
            .contains(&key.as_str())
            {
                return Err(format!("Campo de condición no admitido: {key}"));
            }
        }
        let id = c["id"]
            .as_str()
            .filter(|s| {
                !s.is_empty()
                    && s.len() <= 40
                    && s.chars()
                        .all(|ch| ch.is_ascii_alphanumeric() || ch == '_' || ch == '-')
            })
            .ok_or("Cada condición necesita un id alfanumérico")?;
        if !ids.insert(id) {
            return Err("Identificadores de condición duplicados".into());
        }
        if !["cruise", "low_speed"].contains(&c["kind"].as_str().unwrap_or("cruise")) {
            return Err("kind debe ser cruise o low_speed".into());
        }
        for (key, lo, hi) in [
            ("mach", 0.02, 0.95),
            ("altitude_m", 0.0, 20000.0),
            ("weight", 0.001, 10000.0),
            ("alpha_halfwidth_deg", 0.5, 20.0),
            ("n_crit", 1.0, 15.0),
        ] {
            if let Some(v) = c.get(key) {
                finite_range(v, key, lo, hi)?;
            }
        }
        if let Some(v) = c.get("alpha_points") {
            if !v.as_u64().is_some_and(|n| (3..=81).contains(&n)) {
                return Err("alpha_points de condición debe estar entre 3 y 81".into());
            }
        }
        if let Some(map) = c.get("cl_targets") {
            for (_, v) in map
                .as_object()
                .ok_or("cl_targets de condición debe ser objeto")?
            {
                finite_range(v, "Cl objetivo de condición", -2.0, 4.0)?;
            }
        }
        if let Some(v) = c.get("required") {
            if !v.is_boolean() {
                return Err("required debe ser booleano".into());
            }
        }
    }
    for key in [
        "adaptive_sweep",
        "refinement",
        "combination",
        "shape_optimization",
        "winglet_optimization",
    ] {
        if !out[key].is_object() || !out[key]["enabled"].is_boolean() {
            return Err(format!("{key} requiere enabled booleano"));
        }
    }
    for (path, lo, hi) in [
        ("/adaptive_sweep/max_rounds", 0., 4.),
        ("/adaptive_sweep/expand_factor", 1.1, 3.),
        ("/adaptive_sweep/max_halfwidth_deg", 0.5, 20.),
        ("/adaptive_sweep/step_deg", 0.1, 1.),
        ("/refinement/top_n", 1., 10.),
        ("/refinement/alpha_step_deg", 0.1, 1.),
        ("/refinement/mset_n", 80., 300.),
        ("/refinement/relative_tolerance", 0.001, 1.),
        ("/combination/top_n", 1., 5.),
        ("/combination/max_evaluations", 1., 30.),
        ("/shape_optimization/max_evaluations", 1., 30.),
        ("/winglet_optimization/max_evaluations", 1., 30.),
    ] {
        finite_range(out.pointer(path).unwrap_or(&Value::Null), path, lo, hi)?;
    }
    for p in [
        "/adaptive_sweep/max_rounds",
        "/refinement/top_n",
        "/refinement/mset_n",
        "/combination/top_n",
        "/combination/max_evaluations",
        "/shape_optimization/max_evaluations",
        "/winglet_optimization/max_evaluations",
    ] {
        if !out.pointer(p).is_some_and(|v| v.as_u64().is_some()) {
            return Err(format!("{p} debe ser entero"));
        }
    }
    let ncrits = out["refinement"]["n_crit_values"]
        .as_array()
        .ok_or("n_crit_values debe ser lista")?;
    if ncrits.is_empty() || ncrits.len() > 3 {
        return Err("Usa entre uno y tres valores de Ncrit".into());
    }
    for n in ncrits {
        finite_range(n, "Ncrit", 1., 15.)?;
    }
    for key in ["combination", "winglet_optimization"] {
        finite_range(&out[key]["cl_tolerance"], "cl_tolerance", 0.0001, 0.2)?;
    }
    for (key, allowed) in [
        (
            "shape_optimization",
            vec![
                ("airfoil_thickness_scale", 0.7, 1.3),
                ("airfoil_camber_scale", 0.5, 1.5),
                ("bump_upper_front", -0.01, 0.01),
                ("bump_upper_rear", -0.01, 0.01),
                ("bump_lower_mid", -0.01, 0.01),
                ("bump_lower_rear", -0.01, 0.01),
            ],
        ),
        (
            "winglet_optimization",
            vec![
                ("height_m", 0.1, 5.),
                ("cant_deg", 0., 90.),
                ("toe_out_deg", -5., 5.),
                ("le_sweep_deg", 0., 60.),
                ("tip_chord_m", 0.05, 2.),
                ("root_chord_m", 0.1, 3.),
                ("blend_radius_m", 0., 2.),
            ],
        ),
    ] {
        let params = out[key]["parameters"]
            .as_object()
            .ok_or("parameters debe ser objeto")?;
        if params.is_empty() || params.len() > 6 {
            return Err("Selecciona entre uno y seis parámetros".into());
        }
        for (name, values) in params {
            let (_, lo, hi) = allowed
                .iter()
                .find(|(n, _, _)| *n == name)
                .ok_or_else(|| format!("Parámetro no permitido: {name}"))?;
            let values = values
                .as_array()
                .filter(|a| !a.is_empty() && a.len() <= 5)
                .ok_or("Cada parámetro necesita de uno a cinco valores")?;
            for v in values {
                finite_range(v, name, *lo, *hi)?;
            }
        }
    }
    Ok(())
}

pub fn profile_names(config: &Value) -> Vec<String> {
    if let Some(a) = config["profile_names"].as_array() {
        a.iter()
            .filter_map(|v| v.as_str().map(str::to_owned))
            .collect()
    } else {
        config["profile_names"]
            .as_str()
            .unwrap_or("")
            .split([',', ';', '\n'])
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .map(str::to_owned)
            .collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn mesh_is_optional_and_bounded() {
        let r = Path::new(".");
        let ok = validate(r, &json!({"mset_n":201,"max_iterations":200})).unwrap();
        assert_eq!(ok["mset_n"], 201);
        assert!(validate(r, &json!({})).unwrap().get("mset_n").is_none());
        let none = validate(r, &json!({"mset_n":null})).unwrap();
        assert!(none.get("mset_n").is_none());
        for bad in [
            json!({"mset_n":10}),
            json!({"mset_n":5000}),
            json!({"mset_n":141.5}),
            json!({"max_iterations":"100"}),
        ] {
            assert!(validate(r, &bad).is_err(), "{bad}");
        }
    }
    #[test]
    fn rejects_zero_weights_and_bad_range() {
        let r = Path::new(".");
        assert!(validate(
            r,
            &json!({"weights":{"efficiency":0,"cd_min":0,"cl_max_sampled":0}})
        )
        .is_err());
        assert!(validate(r, &json!({"min_thickness":0.3,"max_thickness":0.1})).is_err());
    }
    #[test]
    fn normalizes_weights_and_odd_sweep() {
        let v = validate(
            Path::new("."),
            &json!({"weights":{"efficiency":2,"cd_min":1,"cl_max_sampled":1},"alpha_points":4}),
        )
        .unwrap();
        assert_eq!(v["weights"]["efficiency"], 50.);
        assert_eq!(v["alpha_points"], 5);
        assert_eq!(v["weights"]["cd_at_target"], 0.0);
    }
    #[test]
    fn explicit_search_axes_replace_defaults() {
        let v = validate(
            Path::new("."),
            &json!({"winglet_optimization":{"parameters":{"cant_deg":[0,15]}}}),
        )
        .unwrap();
        assert_eq!(
            v["winglet_optimization"]["parameters"]
                .as_object()
                .unwrap()
                .len(),
            1
        );
    }
    #[test]
    fn invalid_scenarios_and_unrecognized_sections_are_rejected() {
        assert!(validate(
            Path::new("."),
            &json!({"conditions":[{"id":"same"},{"id":"same"}]})
        )
        .is_err());
        assert!(validate(
            Path::new("."),
            &json!({"section_constraints":{"unknown":{"min_thickness":0.1}}})
        )
        .is_err());
    }
}

#[cfg(test)]
mod aircraft_file_tests {
    use super::*;

    fn temp(name: &str, body: &str) -> PathBuf {
        let dir = env::temp_dir().join(format!("mk2_test_{}", std::process::id()));
        fs::create_dir_all(&dir).unwrap();
        let p = dir.join(name);
        fs::write(&p, body).unwrap();
        p
    }

    #[test]
    fn aircraft_file_becomes_overlay_without_workspace() {
        let f = temp(
            "a.json",
            "\u{feff}{\"preset\":\"\",\"requirements\":{\"cruise_mach\":0.8},\"alas_workspace\":{\"mode\":\"x\"}}",
        );
        let mut c = json!({"aircraft_file":f,"aircraft_overlay":{"requirements":{"cruise_altitude_m":9000}},"preset":"A320-200"});
        apply_aircraft_file(Path::new("."), &mut c).unwrap();
        let o = &c["aircraft_overlay"];
        assert!(o.get("alas_workspace").is_none());
        assert_eq!(o["requirements"]["cruise_mach"], 0.8);
        assert_eq!(o["requirements"]["cruise_altitude_m"], 9000);
        assert_eq!(c["preset"], "A320-200");
    }

    #[test]
    fn unknown_preset_in_file_does_not_fail() {
        let f = temp("b.json", "{\"preset\":\"Mi-Avion\"}");
        let mut c = json!({"aircraft_file":f,"aircraft_overlay":{},"preset":"A320-200"});
        apply_aircraft_file(Path::new("."), &mut c).unwrap();
        assert_eq!(c["preset"], "Mi-Avion");
    }

    #[test]
    fn empty_is_noop_and_missing_file_errors() {
        let mut c = json!({"aircraft_file":"","aircraft_overlay":{}});
        assert!(apply_aircraft_file(Path::new("."), &mut c).is_ok());
        let mut c = json!({"aircraft_file":"no_existe_xyz.json","aircraft_overlay":{}});
        assert!(apply_aircraft_file(Path::new("."), &mut c).is_err());
    }
}
