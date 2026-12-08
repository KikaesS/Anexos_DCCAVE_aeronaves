//! Supervise the installed ALAS executable without changing its files or preferences.
use serde_json::{json, Map, Value};
use sha2::{Digest, Sha256};
use std::fs::{self, File};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::thread;
use std::time::{Duration, Instant};

#[cfg(windows)]
use std::os::windows::process::CommandExt;

fn number(config: &Value, key: &str, default: f64) -> f64 {
    config
        .get(key)
        .and_then(Value::as_f64)
        .filter(|v| v.is_finite())
        .unwrap_or(default)
}
fn text<'a>(config: &'a Value, key: &str, default: &'a str) -> &'a str {
    config.get(key).and_then(Value::as_str).unwrap_or(default)
}
fn save_json(path: &Path, value: &Value) -> Result<(), String> {
    let bytes = serde_json::to_vec_pretty(value).map_err(|e| e.to_string())?;
    fs::write(path, bytes).map_err(|e| format!("No se puede escribir {}: {e}", path.display()))
}
fn read_json(path: &Path) -> Result<Value, String> {
    let bytes = fs::read(path).map_err(|e| format!("No se puede leer {}: {e}", path.display()))?;
    serde_json::from_slice(&bytes).map_err(|e| format!("JSON inválido {}: {e}", path.display()))
}
fn merge(base: &mut Value, patch: &Value) {
    if let (Some(target), Some(source)) = (base.as_object_mut(), patch.as_object()) {
        for (key, value) in source {
            if let Some(existing) = target.get_mut(key) {
                merge(existing, value);
            } else {
                target.insert(key.clone(), value.clone());
            }
        }
    } else {
        *base = patch.clone();
    }
}

const MORPH_KEYS: [&str; 6] = [
    "airfoil_thickness_scale",
    "airfoil_camber_scale",
    "bump_upper_front",
    "bump_upper_rear",
    "bump_lower_mid",
    "bump_lower_rear",
];
const DEVICE_KEYS: [&str; 12] = [
    "kind",
    "height_m",
    "down_height_m",
    "cant_deg",
    "root_chord_m",
    "tip_chord_m",
    "le_sweep_deg",
    "toe_out_deg",
    "blend_radius_m",
    "airfoil",
    "span_includes_device",
    "include_in_vlm",
];

fn native_mode(config: &Value) -> bool {
    text(config, "analysis_mode", "section_mses") == "native_wing"
        || config.get("mses_enabled").and_then(Value::as_bool) == Some(false)
}

fn checked_geometry(value: &Value) -> Result<Value, String> {
    let object = value
        .as_object()
        .ok_or("candidate_geometry debe ser un objeto")?;
    for (key, item) in object {
        match key.as_str() {
            "root_airfoil" | "tip_airfoil" => {
                if item.as_str().is_none_or(|name| name.trim().is_empty()) {
                    return Err(format!("Perfil inválido en candidate_geometry.{key}"));
                }
            }
            "wingtip_device" if item.is_null() => {}
            "wingtip_device" => {
                let device = item
                    .as_object()
                    .ok_or("wingtip_device debe ser un objeto o null")?;
                for (field, parameter) in device {
                    if !DEVICE_KEYS.contains(&field.as_str()) {
                        return Err(format!("Parámetro de dispositivo no admitido: {field}"));
                    }
                    if ["include_in_vlm", "span_includes_device"].contains(&field.as_str()) {
                        if !parameter.is_boolean() {
                            return Err(format!("{field} debe ser booleano"));
                        }
                    } else if field == "kind" {
                        if !["winglet", "sharklet", "fence"]
                            .contains(&parameter.as_str().unwrap_or(""))
                        {
                            return Err("Tipo de dispositivo no admitido".into());
                        }
                    } else if field == "airfoil" {
                        if !parameter.is_null()
                            && parameter.as_str().is_none_or(|s| s.trim().is_empty())
                        {
                            return Err("Perfil del dispositivo inválido".into());
                        }
                    } else if !(field == "root_chord_m" && parameter.is_null())
                        && parameter.as_f64().is_none_or(|v| !v.is_finite())
                    {
                        return Err(format!(
                            "Parámetro numérico de dispositivo inválido: {field}"
                        ));
                    }
                }
            }
            _ => {
                return Err(format!(
                    "candidate_geometry no puede modificar el andamiaje del ala: {key}"
                ))
            }
        }
    }
    Ok(value.clone())
}

fn apply_morph(initial: &mut Map<String, Value>, values: &Value) -> Result<(), String> {
    let parameters = values
        .as_object()
        .ok_or("shape_parameters debe ser un objeto")?;
    for (key, value) in parameters {
        if !MORPH_KEYS.contains(&key.as_str()) {
            return Err(format!("Parámetro morfológico no admitido: {key}"));
        }
        let number = value
            .as_f64()
            .filter(|v| v.is_finite())
            .ok_or_else(|| format!("Parámetro morfológico no finito: {key}"))?;
        if key.ends_with("_scale") && number <= 0.0 {
            return Err(format!("{key} debe ser positivo"));
        }
        initial.insert(key.clone(), value.clone());
    }
    Ok(())
}

