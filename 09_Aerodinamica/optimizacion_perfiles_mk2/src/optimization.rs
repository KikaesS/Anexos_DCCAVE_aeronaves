//! Bounded experimental searches, separate from catalogue section rankings.
use crate::{catalog, engine, scoring, service, studies};
use serde_json::{json, Map, Value};
#[cfg(windows)]
use std::os::windows::process::CommandExt;
use std::{
    collections::BTreeSet,
    fs::{self, File},
    path::Path,
    process::{Command, Stdio},
    sync::atomic::{AtomicBool, Ordering},
    thread,
    time::{Duration, Instant},
};
const MORPH: [&str; 6] = [
    "airfoil_thickness_scale",
    "airfoil_camber_scale",
    "bump_upper_front",
    "bump_upper_rear",
    "bump_lower_mid",
    "bump_lower_rear",
];
const DEVICE: [&str; 7] = [
    "height_m",
    "cant_deg",
    "toe_out_deg",
    "le_sweep_deg",
    "tip_chord_m",
    "root_chord_m",
    "blend_radius_m",
];
const SCOPE:&str="Original ALAS inviscid 3D VLM with correlated parasite/wave drag; not viscous CFD, structural verification or certification.";
fn num(v: &Value) -> Option<f64> {
    v.as_f64().filter(|n| n.is_finite())
}
fn cancelled(c: &AtomicBool) -> bool {
    c.load(Ordering::Relaxed)
}
fn budget(c: &Value, k: &str) -> usize {
    c[k]["max_evaluations"].as_u64().unwrap_or(1).clamp(1, 30) as usize
}
fn report(state: &str, reason: &str) -> Value {
    json!({"state":state,"reason":reason,"candidates":[],"evaluation_count":0,"best":null,"proposal_path":null})
}
fn warnings() -> Value {
    json!([
        "Experimental proposal only; source acceptance does not certify the resulting aircraft.",
        SCOPE,
        "Native 3D metrics are never combined with the 2D weighted catalogue score."
    ])
}
fn profile(r: &Value) -> &str {
    r["profile"].as_str().unwrap_or("")
}
fn pool(rows: &[Value], section: &str, n: usize) -> Vec<Value> {
    let mut out: Vec<_> = rows
        .iter()
        .filter(|r| r["section"] == section && r["valid"] == true)
        .cloned()
        .collect();
    out.sort_by(|a, b| {
        (b["recommended"] == true)
            .cmp(&(a["recommended"] == true))
            .then_with(|| {
                num(&b["score"])
                    .unwrap_or(0.0)
                    .total_cmp(&num(&a["score"]).unwrap_or(0.0))
            })
            .then_with(|| profile(a).cmp(profile(b)))
    });
    out.truncate(n);
    out
}
fn sources(root: &Value, tip: &Value) -> Value {
    json!({"root":profile(root),"tip":profile(tip),"root_eligibility":root["eligibility"],"tip_eligibility":tip["eligibility"],"provisional":root["recommended"]!=true||tip["recommended"]!=true})
}
fn native_config(c: &Value, r: &str, t: &str) -> Value {
    let mut c = c.clone();
    c["analysis_mode"] = json!("native_wing");
    c["section"] = json!("all");
    c["base_profile"] = json!(r);
    let mut g = c["candidate_geometry"]
        .as_object()
        .cloned()
        .unwrap_or_default();
    g.insert("root_airfoil".into(), json!(r));
    g.insert("tip_airfoil".into(), json!(t));
    c["candidate_geometry"] = Value::Object(g);
    c
}
fn native(c: &Value, id: &str, d: &Path, cancel: &AtomicBool) -> Value {
    match engine::run_profile(c, id, d, cancel) {
        Ok(rows) => rows
            .into_iter()
            .find(|r| r["section"] == "wing")
            .unwrap_or_else(
                || json!({"success":false,"status":"missing_native_wing","metrics":{}}),
            ),
        Err(e) => {
            json!({"success":false,"status":if cancelled(cancel){"cancelled"}else{"failed"},"error":e,"metrics":{}})
        }
    }
}
fn native_checks(r: &Value, base: Option<&Value>, tol: f64, span: Option<f64>) -> Vec<String> {
    let mut errors = vec![];
    let cl = num(&r["metrics"]["native_cl"]);
    let cd = num(&r["metrics"]["native_cd"]);
    if r["success"] != true {
        errors.push("Native ALAS evaluation did not succeed".into());
    }
    if cl.is_none_or(|n| n <= 0.0) || cd.is_none_or(|n| n <= 0.0) {
        errors.push("Finite positive native CL and CD are required".into());
    }
    if num(&r["metrics"]["trim_cm_residual"]).is_none_or(|n| n.abs() > 1e-4) {
        errors.push("Native whole-aircraft trim residual is unavailable or exceeds the numerical tolerance 1e-4".into());
    }
    if r.pointer("/native_aerodynamics/trimmed_design_point/converged")
        .and_then(Value::as_bool)
        == Some(false)
    {
        errors.push("Native trim explicitly did not converge".into());
    }
    if let Some(base) = base {
        if cl
            .zip(num(&base["metrics"]["native_cl"]))
            .is_none_or(|(a, b)| (a - b).abs() > tol)
        {
            errors.push(format!(
                "Native CL outside absolute baseline tolerance {tol}"
            ));
        }
    }
    if let Some(s) = span {
        if num(&r["geometry"]["span_m"])
            .is_none_or(|n| (n - s).abs() > 1e-6_f64.max(s.abs() * 1e-8))
        {
            errors.push("Main-wing proper span changed or is unavailable".into());
        }
    }
    errors
}
fn candidate(
    id: &str,
    c: &Value,
    r: Value,
    base: Option<&Value>,
    tol: f64,
    span: Option<f64>,
    source: &Value,
) -> Value {
    let errors = native_checks(&r, base, tol, span);
    json!({"id":id,"eligible_for_comparison":errors.is_empty(),"rejection_reasons":errors,"metrics":r["metrics"],"native_row":r,"configuration":c,"source_profiles":source,"source_provisional":source["provisional"],"scope":SCOPE,"trim_tolerance":1e-4,"experimental":true})
}
fn best_native(rows: &[Value], accepted: bool) -> Option<Value> {
    rows.iter()
        .filter(|r| {
            r["eligible_for_comparison"] == true && (!accepted || r["source_provisional"] == false)
        })
        .min_by(|a, b| {
            num(&a["metrics"]["native_cd"])
                .unwrap_or(f64::INFINITY)
                .total_cmp(&num(&b["metrics"]["native_cd"]).unwrap_or(f64::INFINITY))
                .then_with(|| a["id"].as_str().cmp(&b["id"].as_str()))
        })
        .cloned()
}
fn proposal(best: &Value, dir: &Path, name: &str) -> Result<Option<Value>, String> {
    if best.is_null() {
        return Ok(None);
    }
    let p = dir.join(name);
    service::save(
        &p,
        &engine::alas_overlay(
            &best["configuration"],
            best["id"].as_str().unwrap_or("experimental"),
        )?,
    )?;
    Ok(Some(json!(p)))
}
fn pairs(roots: &[Value], tips: &[Value], n: usize) -> Vec<(Value, Value)> {
    let mut out = vec![];
    for r in roots {
        for t in tips {
            if out.len() == n {
                return out;
            }
            out.push((r.clone(), t.clone()));
        }
    }
    out
}
fn combinations(
    c: &Value,
    ranked: &[Value],
    dir: &Path,
    cancel: &AtomicBool,
) -> Result<Value, String> {
    let n = c["combination"]["top_n"].as_u64().unwrap_or(2).clamp(1, 5) as usize;
    let roots = pool(ranked, "root", n);
    let tips = pool(ranked, "tip", n);
    if roots.is_empty() || tips.is_empty() {
        return Ok(report(
            "unavailable",
            "No valid ranked root and tip profiles are available",
        ));
    }
    let tol = num(&c["combination"]["cl_tolerance"]).unwrap_or(0.02);
    let mut rows = vec![];
    let mut baseline: Option<Value> = None;
    for (i, (r, t)) in pairs(&roots, &tips, budget(c, "combination"))
        .iter()
        .enumerate()
    {
        if cancelled(cancel) {
            break;
        }
        let id = format!("pair_{i:03}");
        let settings = native_config(c, profile(r), profile(t));
        let row = native(&settings, &id, dir, cancel);
        let span = baseline
            .as_ref()
            .and_then(|r| num(&r["geometry"]["span_m"]));
        let entry = candidate(
            &id,
            &settings,
            row.clone(),
            baseline.as_ref(),
            tol,
            span,
            &sources(r, t),
        );
        let valid = entry["eligible_for_comparison"] == true;
        rows.push(entry);
        if i == 0 {
            if !valid {
                break;
            }
            baseline = Some(row);
        }
    }
    let best = best_native(&rows, false).unwrap_or(Value::Null);
    let path = proposal(&best, dir, "PROPUESTA_EXPERIMENTAL_raiz_punta_ALAS.json")?;
    Ok(
        json!({"state":if cancelled(cancel){"cancelled"}else if best.is_null(){"unavailable"}else if rows.len()==1{"baseline_only"}else{"completed"},"evaluation_count":rows.len(),"variants_evaluated":rows.len().saturating_sub(1),"max_evaluations":budget(c,"combination"),"baseline":baseline,
        "best":best,"best_accepted_source":best_native(&rows,true),"proposal_path":path,"candidates":rows,"objective":"minimize native_cd at baseline-comparable CL","cl_tolerance_absolute":tol,
        "selection_policy":"Accepted source profiles first, then provisional profiles; score order within each group. Truncated Cartesian top_n grid.","warnings":warnings()}),
    )
}
fn identity() -> Value {
    json!({"airfoil_thickness_scale":1.0,"airfoil_camber_scale":1.0,"bump_upper_front":0.0,"bump_upper_rear":0.0,"bump_lower_mid":0.0,"bump_lower_rear":0.0})
}
fn parameters(v: &Value, shape: bool) -> Result<Vec<(String, Vec<Value>)>, String> {
    let obj = v
        .as_object()
        .filter(|o| !o.is_empty())
        .ok_or("At least one parameter is required")?;
    let mut out = vec![];
    for (key, values) in obj {
        if !(if shape {
            MORPH.contains(&key.as_str())
        } else {
            DEVICE.contains(&key.as_str())
        }) {
            return Err(format!("Unsupported optimization parameter {key}"));
        }
        let values = values
            .as_array()
            .filter(|v| !v.is_empty() && v.len() <= 30)
            .ok_or("Each parameter needs 1..30 explicit numeric values")?;
        let (lo, hi) = match key.as_str() {
            "airfoil_thickness_scale" => (0.7, 1.3),
            "airfoil_camber_scale" => (0.5, 1.5),
            "height_m" => (0.1, 5.0),
            "cant_deg" => (0.0, 90.0),
            "toe_out_deg" => (-5.0, 5.0),
            "le_sweep_deg" => (0.0, 60.0),
            "tip_chord_m" => (0.05, 2.0),
            "root_chord_m" => (0.1, 3.0),
            "blend_radius_m" => (0.0, 2.0),
            _ => (-0.01, 0.01),
        };
        let mut unique = vec![];
        for v in values {
            let n = num(v).ok_or("Parameter values must be finite numbers")?;
            if n < lo || n > hi {
                return Err(format!("{key} outside [{lo},{hi}]"));
            }
            if !unique.contains(v) {
                unique.push(v.clone());
            }
        }
        out.push((key.clone(), unique));
    }
    Ok(out)
}
fn grid(axes: &[(String, Vec<Value>)], limit: usize) -> Vec<Value> {
    fn walk(
        a: &[(String, Vec<Value>)],
        i: usize,
        current: &mut Map<String, Value>,
        n: usize,
        out: &mut Vec<Value>,
    ) {
        if out.len() >= n {
            return;
        }
        if i == a.len() {
            out.push(Value::Object(current.clone()));
            return;
        }
        for v in &a[i].1 {
            current.insert(a[i].0.clone(), v.clone());
            walk(a, i + 1, current, n, out);
            if out.len() >= n {
                break;
            }
        }
    }
    let mut out = vec![];
    walk(axes, 0, &mut Map::new(), limit, &mut out);
    out
}
fn actual_geometry(row: &Value) -> (Option<f64>, Option<f64>, bool, String) {
    let points: Vec<(f64, f64)> = row["geometry"]["coordinates"]
        .as_array()
        .map(|a| {
            a.iter()
                .filter_map(|p| {
                    p.as_array()
                        .filter(|p| p.len() >= 2)
                        .and_then(|p| num(&p[0]).zip(num(&p[1])))
                })
                .collect()
        })
        .unwrap_or_default();
    catalog::geometric_metrics(&points)
}
fn shape_rows(mut rows: Vec<Value>, cfg: &Value, root: &Value, tip: &Value) -> Vec<Value> {
    let mut all_valid = true;
    for row in &mut rows {
        let section = row["section"].as_str().unwrap_or("root").to_owned();
        let source = if section == "tip" { tip } else { root };
        let (thickness, camber, valid, reason) = actual_geometry(row);
        let mut meta = source["airfoil_metadata"].clone();
        if !meta.is_object() {
            meta = json!({"name":profile(source),"intended_uses":[],"provenance":"Catalogue source screened before generated shape study"});
        }
        meta["name"] = json!(profile(source));
        meta["thickness_ratio"] = json!(thickness);
        meta["camber_ratio"] = json!(camber);
        meta["geometry_valid"] = json!(valid);
        meta["geometry_reason"] = json!(reason);
        meta["modified_shape"] = json!(true);
        let mut eligibility = service::assess_section(&meta, cfg, &section);
        if eligibility["eligible"] != true {
            all_valid = false;
        }
        eligibility["decision"] = json!("review");
        eligibility["provisional"] = json!(true);
        row["eligible"] = eligibility["eligible"].clone();
        row["eligibility"] = eligibility;
        row["provisional"] = json!(true);
        row["airfoil_metadata"] = meta;
        row["actual_geometry_checks"] = json!({"thickness_ratio":thickness,"camber_ratio":camber,"valid":valid,"reason":reason});
        if cfg["comparison_mode"] == "target" && row["target_requirement_met"] != true {
            row["eligible"] = json!(false);
        }
    }
    if !all_valid {
        for row in &mut rows {
            row["eligible"] = json!(false);
            row["cross_section_geometry_gate"] =
                json!("At least one generated section failed geometric/applicability constraints");
        }
    }
    rows
}
fn shape_trial(
    cfg: &Value,
    id: &str,
    dir: &Path,
    cancel: &AtomicBool,
    section: &str,
    root: &Value,
    tip: &Value,
) -> Value {
    match studies::run(cfg, id, dir, cancel) {
        Err(error) => {
            json!({"id":id,"eligible_for_comparison":false,"error":error,"configuration":cfg,"provisional":true})
        }
        Ok(rows) => {
            let rows = shape_rows(rows, cfg, root, tip);
            let chosen = rows.iter().find(|r| r["section"] == section).cloned();
            let mut scorecfg = cfg.clone();
            scorecfg["weights"] = json!({"cd_at_target":1});
            scorecfg["normalization"] = json!("cohort");
            let result = scoring::rank(&chosen.into_iter().collect::<Vec<_>>(), &scorecfg);
            let selected = result["rows"]
                .as_array()
                .and_then(|r| r.first())
                .cloned()
                .unwrap_or(Value::Null);
            json!({"id":id,"eligible_for_comparison":selected["valid"]==true,"objective_cd":selected["metrics"]["cd_at_target"],"configuration":cfg,"parameters":cfg["shape_parameters"],"selected_section":section,"selected_row":selected,"section_rows":rows,"provisional":true,"experimental":true})
        }
    }
}
fn shape_better(a: &Value, b: &Value) -> bool {
    a["eligible_for_comparison"] == true
        && (b["eligible_for_comparison"] != true
            || num(&a["objective_cd"]).unwrap_or(f64::INFINITY)
                < num(&b["objective_cd"]).unwrap_or(f64::INFINITY))
}
fn shape(cfg: &Value, ranked: &[Value], dir: &Path, cancel: &AtomicBool) -> Result<Value, String> {
    let section=match cfg["section"].as_str().unwrap_or("all"){"all"|"root"=>"root","kink"=>"kink",_=>return Ok(report("unavailable","ALAS morph variables modify ROOT/KINK and loft toward unchanged TIP; independent tip or winglet shape optimization is unavailable"))};
    let source = pool(ranked, section, 1);
    let tips = pool(ranked, "tip", 1);
    if source.is_empty() || tips.is_empty() {
        return Ok(report(
            "unavailable",
            "No valid source section and tip are available for a fixed-tip shape study",
        ));
    }
    let root = &source[0];
    let tip = &tips[0];
    let axes = parameters(&cfg["shape_optimization"]["parameters"], true)?;
    let max = budget(cfg, "shape_optimization");
    let reserve = usize::from(max >= 3);
    let study_limit = max - reserve;
    let mut settings = cfg.clone();
    settings["analysis_mode"] = json!("section_mses");
    settings["section"] = json!("all");
    settings["base_profile"] = json!(profile(root));
    settings["candidate_geometry"] =
        json!({"root_airfoil":profile(root),"tip_airfoil":profile(tip)});
    settings["shape_parameters"] = identity();
    let mut rows = vec![];
    let baseline = shape_trial(&settings, "shape_000", dir, cancel, section, root, tip);
    rows.push(baseline.clone());
    if baseline["eligible_for_comparison"] != true {
        return Ok(
            json!({"state":if cancelled(cancel){"cancelled"}else{"unavailable"},"reason":"Shape baseline lacks valid target CD or actual geometry evidence","evaluation_count":1,"baseline":baseline,"candidates":rows,"best":null,"proposal_path":null,"warnings":warnings()}),
        );
    }
    let mut best = baseline.clone();
    let mut seen = BTreeSet::new();
    seen.insert(settings["shape_parameters"].to_string());
    'axes: for (key, values) in axes {
        for value in values {
            if cancelled(cancel) || rows.len() >= study_limit {
                break 'axes;
            }
            let mut trial = best["configuration"].clone();
            trial["shape_parameters"][&key] = value;
            if !seen.insert(trial["shape_parameters"].to_string()) {
                continue;
            }
            let id = format!("shape_{:03}", rows.len());
            let entry = shape_trial(&trial, &id, dir, cancel, section, root, tip);
            if shape_better(&entry, &best) {
                best = entry.clone();
            }
            rows.push(entry);
        }
    }
    let mut count = rows.len();
    let mut verification = report("skipped_budget", "No native verification slot reserved");
    if reserve > 0 && !cancelled(cancel) {
        let mut nativecfg = best["configuration"].clone();
        nativecfg["analysis_mode"] = json!("native_wing");
        let row = native(&nativecfg, "shape_native_verification", dir, cancel);
        count += 1;
        let checks = native_checks(&row, None, 0.0, None);
        verification = json!({"state":if checks.is_empty(){"completed"}else{"failed"},"rejection_reasons":checks,"row":row,"scope":"Single selected-shape native check; no claim of native drag improvement without a matching native baseline","warnings":warnings()});
    }
    let path = proposal(&best, dir, "PROPUESTA_EXPERIMENTAL_forma_ALAS.json")?;
    Ok(
        json!({"state":if cancelled(cancel){"cancelled"}else if rows.len()==1{"baseline_only"}else{"completed"},"evaluation_count":count,"variants_evaluated":rows.len().saturating_sub(1),"max_evaluations":max,"baseline":baseline,"best":best,"proposal_path":path,"candidates":rows,"native_verification":verification,
        "source_profiles":sources(root,tip),"provisional":true,"objective":"minimize selected-section cd_at_target under hard metric and actual geometry constraints",
        "search":"One bounded coordinate-descent pass, alternatives start from best current candidate",
        "limitation":"Morphs ROOT and KINK and lofts toward unchanged TIP; not independent spanwise/tip shape variables.",
        "budget_scope":"Counts candidate studies including baseline and optional native check; each study evaluates configured conditions and adaptive attempts.","warnings":warnings()}),
    )
}
fn hidden(c: &mut Command) {
    #[cfg(windows)]
    {
        c.creation_flags(0x0800_0000);
    }
    #[cfg(not(windows))]
    {
        let _ = c;
    }
}
fn kill(child: &mut std::process::Child) {
    #[cfg(windows)]
    {
        let mut c = Command::new("taskkill");
        c.args(["/PID", &child.id().to_string(), "/T", "/F"])
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null());
        hidden(&mut c);
        let _ = c.status();
    }
    let _ = child.kill();
    let _ = child.wait();
}
/// Resolve original preset fields without running a solver or writing preferences.
fn effective_config(
    cfg: &Value,
    base: &str,
    dir: &Path,
    cancel: &AtomicBool,
) -> Result<Value, String> {
    if cancelled(cancel) {
        return Err("Cancelled before preset resolution".into());
    }
    fs::create_dir_all(dir).map_err(|e| e.to_string())?;
    let dir = fs::canonicalize(dir).map_err(|e| e.to_string())?;
    let runtime = dir.join("runtime");
    let local = runtime.join("userdata");
    fs::create_dir_all(&local).map_err(|e| e.to_string())?;
    fs::write(
        runtime.join("Cargo.toml"),
        "# Isolated ALAS discovery boundary\n",
    )
    .map_err(|e| e.to_string())?;
    let input = dir.join("input_overlay.json");
    let output = dir.join("effective.yaml");
    service::save(&input, &engine::alas_overlay(cfg, base)?)?;
    if output.exists() {
        let mut n = 1;
        while dir.join(format!("previous_effective_{n}.yaml")).exists() {
            n += 1;
        }
        fs::rename(&output, dir.join(format!("previous_effective_{n}.yaml")))
            .map_err(|e| e.to_string())?;
    }
    let mut command = Command::new(cfg["alas_exe"].as_str().ok_or("Missing ALAS executable")?);
    command
        .arg("--config")
        .arg(&input)
        .arg("--save-config")
        .arg(&output)
        .current_dir(&dir)
        .stdin(Stdio::null())
        .stdout(Stdio::from(
            File::create(dir.join("stdout.log")).map_err(|e| e.to_string())?,
        ))
        .stderr(Stdio::from(
            File::create(dir.join("stderr.log")).map_err(|e| e.to_string())?,
        ))
        .env("ALAS_APP_DIR", &runtime)
        .env("LOCALAPPDATA", &local)
        .env("ALAS_FROZEN", "1")
        .env_remove("ALAS_TOOL_DISCOVERY")
        .env_remove("ALAS_FIDELITY_PROFILE")
        .env_remove("ALAS_TOOL_CACHE_DIR");
    hidden(&mut command);
    let mut child = command
        .spawn()
        .map_err(|e| format!("Cannot resolve ALAS preset: {e}"))?;
    let start = Instant::now();
    loop {
        if cancelled(cancel) || start.elapsed() > Duration::from_secs(30) {
            kill(&mut child);
            return Err("Preset resolution cancelled or exceeded 30 seconds".into());
        }
        match child.try_wait() {
            Ok(Some(s)) => {
                if !s.success() {
                    return Err(format!(
                        "ALAS --save-config failed; see {}",
                        dir.join("stderr.log").display()
                    ));
                }
                break;
            }
            Ok(None) => thread::sleep(Duration::from_millis(100)),
            Err(e) => {
                kill(&mut child);
                return Err(e.to_string());
            }
        }
    }
    let bytes = fs::read(output).map_err(|e| format!("Cannot read effective ALAS YAML: {e}"))?;
    serde_yaml::from_slice(&bytes).map_err(|e| format!("Cannot parse effective ALAS YAML: {e}"))
}
fn fallback_device() -> Value {
    json!({"kind":"winglet","height_m":1.5,"down_height_m":0.0,"cant_deg":0.0,"root_chord_m":null,"tip_chord_m":0.5,"le_sweep_deg":25.0,"toe_out_deg":0.0,"blend_radius_m":0.2,"airfoil":null,"span_includes_device":false,"include_in_vlm":false})
}
fn frozen_config(c: &Value, span: f64, device: &Value) -> Value {
    let mut c = c.clone();
    if !c["aircraft_overlay"].is_object() {
        c["aircraft_overlay"] = json!({});
    }
    crate::config::merge(
        &mut c["aircraft_overlay"],
        &json!({"optimizer":{"design_space":{"initial_design":{"span_m":span}}},"geometry":{"wing":{"wingtip_device":{"span_includes_device":false}}}}),
    );
    let mut d = device.clone();
    d["span_includes_device"] = json!(false);
    c["candidate_geometry"]["wingtip_device"] = d;
    c
}
fn winglets(
    cfg: &Value,
    ranked: &[Value],
    dir: &Path,
    cancel: &AtomicBool,
) -> Result<Value, String> {
    let roots = pool(ranked, "root", 1);
    let tips = pool(ranked, "tip", 1);
    if roots.is_empty() || tips.is_empty() {
        return Ok(report(
            "unavailable",
            "No valid ranked root and tip profiles are available",
        ));
    }
    let max = budget(cfg, "winglet_optimization");
    if max < 2 {
        return Ok(report(
            "unavailable",
            "At least two native evaluations are needed to discover and freeze main-wing span",
        ));
    }
    let root = &roots[0];
    let tip = &tips[0];
    let source = sources(root, tip);
    let base = native_config(cfg, profile(root), profile(tip));
    let effective = effective_config(&base, profile(root), &dir.join("preset_resolution"), cancel)?;
    let device = effective
        .pointer("/geometry/wing/wingtip_device")
        .filter(|v| v.is_object())
        .cloned();
    let fallback = device.is_none();
    let device = device.unwrap_or_else(fallback_device);
    let mut discovery_cfg = base.clone();
    discovery_cfg["candidate_geometry"]["wingtip_device"] = device.clone();
    let discovery = native(&discovery_cfg, "device_span_discovery", dir, cancel);
    let Some(span) = num(&discovery["geometry"]["span_m"]).filter(|s| *s > 0.0) else {
        return Ok(
            json!({"state":if cancelled(cancel){"cancelled"}else{"unavailable"},"reason":"Native baseline exposes no finite main-wing span","evaluation_count":1,"discovery":discovery,"best":null,"proposal_path":null}),
        );
    };
    if !native_checks(&discovery, None, 0.0, None).is_empty() {
        return Ok(
            json!({"state":if cancelled(cancel){"cancelled"}else{"unavailable"},"reason":"Native baseline failed","evaluation_count":1,"discovery":discovery,"best":null,"proposal_path":null}),
        );
    }
    let axes = parameters(&cfg["winglet_optimization"]["parameters"], false)?;
    let settings = frozen_config(&base, span, &device);
    let baseline = native(&settings, "device_frozen_baseline", dir, cancel);
    let tol = num(&cfg["winglet_optimization"]["cl_tolerance"]).unwrap_or(0.02);
    let mut rows = vec![candidate(
        "device_frozen_baseline",
        &settings,
        baseline.clone(),
        Some(&discovery),
        tol,
        Some(span),
        &source,
    )];
    if rows[0]["eligible_for_comparison"] != true {
        return Ok(
            json!({"state":if cancelled(cancel){"cancelled"}else{"unavailable"},"reason":"Frozen baseline changed main-wing span/CL or failed","evaluation_count":2,"discovery":discovery,"baseline":baseline,"candidates":rows,"best":null,"proposal_path":null}),
        );
    }
    let mut count = 2;
    let mut seen = BTreeSet::new();
    seen.insert(settings["candidate_geometry"]["wingtip_device"].to_string());
    for patch in grid(&axes, max + 1) {
        if cancelled(cancel) || count >= max {
            break;
        }
        let mut trial = settings.clone();
        crate::config::merge(&mut trial["candidate_geometry"]["wingtip_device"], &patch);
        trial["candidate_geometry"]["wingtip_device"]["include_in_vlm"] = json!(true);
        trial["candidate_geometry"]["wingtip_device"]["span_includes_device"] = json!(false);
        if !seen.insert(trial["candidate_geometry"]["wingtip_device"].to_string()) {
            continue;
        }
        let id = format!("device_{count:03}");
        let row = native(&trial, &id, dir, cancel);
        count += 1;
        rows.push(candidate(
            &id,
            &trial,
            row,
            Some(&baseline),
            tol,
            Some(span),
            &source,
        ));
    }
    let best = best_native(&rows, false).unwrap_or(Value::Null);
    let path = proposal(&best, dir, "PROPUESTA_EXPERIMENTAL_dispositivo_ALAS.json")?;
    Ok(
        json!({"state":if cancelled(cancel){"cancelled"}else if count==2{"baseline_only"}else{"completed"},"evaluation_count":count,"variants_evaluated":count.saturating_sub(2),"max_evaluations":max,"discovery":discovery,"baseline":baseline,"preset_device":device,"explicit_fallback_used":fallback,"main_wing_span_m":span,
        "best":best,"best_accepted_source":best_native(&rows,true),"proposal_path":path,"candidates":rows,"objective":"minimize native_cd with comparable CL and fixed main-wing proper span","cl_tolerance_absolute":tol,
        "cant_convention":"ALAS cant_deg is from vertical: 0 vertical, 90 horizontal",
        "scope":"Actual include_in_vlm device; overall span may change while main-wing proper span stays fixed. Structural loads are not evaluated.","warnings":warnings()}),
    )
}
pub fn run(cfg: &Value, raw: &[Value], dir: &Path, cancel: &AtomicBool) -> Result<Value, String> {
    let (ranked, _, _) = service::rank_all(raw, cfg);
    let mut out = json!({"combination":report("disabled","Study not enabled"),"shape_optimization":report("disabled","Study not enabled"),"winglet_optimization":report("disabled","Study not enabled")});
    for key in ["combination", "shape_optimization", "winglet_optimization"] {
        if cfg[key]["enabled"] != true {
            continue;
        }
        if cancelled(cancel) {
            out[key] = report("cancelled", "Cancelled before study");
            continue;
        }
        let folder = dir.join("optimizations").join(key);
        fs::create_dir_all(&folder).map_err(|e| e.to_string())?;
        let result = match key {
            "combination" => combinations(cfg, &ranked, &folder, cancel),
            "shape_optimization" => shape(cfg, &ranked, &folder, cancel),
            _ => winglets(cfg, &ranked, &folder, cancel),
        };
        out[key] = result.unwrap_or_else(|e| {
            report(
                if cancelled(cancel) {
                    "cancelled"
                } else {
                    "unavailable"
                },
                &e,
            )
        });
        service::save(&folder.join("report.json"), &out[key])?;
    }
    out["warnings"] = warnings();
    Ok(out)
}
#[cfg(test)]
mod tests {
    use super::*;
    fn native_row(cl: f64, cd: f64, span: f64) -> Value {
        json!({"success":true,"metrics":{"native_cl":cl,"native_cd":cd,"trim_cm_residual":0.0},"geometry":{"span_m":span}})
    }
    #[test]
    fn pool_preserves_review_and_excludes_failed_sections() {
        let rows = vec![
            json!({"profile":"unknown","section":"root","valid":true,"score":99,"recommended":false}),
            json!({"profile":"known","section":"root","valid":true,"score":50,"recommended":true}),
            json!({"profile":"failed","section":"root","valid":false,"score":100}),
        ];
        let p = pool(&rows, "root", 2);
        assert_eq!(profile(&p[0]), "known");
        assert_eq!(profile(&p[1]), "unknown");
        assert!(pool(&rows, "tip", 1).is_empty());
        assert_eq!(sources(&p[0], &p[1])["provisional"], true);
    }
    #[test]
    fn pair_and_grid_plans_are_bounded_and_deterministic() {
        let p = vec![json!({"profile":"a"}), json!({"profile":"b"})];
        assert_eq!(pairs(&p, &p, 3).len(), 3);
        let axes = parameters(&json!({"cant_deg":[0,15,15],"toe_out_deg":[-1,1]}), false).unwrap();
        let g = grid(&axes, 3);
        assert_eq!(g.len(), 3);
        assert_eq!(g[0]["cant_deg"], 0);
        assert_eq!(g[1]["toe_out_deg"], 1);
        assert!(parameters(&json!({"span_includes_device":[true]}), false).is_err());
        assert!(parameters(&json!({"span_m":[35]}), true).is_err());
        assert!(parameters(&json!({"airfoil_thickness_scale":[0]}), true).is_err());
    }
    #[test]
    fn lower_drag_cannot_win_by_changing_lift_or_main_span() {
        let base = native_row(0.6, 0.03, 34.1078);
        assert!(native_checks(
            &native_row(0.61, 0.025, 34.1078),
            Some(&base),
            0.02,
            Some(34.1078)
        )
        .is_empty());
        assert!(!native_checks(
            &native_row(0.5, 0.01, 34.1078),
            Some(&base),
            0.02,
            Some(34.1078)
        )
        .is_empty());
        assert!(!native_checks(
            &native_row(0.6, 0.01, 36.0),
            Some(&base),
            0.02,
            Some(34.1078)
        )
        .is_empty());
        assert!(!native_checks(
            &native_row(0.6, 0.0, 34.1078),
            Some(&base),
            0.02,
            Some(34.1078)
        )
        .is_empty());
    }
    #[test]
    fn native_best_separates_provisional_sources() {
        let base = native_row(0.6, 0.03, 34.0);
        let known = candidate(
            "known",
            &json!({}),
            base.clone(),
            None,
            0.02,
            None,
            &json!({"provisional":false}),
        );
        let unknown = candidate(
            "unknown",
            &json!({}),
            native_row(0.6, 0.02, 34.0),
            Some(&base),
            0.02,
            Some(34.0),
            &json!({"provisional":true}),
        );
        let rows = vec![known, unknown];
        assert_eq!(best_native(&rows, false).unwrap()["id"], "unknown");
        assert_eq!(best_native(&rows, true).unwrap()["id"], "known");
    }
    #[test]
    fn finite_but_untrimmed_native_case_is_rejected() {
        let mut row = native_row(0.6, 0.03, 34.0);
        row["metrics"]["trim_cm_residual"] = json!(0.02);
        assert!(!native_checks(&row, None, 0.02, None).is_empty());
    }
    #[test]
    fn freezing_preserves_full_device_and_main_wing() {
        let c = json!({"candidate_geometry":{"root_airfoil":"r","tip_airfoil":"t"},"aircraft_overlay":{"requirements":{"cruise_mach":0.7}}});
        let device = json!({"kind":"fence","height_m":1.2,"down_height_m":0.3,"root_chord_m":null,"cant_deg":0.0,"span_includes_device":true,"include_in_vlm":false});
        let frozen = frozen_config(&c, 34.1078, &device);
        assert_eq!(
            frozen
                .pointer("/aircraft_overlay/optimizer/design_space/initial_design/span_m")
                .unwrap(),
            34.1078
        );
        assert_eq!(
            frozen["candidate_geometry"]["wingtip_device"]["down_height_m"],
            0.3
        );
        assert_eq!(
            frozen["candidate_geometry"]["wingtip_device"]["span_includes_device"],
            false
        );
        assert_eq!(
            frozen["candidate_geometry"]["wingtip_device"]["include_in_vlm"],
            false
        );
        assert_eq!(
            frozen
                .pointer("/aircraft_overlay/requirements/cruise_mach")
                .unwrap(),
            0.7
        );
    }
    #[test]
    fn shape_objective_is_target_cd_not_changed_cohort_score() {
        let a = json!({"eligible_for_comparison":true,"objective_cd":0.02});
        let b = json!({"eligible_for_comparison":true,"objective_cd":0.01});
        assert!(shape_better(&b, &a));
        assert!(!shape_better(&a, &b));
        assert!(!shape_better(
            &json!({"eligible_for_comparison":false,"objective_cd":0.001}),
            &a
        ));
    }
    #[test]
    fn missing_modified_coordinates_fail_geometric_gate() {
        assert!(!actual_geometry(&json!({"geometry":{}})).2);
    }
    #[test]
    fn disabled_studies_never_start_a_solver() {
        let r = run(
            &json!({}),
            &[],
            Path::new("path_that_must_not_be_created"),
            &AtomicBool::new(false),
        )
        .unwrap();
        for key in ["combination", "shape_optimization", "winglet_optimization"] {
            assert_eq!(r[key]["state"], "disabled");
        }
    }
}