fn candidate_overrides(config: &Value) -> Result<(Value, Value), String> {
    let mut geometry = json!({});
    let mut morphology = json!({});
    if let Some(overlay) = config.get("candidate_overlay") {
        let object = overlay
            .as_object()
            .ok_or("candidate_overlay debe ser un objeto")?;
        for (key, value) in object {
            match key.as_str() {
                "geometry" => {
                    let group = value
                        .as_object()
                        .ok_or("candidate_overlay.geometry inválido")?;
                    if group.keys().any(|k| k != "wing") {
                        return Err("candidate_overlay sólo puede modificar geometry.wing".into());
                    }
                    if let Some(wing) = group.get("wing") {
                        geometry = checked_geometry(wing)?;
                    }
                }
                "optimizer" => {
                    let group = value
                        .as_object()
                        .ok_or("candidate_overlay.optimizer inválido")?;
                    if group.keys().any(|k| k != "design_space") {
                        return Err(
                            "candidate_overlay sólo puede modificar design_space.initial_design"
                                .into(),
                        );
                    }
                    if let Some(space) = group.get("design_space") {
                        let group = space
                            .as_object()
                            .ok_or("candidate_overlay.design_space inválido")?;
                        if group.keys().any(|k| k != "initial_design") {
                            return Err("candidate_overlay sólo puede modificar los seis parámetros morfológicos".into());
                        }
                        if let Some(initial) = group.get("initial_design") {
                            morphology = initial.clone();
                        }
                    }
                }
                _ => return Err(format!("candidate_overlay no puede modificar {key}")),
            }
        }
    }
    if let Some(value) = config.get("candidate_geometry") {
        merge(&mut geometry, &checked_geometry(value)?);
    }
    if let Some(value) = config.get("shape_parameters") {
        merge(&mut morphology, value);
    }
    Ok((geometry, morphology))
}

/// Safe stable directory component, with a digest when normalization loses data.
pub fn safe_name(profile: &str) -> String {
    let clean: String = profile
        .chars()
        .map(|c| {
            if c.is_ascii_alphanumeric() || c == '-' || c == '_' {
                c
            } else {
                '_'
            }
        })
        .take(96)
        .collect();
    let clean = clean.trim_matches('_');
    if clean.is_empty()
        || clean != profile
        || [
            "CON", "PRN", "AUX", "NUL", "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7",
            "COM8", "COM9", "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
        ]
        .contains(&clean.to_ascii_uppercase().as_str())
    {
        let digest = format!("{:x}", Sha256::digest(profile.as_bytes()));
        format!("profile_{}_{}", clean, &digest[..12])
    } else {
        clean.to_owned()
    }
}

/// An ALAS overlay that preserves the preset's dimensional scaffold and compares
/// literal catalogue shapes. The clean-sheet mode permits section edits without
/// searching or re-sizing the nominal aircraft.
pub fn alas_overlay(config: &Value, profile: &str) -> Result<Value, String> {
    let section = text(config, "section", "all");
    if !["all", "root", "kink", "tip", "wingtip"].contains(&section) {
        return Err("Sección desconocida".into());
    }
    let mut overlay = json!({"preset":text(config,"preset","A320-200")});
    if let Some(aircraft) = config.get("aircraft_overlay") {
        if !aircraft.is_object() {
            return Err("aircraft_overlay debe ser un objeto JSON".into());
        }
        merge(&mut overlay, aircraft);
    }
    let (candidate_geometry, candidate_morphology) = candidate_overrides(config)?;
    let base_profile = config
        .get("base_profile")
        .and_then(Value::as_str)
        .filter(|s| !s.trim().is_empty())
        .or_else(|| {
            candidate_geometry
                .get("root_airfoil")
                .and_then(Value::as_str)
        })
        .or_else(|| {
            candidate_geometry
                .get("tip_airfoil")
                .and_then(Value::as_str)
        })
        .unwrap_or(profile);
    let mut wing =
        json!({"thickness_stations":[],"custom_sections":[],"wing_profile_interpolation":"linear"});
    match section {
        "root" | "kink" => {
            wing["root_airfoil"] = json!(base_profile);
        }
        "tip" => {
            wing["tip_airfoil"] = json!(base_profile);
        }
        "wingtip" => {}
        _ => {
            wing["root_airfoil"] = json!(base_profile);
            wing["tip_airfoil"] = json!(base_profile);
        }
    }
    merge(&mut wing, &candidate_geometry);
    // A named device keeps its preset section: it is outside this MSES scope.
    // Setting a partial device object on a preset with no device would be invalid.
    let mut initial = Map::new();
    for (key, value) in [
        ("airfoil_thickness_scale", 1.0),
        ("airfoil_camber_scale", 1.0),
        ("bump_upper_front", 0.0),
        ("bump_upper_rear", 0.0),
        ("bump_lower_mid", 0.0),
        ("bump_lower_rear", 0.0),
    ] {
        initial.insert(key.into(), json!(value));
    }
    apply_morph(&mut initial, &candidate_morphology)?;
    let mut mses = json!({
        "enabled":!native_mode(config),"mses_dir":text(config,"mses_dir",""),"osmap_path":text(config,"osmap_path",""),
        "alpha_sweep_halfwidth_deg":number(config,"alpha_halfwidth_deg",3.0).max(0.5),
        "alpha_sweep_n_points":number(config,"alpha_points",7.0).max(3.0) as u64,
        "n_crit":number(config,"n_crit",9.0)
    });
    // Advanced solver controls are explicitly named; do not invent substitutions.
    for key in [
        "timeout_mset_s",
        "timeout_mses_s",
        "max_iterations",
        "mset_n",
        "mset_e",
        "xtr_upper",
        "xtr_lower",
    ] {
        if let Some(value) = config.get(key) {
            mses[key] = value.clone();
        }
    }
    let enforced = json!({
        "requirements":{"cruise_mach":number(config,"mach",0.78),"cruise_altitude_m":number(config,"altitude_m",10668.0)},
        "geometry":{"wing":wing},
        "optimizer":{"design_space":{"mode":"clean_sheet","fuselage_sized_by_cabin":false,"initial_design":initial}},
        "mses":mses,"structures":{"enabled":false},
        "downstream":{"openvsp":false,"vspaero":false,"avl":false,"flowunsteady":false}
    });
    merge(&mut overlay, &enforced);
    Ok(overlay)
}

/// Detects once per executable whether ALAS accepts `--trust-config-tool-paths`
/// (ALAS 1.5 and later ignore `mses.mses_dir` of a config file without it).
pub fn supports_trust_option(exe: &Path) -> bool {
    use std::collections::HashMap;
    use std::sync::{Mutex, OnceLock};
    static CACHE: OnceLock<Mutex<HashMap<PathBuf, bool>>> = OnceLock::new();
    let cache = CACHE.get_or_init(|| Mutex::new(HashMap::new()));
    if let Some(known) = cache.lock().ok().and_then(|c| c.get(exe).copied()) {
        return known;
    }
    let mut command = Command::new(exe);
    command
        .arg("--help")
        .stdin(Stdio::null())
        .stderr(Stdio::null());
    hidden(&mut command);
    let found = command
        .output()
        .map(|o| help_mentions_trust(&String::from_utf8_lossy(&o.stdout)))
        .unwrap_or(false);
    if let Ok(mut c) = cache.lock() {
        c.insert(exe.to_owned(), found);
    }
    found
}

/// ALAS exit code 0 = accepted design; 3 = run completed without an accepted
/// design (verdict NOT ACCEPTED), with all output files written. Both leave
/// valid MSES diagnostics, which is all this tool consumes.
pub fn exit_code_has_outputs(code: Option<i32>) -> bool {
    matches!(code, Some(0) | Some(3))
}

pub fn help_mentions_trust(help: &str) -> bool {
    help.contains("--trust-config-tool-paths")
}

fn hidden(command: &mut Command) {
    #[cfg(windows)]
    {
        command.creation_flags(0x0800_0000);
    }
    #[cfg(not(windows))]
    {
        let _ = command;
    }
}
fn kill_tree(child: &mut std::process::Child) {
    #[cfg(windows)]
    {
        let mut command = Command::new("taskkill");
        command
            .args(["/PID", &child.id().to_string(), "/T", "/F"])
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null());
        hidden(&mut command);
        let _ = command.status();
    }
    let _ = child.kill();
    let _ = child.wait();
}

/// Evaluate one profile through the unmodified ALAS CLI. All generated data and
/// process-local preferences stay below case_dir/profiles/<safe profile name>.
pub fn run_profile(
    config: &Value,
    profile: &str,
    case_dir: &Path,
    cancel: &AtomicBool,
) -> Result<Vec<Value>, String> {
    if cancel.load(Ordering::Relaxed) {
        return Err("Campaña cancelada".into());
    }
    if text(config, "section", "all") == "wingtip" && !native_mode(config) {
        return Ok(vec![
            json!({"profile":profile,"section":"wingtip","status":"unsupported","success":false,
            "error":"El MSES de ALAS no analiza la superficie separada del sharklet/winglet; no se puede atribuirle una polar 2D calculada.","metrics":{},"polar":{"points":[]}}),
        ]);
    }
    let executable = PathBuf::from(text(config, "alas_exe", ""));
    if !executable.is_file() {
        return Err(format!("No se encuentra ALAS: {}", executable.display()));
    }
    let directory = case_dir.join("profiles").join(safe_name(profile));
    fs::create_dir_all(&directory).map_err(|e| e.to_string())?;
    let directory = fs::canonicalize(directory).map_err(|e| e.to_string())?;
    let runtime = directory.join("runtime");
    let local = runtime.join("userdata");
    fs::create_dir_all(&local).map_err(|e| e.to_string())?;
    // Bound adjacent-tool discovery at the isolated application root.
    fs::write(
        runtime.join("Cargo.toml"),
        "# Discovery boundary for this isolated ALAS process.\n",
    )
    .map_err(|e| e.to_string())?;
    let overlay = alas_overlay(config, profile)?;
    let input = directory.join("alas_config.json");
    let output = directory.join("output");
    // Never read a previous attempt's files after a failed/aborted restart.
    if output.exists() {
        let mut index = 1;
        loop {
            let previous = directory.join(format!("previous_output_{index}"));
            if !previous.exists() {
                fs::rename(&output, &previous)
                    .map_err(|e| format!("No se puede conservar la salida anterior: {e}"))?;
                break;
            }
            index += 1;
        }
    }
    // Preserve previous process transcripts when a profile is explicitly retried.
    for name in [
        "alas_config.json",
        "stdout.log",
        "stderr.log",
        "run_metadata.json",
        "rows.json",
    ] {
        let path = directory.join(name);
        if path.exists() {
            let mut i = 1;
            loop {
                let archived = directory.join(format!("previous_{i}_{name}"));
                if !archived.exists() {
                    fs::rename(&path, archived).map_err(|e| e.to_string())?;
                    break;
                }
                i += 1;
            }
        }
    }
    save_json(&input, &overlay)?;
    let stdout = File::create(directory.join("stdout.log")).map_err(|e| e.to_string())?;
    let stderr = File::create(directory.join("stderr.log")).map_err(|e| e.to_string())?;
    let mut command = Command::new(&executable);
    command
        .args(["--config"])
        .arg(&input)
        .args(["--output"])
        .arg(&output)
        .args([
            "--no-optimize",
            "--no-baseline",
            "--no-mission",
            "--aero-solver",
            "vlm",
            "--optimization-solver",
            "vlm",
        ])
        .current_dir(&directory)
        .stdin(Stdio::null())
        .stdout(Stdio::from(stdout))
        .stderr(Stdio::from(stderr))
        .env("ALAS_APP_DIR", &runtime)
        .env("LOCALAPPDATA", &local)
        .env("ALAS_FROZEN", "1")
        .env_remove("ALAS_TOOL_DISCOVERY")
        .env_remove("ALAS_FIDELITY_PROFILE")
        .env_remove("ALAS_TOOL_CACHE_DIR");
    if supports_trust_option(&executable) {
        command.arg("--trust-config-tool-paths");
    }
    hidden(&mut command);
    let started = Instant::now();
    let mut child = command
        .spawn()
        .map_err(|e| format!("No se puede iniciar ALAS: {e}"))?;
    let pid = child.id();
    let timeout =
        Duration::from_secs_f64(number(config, "timeout_seconds", 600.0).clamp(1.0, 86400.0));
    let mut process_state = "completed";
    let mut code = None;
    loop {
        if cancel.load(Ordering::Relaxed) {
            process_state = "cancelled";
            kill_tree(&mut child);
            break;
        }
        if started.elapsed() > timeout {
            process_state = "timeout";
            kill_tree(&mut child);
            break;
        }
        match child.try_wait() {
            Ok(Some(status)) => {
                code = status.code();
                if !exit_code_has_outputs(code) {
                    process_state = "error";
                }
                break;
            }
            Ok(None) => thread::sleep(Duration::from_millis(100)),
            Err(error) => {
                kill_tree(&mut child);
                return Err(format!("No se puede supervisar ALAS: {error}"));
            }
        }
    }
    let metadata = json!({"profile":profile,"engine":if native_mode(config){"ALAS CLI original native 3D VLM"}else{"ALAS CLI original + MSES"},"alas_exe":executable,"process_id":pid,
        "process_status":process_state,"exit_code":code,"elapsed_seconds":started.elapsed().as_secs_f64(),
        "config_file":input,"output_directory":output,"stdout_file":directory.join("stdout.log"),"stderr_file":directory.join("stderr.log"),
        "configuration_sha256":format!("{:x}",Sha256::digest(serde_json::to_vec(&overlay).map_err(|e|e.to_string())?)),
        "geometry_policy":"catalogue reference sections with explicit root/kink morphology; spanwise thickness scaling cleared",
        "candidate_geometry":candidate_overrides(config)?.0,"shape_parameters":overlay.pointer("/optimizer/design_space/initial_design"),
        "wingtip_scope":"separate wingtip device retains its configured section; no MSES wingtip polar"});
    save_json(&directory.join("run_metadata.json"), &metadata)?;
    let manifest = read_json(&output.join("cpacs/run_manifest.json")).unwrap_or_else(|_| json!({}));
    let native = read_json(&output.join("design_database.json")).unwrap_or(Value::Null);
    let geometry = cpacs_geometry(&output.join("cpacs/optimized_aircraft.cpacs.xml"), &native);
    if native_mode(config) {
        let aero = native.get("aerodynamics").cloned().unwrap_or(Value::Null);
        let trim = aero
            .get("trimmed_design_point")
            .cloned()
            .unwrap_or(Value::Null);
        let cl = trim
            .get("cl")
            .and_then(Value::as_f64)
            .filter(|x| x.is_finite());
        let cd = trim
            .get("cd")
            .and_then(Value::as_f64)
            .filter(|x| x.is_finite() && *x > 0.0);
        let ld = cl.zip(cd).map(|(cl, cd)| cl / cd).filter(|x| x.is_finite());
        let valid = process_state == "completed" && ld.is_some();
        let row = json!({"profile":profile,"section":"wing","status":if valid{"ok"}else if process_state=="completed"{"native_trim_unavailable"}else{process_state},
            "success":valid,"analysis_scope":"native_3d_inviscid_vlm_with_correlated_drag","native_aerodynamics":aero,"native_feasibility":native.get("feasibility"),
            "metrics":{"native_cl":cl,"native_cd":cd,"native_ld":ld,"static_margin":aero.get("static_margin"),"trim_cm_residual":trim.get("cm_residual")},
            "condition":{"freestream_mach":number(config,"mach",0.78),"altitude_m":number(config,"altitude_m",10668.0),"model":"Original ALAS whole-aircraft 3D VLM with correlated parasite/wave drag"},
            "geometry":native.get("geometry"),"section_geometry":geometry,"engine_provenance":metadata,
            "run_directory":directory,"output_directory":output,"candidate_geometry":candidate_overrides(config)?.0,
            "warnings":["Wingtip aerodynamic effects require include_in_vlm=true; native VLM is not a 3D viscous CFD validation.","trim_cm_residual is the whole-aircraft trim residual, not an airfoil pitching-moment coefficient."]});
        save_json(&directory.join("rows.json"), &json!([row]))?;
        return Ok(vec![row]);
    }
    let mut rows = Vec::new();
    for section in ["root", "kink", "tip"] {
        let filename = if section == "root" {
            "polar_diagnostics.json".to_owned()
        } else {
            format!("polar_diagnostics_{section}.json")
        };
        let path = output.join("mses").join(filename);
        let stage = if section == "root" {
            "mses".to_owned()
        } else {
            format!("mses_{section}")
        };
        let solver_state = manifest
            .get("stages")
            .and_then(|v| v.get(&stage))
            .and_then(Value::as_str)
            .unwrap_or("unavailable");
        let mut row = match read_json(&path) {
            Ok(document) => parse_polar(config, profile, section, &document),
            Err(error) => {
                json!({"profile":profile,"section":section,"status":if ["ok","partial_convergence"].contains(&solver_state) {"missing_diagnostics"}else{solver_state},"solver_status":solver_state,
                "success":false,"metrics":{},"polar":{"points":[]},"error":error,"condition":condition(config,&Value::Null)})
            }
        };
        if process_state != "completed" {
            row["status"] = json!(process_state);
            row["success"] = json!(false);
            row["process_error"] = json!(format!(
                "ALAS terminó con estado {process_state}; consultar stdout.log y stderr.log"
            ));
        }
        row["manifest_status"] = json!(solver_state);
        row["diagnostic_file"] = json!(path);
        let selected = text(config, "section", "all");
        row["candidate_applied"] = json!(
            selected == "all"
                || (section == "tip" && selected == "tip")
                || (section != "tip" && ["root", "kink"].contains(&selected))
        );
        row["run_directory"] = json!(directory);
        row["output_directory"] = json!(output);
        row["native_aerodynamics"] = native.get("aerodynamics").cloned().unwrap_or(Value::Null);
        row["native_feasibility"] = native.get("feasibility").cloned().unwrap_or(Value::Null);
        row["geometry"] = geometry.get(section).cloned().unwrap_or(Value::Null);
        row["engine_provenance"] = metadata.clone();
        rows.push(row);
    }
    // All three requests use the same freestream state, so the tip's exact
    // exported chord provides Re/c. Preserve the root's exposed-station chord
    // separately from the centreline CPACS profile/chord.
    let reynolds_per_m = rows.iter().find(|r| r["section"] == "tip").and_then(|tip| {
        let re = tip.pointer("/condition/reynolds")?.as_f64()?;
        let chord = tip.pointer("/geometry/chord_m")?.as_f64()?;
        (re.is_finite() && chord.is_finite() && re > 0.0 && chord > 0.0).then_some(re / chord)
    });
    if let Some(re_per_m) = reynolds_per_m {
        for row in &mut rows {
            if let Some(re) = row
                .pointer("/condition/reynolds")
                .and_then(Value::as_f64)
                .filter(|r| r.is_finite() && *r > 0.0)
            {
                row["condition"]["aerodynamic_chord_m"] = json!(re / re_per_m);
                row["geometry"]["effective_aerodynamic_chord_m"] = json!(re / re_per_m);
                row["condition"]["reynolds_per_m"] = json!(re_per_m);
                row["condition"]["chord_reference"] = json!(if row["section"] == "root" {
                    "ALAS exposed inboard aerodynamic station; CPACS root geometry is the centreline section"
                } else {
                    "Own built main-wing section chord"
                });
            }
        }
    }
    save_json(&directory.join("rows.json"), &json!(rows))?;
    Ok(rows)
}

fn condition(config: &Value, polar: &Value) -> Value {
    json!({"mach":polar.get("mach"),"reynolds":polar.get("reynolds"),"design_alpha_deg":polar.get("design_alpha_deg"),
        "freestream_mach":number(config,"mach",0.78),"altitude_m":number(config,"altitude_m",10668.0),
        "alpha_halfwidth_deg":number(config,"alpha_halfwidth_deg",3.0),"alpha_points":number(config,"alpha_points",7.0),
        "n_crit":number(config,"n_crit",9.0),"model":"ALAS local 2D section proxy: mean normal Mach and mean downwash; own chord Reynolds and twist",
        "root_mapping":"Root geometry uses the first main-wing section; ALAS may use the side-of-body aerodynamic chord/twist for its operating condition."})
}

/// Convert the persisted requested-point record into a lossless, auditable polar.
pub fn parse_polar(config: &Value, profile: &str, section: &str, document: &Value) -> Value {
    let array = |name: &str| {
        document
            .get(name)
            .and_then(Value::as_array)
            .cloned()
            .unwrap_or_default()
    };
    let alphas = array("converged_alpha_deg");
    let cls = array("cl");
    let cds = array("cd");
    let cdws = array("cdw");
    let cms = array("cm");
    let diagnostics = document
        .get("points")
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default();
    let requested = document
        .get("requested_alpha_count")
        .and_then(Value::as_u64)
        .unwrap_or(diagnostics.len() as u64) as usize;
    let mut points = Vec::new();
    let mut coefficient = 0;
    let mut valid = Vec::new();
    for diagnostic in diagnostics {
        let converged = diagnostic.get("status").and_then(Value::as_str) == Some("converged");
        let requested_alpha = diagnostic
            .get("requested_alpha_deg")
            .and_then(Value::as_f64);
        let mut point = json!({"requested_alpha_deg":requested_alpha,"alpha_deg":requested_alpha,"converged":false,
            "status":diagnostic.get("status"),"class":diagnostic.get("class"),"cl":null,"cd":null,"cdw":null,"cm":null});
        if converged {
            let a = alphas.get(coefficient).and_then(Value::as_f64);
            let cl = cls.get(coefficient).and_then(Value::as_f64);
            let cd = cds.get(coefficient).and_then(Value::as_f64);
            let cdw = cdws.get(coefficient).and_then(Value::as_f64);
            let cm = cms
                .get(coefficient)
                .and_then(Value::as_f64)
                .filter(|v| v.is_finite());
            let matches = a
                .zip(requested_alpha)
                .is_some_and(|(a, r)| (a - r).abs() <= 0.001);
            if let (Some(a), Some(cl), Some(cd)) = (a, cl, cd) {
                if matches
                    && a.is_finite()
                    && cl.is_finite()
                    && cd.is_finite()
                    && cd > 0.0
                    && (cl / cd).is_finite()
                {
                    point["alpha_deg"] = json!(a);
                    point["cl"] = json!(cl);
                    point["cd"] = json!(cd);
                    point["cdw"] = json!(cdw);
                    point["cm"] = json!(cm);
                    point["converged"] = json!(true);
                    valid.push((cl, cd));
                } else {
                    point["class"] = json!("invalid_coefficient_pair");
                }
            } else {
                point["class"] = json!("missing_coefficient_pair");
            }
            coefficient += 1;
        }
        points.push(point);
    }
    while points.len() < requested {
        points.push(json!({"alpha_deg":null,"requested_alpha_deg":null,"status":"not_reached","class":"not_reached","converged":false,"cl":null,"cd":null}));
    }
    let fraction = if requested > 0 {
        valid.len() as f64 / requested as f64
    } else {
        0.0
    };
    let solver_status = text(document, "status", "unavailable");
    let transition_valid = document
        .get("transition_model_valid")
        .and_then(Value::as_bool)
        == Some(true);
    let gate = !valid.is_empty()
        && fraction >= number(config, "min_valid_fraction", 0.6)
        && transition_valid
        // outside_validity_domain: parte del barrido con flujo desprendido; los puntos
        // convergidos siguen siendo válidos si alcanzan min_valid_fraction.
        && ["ok", "partial_convergence", "outside_validity_domain"].contains(&solver_status);
    let status = if !gate {
        if solver_status == "ok" {
            "insufficient_valid_points"
        } else {
            solver_status
        }
    } else if valid.len() < requested || solver_status != "ok" {
        "partial"
    } else {
        "ok"
    };
    let max_by = |f: fn(&(f64, f64)) -> f64| valid.iter().map(f).reduce(f64::max);
    let ld = max_by(|(cl, cd)| cl / cd);
    let maxcl = max_by(|(cl, _)| *cl);
    let cdmin = valid.iter().map(|(_, cd)| *cd).reduce(f64::min);
    let derived = crate::aero_metrics::derive_metrics(
        config,
        section,
        &points,
        document.get("design_alpha_deg").and_then(Value::as_f64),
    );
    let mut result = json!({"profile":profile,"section":section,"status":status,"solver_status":solver_status,"success":gate,
        "error":document.get("error"),"metrics":{"efficiency":ld,"ld_max":ld,"cd_min":cdmin,"cl_max_sampled":maxcl,
            "valid_points":valid.len(),"attempted_points":requested,"valid_fraction":fraction,"success":gate,
            "cl_max_stall_confirmed":false,"cl_max_label":"maximum converged sample"},
        "polar":{"points":points,"requested_points":requested,"valid_points":valid.len(),"solver_status":solver_status,
            "design_alpha_deg":document.get("design_alpha_deg"),"design_point_class":document.get("design_point_class")},
        "condition":condition(config,document),"transition_model_valid":transition_valid,"osmap_status":document.get("osmap_status"),
        "warnings":["MSES is a 2D section analysis; these metrics do not establish whole-wing viscous performance.",
            "Maximum sampled CL does not establish aerodynamic stall or true CLmax."]});
    merge(&mut result["metrics"], &derived);
    result["derived_evidence"] = json!({"target":derived.get("target_evidence"),"target_status":derived.get("target_status"),
        "numerical_lift_peak_bracket":derived.get("numerical_lift_peak_bracket"),"cm_availability":derived.get("cm_availability")});
    result
}

// ALAS writes a deterministic CPACS 3.5 layout. These bounded tag readers only
// retrieve local numeric provenance; the original XML remains authoritative.
fn tag<'a>(text: &'a str, name: &str) -> Option<&'a str> {
    let prefix = format!("<{name}");
    let mut offset = 0;
    let opening = loop {
        let candidate = text[offset..].find(&prefix)? + offset;
        let after = candidate + prefix.len();
        if text
            .as_bytes()
            .get(after)
            .is_some_and(|c| *c == b'>' || c.is_ascii_whitespace())
        {
            break candidate;
        }
        offset = after;
    };
    let start = text[opening..].find('>')? + opening + 1;
    let end = text[start..].find(&format!("</{name}>"))? + start;
    Some(&text[start..end])
}
fn tag_number(text: &str, name: &str) -> Option<f64> {
    tag(text, name)?.trim().parse().ok()
}
fn block<'a>(text: &'a str, start: &str, end: &str) -> Option<&'a str> {
    let a = text.find(start)?;
    let b = text[a..].find(end)? + a + end.len();
    Some(&text[a..b])
}
fn cpacs_geometry(path: &Path, native: &Value) -> Map<String, Value> {
    let mut result = Map::new();
    let Ok(xml) = fs::read_to_string(path) else {
        return result;
    };
    let Some(wing) = block(&xml, "<wing uID=\"alas-wing-0\"", "</wing>") else {
        return result;
    };
    let mut sections = Vec::new();
    for part in wing.split("<section uID=").skip(1) {
        let Some(section) = part.split("</section>").next() else {
            continue;
        };
        let Some(element) = block(section, "<element uID=", "</element>") else {
            continue;
        };
        let y = block(section, "<translation ", "</translation>")
            .and_then(|s| tag_number(s, "y"))
            .unwrap_or(0.0);
        let chord = block(element, "<scaling>", "</scaling>").and_then(|s| tag_number(s, "x"));
        let twist = block(element, "<rotation>", "</rotation>").and_then(|s| tag_number(s, "y"));
        let uid = tag(element, "airfoilUID").unwrap_or("");
        let profile_marker = format!("<wingAirfoil uID=\"{uid}\"");
        let mut coordinates = Vec::new();
        if let Some(profile) = block(&xml, &profile_marker, "</wingAirfoil>") {
            let values = |name: &str| {
                tag(profile, name)
                    .map(|s| {
                        s.split(';')
                            .filter_map(|v| v.trim().parse::<f64>().ok())
                            .collect::<Vec<_>>()
                    })
                    .unwrap_or_default()
            };
            let xs = values("x");
            let zs = values("z");
            coordinates = xs
                .iter()
                .zip(zs)
                .filter(|(x, z)| x.is_finite() && z.is_finite())
                .map(|(x, z)| json!([x, z]))
                .collect();
        }
        sections.push(json!({"y_m":y,"chord_m":chord,"twist_deg":twist,"profile_uid":uid,"coordinates":coordinates,
            "source_file":path,"surface_uid":"alas-wing-0","source":"Exact built main-wing section in ALAS CPACS export"}));
    }
    if let Some(root) = sections.first() {
        result.insert("root".into(), root.clone());
    }
    if let Some(tip) = sections.iter().max_by(|a, b| {
        number(a, "y_m", 0.0)
            .abs()
            .total_cmp(&number(b, "y_m", 0.0).abs())
    }) {
        result.insert("tip".into(), tip.clone());
    }
    if let Some(kink) = native
        .pointer("/geometry/break_span_m")
        .and_then(Value::as_f64)
    {
        if let Some(section) = sections.iter().min_by(|a, b| {
            (number(a, "y_m", 0.0).abs() - kink)
                .abs()
                .total_cmp(&(number(b, "y_m", 0.0).abs() - kink).abs())
        }) {
            result.insert("kink".into(), section.clone());
        }
    }
    result
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn parses_actual_probe_coefficients_without_failed_samples() {
        let doc = json!({"status":"partial_convergence","transition_model_valid":true,"requested_alpha_count":3,
            "mach":0.7069388046281697,"reynolds":32574246.714923956,"converged_alpha_deg":[1.4468,2.4468],
            "cl":[0.89405,1.12379],"cd":[0.010901,0.026321],"cdw":[0.004974,0.018779],
            "points":[{"requested_alpha_deg":1.446819,"status":"converged","class":"converged"},
            {"requested_alpha_deg":2.446819,"status":"converged","class":"converged"},
            {"requested_alpha_deg":3.446819,"status":"not_converged","class":"solver_failure"}]});
        let row = parse_polar(&json!({"min_valid_fraction":0.6}), "sc20610", "root", &doc);
        assert_eq!(row["status"], "partial");
        assert_eq!(row["success"], true);
        assert_eq!(row["metrics"]["valid_points"], 2);
        assert_eq!(row["polar"]["points"][2]["cl"], Value::Null);
        assert!(
            (row["metrics"]["efficiency"].as_f64().unwrap() - 0.89405 / 0.010901).abs() < 1e-10
        );
    }
    #[test]
    fn transition_failure_never_becomes_success() {
        let row = parse_polar(
            &json!({}),
            "foil",
            "root",
            &json!({"status":"ok","transition_model_valid":false,"points":[]}),
        );
        assert_eq!(row["success"], false);
    }
    #[test]
    fn overlay_unlocks_shape_and_isolates_external_stages() {
        let overlay = alas_overlay(
            &json!({"preset":"A320-200","section":"tip","mach":0.7,"altitude_m":9000}),
            "naca0012",
        )
        .unwrap();
        assert_eq!(
            overlay.pointer("/optimizer/design_space/mode").unwrap(),
            "clean_sheet"
        );
        assert_eq!(
            overlay.pointer("/geometry/wing/tip_airfoil").unwrap(),
            "naca0012"
        );
        assert!(overlay.pointer("/geometry/wing/root_airfoil").is_none());
        assert_eq!(overlay.pointer("/downstream/avl").unwrap(), false);
        assert_eq!(
            overlay.pointer("/requirements/cruise_altitude_m").unwrap(),
            9000.0
        );
    }
    #[test]
    fn prevents_path_traversal_and_reserved_device_names() {
        assert!(!safe_name("../../CON").contains('/'));
        assert!(safe_name("CON").starts_with("profile_"));
        assert_eq!(safe_name("sc20610"), "sc20610");
    }
    #[test]
    fn pair_id_is_a_label_and_morphology_is_explicit() {
        let overlay = alas_overlay(
            &json!({"candidate_geometry":{"root_airfoil":"sc20610","tip_airfoil":"sc20410"},
            "shape_parameters":{"airfoil_thickness_scale":1.04,"bump_upper_front":0.001}}),
            "pair_morphed_001",
        )
        .unwrap();
        assert_eq!(
            overlay.pointer("/geometry/wing/root_airfoil").unwrap(),
            "sc20610"
        );
        assert_eq!(
            overlay.pointer("/geometry/wing/tip_airfoil").unwrap(),
            "sc20410"
        );
        assert_eq!(
            overlay
                .pointer("/optimizer/design_space/initial_design/airfoil_thickness_scale")
                .unwrap(),
            1.04
        );
        assert_eq!(
            overlay
                .pointer("/optimizer/design_space/initial_design/airfoil_camber_scale")
                .unwrap(),
            1.0
        );
    }
    #[test]
    fn candidate_cannot_enable_unrelated_solvers_or_change_main_scaffold() {
        assert!(alas_overlay(
            &json!({"candidate_overlay":{"mses":{"enabled":false}}}),
            "sc20610"
        )
        .is_err());
        assert!(alas_overlay(
            &json!({"candidate_geometry":{"root_datum_x_m":42}}),
            "sc20610"
        )
        .is_err());
        assert!(alas_overlay(&json!({"shape_parameters":{"span_m":42}}), "sc20610").is_err());
    }
    #[test]
    fn native_wing_mode_skips_mses_and_allows_real_winglet() {
        let overlay = alas_overlay(
            &json!({"analysis_mode":"native_wing","base_profile":"sc20610","section":"wingtip",
            "candidate_geometry":{"wingtip_device":{"include_in_vlm":true,"cant_deg":20.0}}}),
            "winglet_20",
        )
        .unwrap();
        assert_eq!(overlay.pointer("/mses/enabled").unwrap(), false);
        assert_eq!(
            overlay
                .pointer("/geometry/wing/wingtip_device/include_in_vlm")
                .unwrap(),
            true
        );
        assert_eq!(
            overlay
                .pointer("/geometry/wing/wingtip_device/cant_deg")
                .unwrap(),
            20.0
        );
        assert_eq!(overlay.pointer("/downstream/avl").unwrap(), false);
    }
    #[test]
    fn fixed_main_span_from_aircraft_overlay_survives_morph_enforcement() {
        let overlay=alas_overlay(&json!({"analysis_mode":"native_wing","base_profile":"sc20610",
            "aircraft_overlay":{"optimizer":{"design_space":{"initial_design":{"span_m":34.107797106133944}}},
                "geometry":{"wing":{"wingtip_device":{"span_includes_device":false}}}},
            "candidate_geometry":{"wingtip_device":{"include_in_vlm":true,"cant_deg":25.0}}}),"winglet_fixed_main").unwrap();
        assert_eq!(
            overlay
                .pointer("/optimizer/design_space/initial_design/span_m")
                .unwrap(),
            34.107797106133944
        );
        assert_eq!(
            overlay
                .pointer("/geometry/wing/wingtip_device/span_includes_device")
                .unwrap(),
            false
        );
        assert_eq!(
            overlay
                .pointer("/geometry/wing/wingtip_device/include_in_vlm")
                .unwrap(),
            true
        );
    }
    #[test]
    #[ignore = "Explicit native ALAS integration probe; starts the installed original executable twice"]
    fn real_native_winglet_changes_the_lifting_surface_result() {
        let root = Path::new(env!("CARGO_MANIFEST_DIR"));
        let mut cfg = crate::config::defaults(root);
        cfg["analysis_mode"] = json!("native_wing");
        cfg["section"] = json!("all");
        cfg["timeout_seconds"] = json!(90);
        cfg["base_profile"] = json!("sc20610");
        cfg["altitude_m"] = json!(11278.0);
        cfg["candidate_geometry"] = json!({"root_airfoil":"sc20610","tip_airfoil":"sc20410","wingtip_device":{"include_in_vlm":false}});
        let case = root
            .join("target")
            .join(format!("native_winglet_probe_{}", std::process::id()));
        let flag = AtomicBool::new(false);
        let baseline = run_profile(&cfg, "geometry_only_baseline", &case, &flag)
            .expect("native baseline completes");
        assert_eq!(baseline[0]["success"], true, "{}", baseline[0]);
        let main_span = baseline[0]
            .pointer("/geometry/span_m")
            .and_then(Value::as_f64)
            .expect("baseline main wing span");
        cfg["aircraft_overlay"] = json!({"optimizer":{"design_space":{"initial_design":{"span_m":main_span}}},
            "geometry":{"wing":{"wingtip_device":{"span_includes_device":false}}}});
        cfg["candidate_geometry"]["wingtip_device"]["include_in_vlm"] = json!(true);
        let enabled = run_profile(&cfg, "active_nonplanar_winglet", &case, &flag)
            .expect("native nonplanar winglet completes");
        assert_eq!(enabled[0]["success"], true, "{}", enabled[0]);
        let cd0 = baseline[0]["metrics"]["native_cd"].as_f64().unwrap();
        let cd1 = enabled[0]["metrics"]["native_cd"].as_f64().unwrap();
        let built_span = enabled[0]
            .pointer("/geometry/span_m")
            .and_then(Value::as_f64)
            .unwrap();
        assert!(
            (built_span - main_span).abs() < 1e-9,
            "fixed main-wing span changed"
        );
        assert!(
            (cd0 - cd1).abs() > 1e-8,
            "enabled winglet must enter the native lattice"
        );
        assert!(enabled[0]["metrics"].get("cl_max_sampled").is_none());
        let proof = json!({"method":"original ALAS native winglet comparison, fixed main-wing geometry","baseline":baseline,"active_winglet":enabled,
            "main_wing_span_m":main_span,"native_cd_change":cd1-cd0,"scope":"nonplanar inviscid VLM + correlated drag, not a viscous CFD validation"});
        save_json(&case.join("proof.json"), &proof).unwrap();
        println!(
            "Native winglet proof: {}",
            case.join("proof.json").display()
        );
    }
}

#[cfg(test)]
mod trust_option_tests {
    #[test]
    fn exit_code_three_keeps_diagnostics() {
        assert!(super::exit_code_has_outputs(Some(0)));
        assert!(super::exit_code_has_outputs(Some(3)));
        assert!(!super::exit_code_has_outputs(Some(1)));
        assert!(!super::exit_code_has_outputs(None));
    }

    #[test]
    fn trust_option_is_detected_in_help_text() {
        assert!(super::help_mentions_trust("  --trust-config-tool-paths  Run the programs"));
        assert!(!super::help_mentions_trust("  --save-config <PATH>"));
    }
}
