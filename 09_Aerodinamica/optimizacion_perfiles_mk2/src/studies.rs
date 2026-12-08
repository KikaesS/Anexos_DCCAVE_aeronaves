//! Physical study orchestration and auditable aggregation. ALAS remains external.
use crate::{aero_metrics, engine, service};
use serde_json::{json, Value};
use std::{
    path::Path,
    sync::atomic::{AtomicBool, Ordering},
};

pub fn conditions(cfg: &Value) -> Vec<Value> {
    cfg["conditions"].as_array().filter(|v|!v.is_empty()).cloned().unwrap_or_else(||vec![json!({"id":"primary","label":"Caso principal","kind":"cruise","weight":1.0,"required":true})])
}
pub fn condition_config(cfg: &Value, condition: &Value) -> Value {
    let mut out = cfg.clone();
    for key in [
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
    ] {
        if let Some(v) = condition.get(key) {
            out[key] = v.clone();
        }
    }
    let n = out["alpha_points"].as_u64().unwrap_or(13);
    out["alpha_points"] = json!(if n % 2 == 0 { n + 1 } else { n });
    out["condition_id"] = condition["id"].clone();
    out["condition_kind"] = json!(condition["kind"].as_str().unwrap_or("cruise"));
    out
}
fn selected_sections(cfg: &Value) -> Vec<&str> {
    match cfg["section"].as_str().unwrap_or("all") {
        "root" => vec!["root"],
        "kink" => vec!["kink"],
        "tip" | "wingtip" => vec!["tip"],
        _ => vec!["root", "kink", "tip"],
    }
}
fn needs_expansion(rows: &[Value], cfg: &Value, kind: &str) -> bool {
    let seek_peak = kind == "low_speed" || cfg["adaptive_sweep"]["seek_peak"] == true;
    rows.iter()
        .filter(|r| selected_sections(cfg).contains(&r["section"].as_str().unwrap_or("")))
        .any(|r| {
            let target = cfg["comparison_mode"] == "target"
                && kind != "low_speed"
                && r["metrics"]["target_metrics_valid"] != true;
            target || (seek_peak && r["metrics"]["numerical_lift_peak_bracketed"] != true)
        })
}
pub fn run(
    cfg: &Value,
    profile: &str,
    dir: &Path,
    cancel: &AtomicBool,
) -> Result<Vec<Value>, String> {
    let scenarios = conditions(cfg);
    let mut evaluated: Vec<Vec<Value>> = vec![];
    for scenario in &scenarios {
        if cancel.load(Ordering::Relaxed) {
            return Err("Campaña cancelada".into());
        }
        let id = scenario["id"].as_str().unwrap_or("primary");
        let mut physical = condition_config(cfg, scenario);
        if cfg["section"] == "wingtip" {
            physical["section"] = json!("tip");
        }
        let rounds = if cfg["adaptive_sweep"]["enabled"] == true {
            cfg["adaptive_sweep"]["max_rounds"].as_u64().unwrap_or(2)
        } else {
            0
        };
        let mut rows = vec![];
        let mut history = vec![];
        for round in 0..=rounds {
            let attempt_dir = dir
                .join("conditions")
                .join(id)
                .join(format!("round_{round}"));
            let result = engine::run_profile(&physical, profile, &attempt_dir, cancel)?;
            history.push(json!({"round":round,"config":{"halfwidth_deg":physical["alpha_halfwidth_deg"],"points":physical["alpha_points"]},"directory":attempt_dir,"statuses":result.iter().map(|r|json!({"section":r["section"],"status":r["status"]})).collect::<Vec<_>>()}));
            // A failed expansion never erases a valid preceding polar. Every attempt is retained on disk.
            if rows.is_empty() {
                rows = result;
            } else {
                for row in result {
                    if let Some(old) = rows
                        .iter_mut()
                        .find(|r: &&mut Value| r["section"] == row["section"])
                    {
                        if row["success"] == true {
                            *old = row;
                        }
                    }
                }
            }
            if round == rounds
                || !needs_expansion(
                    &rows,
                    &physical,
                    scenario["kind"].as_str().unwrap_or("cruise"),
                )
            {
                break;
            }
            let half = physical["alpha_halfwidth_deg"].as_f64().unwrap_or(3.0);
            let limit = cfg["adaptive_sweep"]["max_halfwidth_deg"]
                .as_f64()
                .unwrap_or(10.0);
            let next = (half
                * cfg["adaptive_sweep"]["expand_factor"]
                    .as_f64()
                    .unwrap_or(1.5))
            .min(limit);
            if next <= half + 1e-8 {
                break;
            }
            physical["alpha_halfwidth_deg"] = json!(next);
            let mut n = ((2.0 * next / cfg["adaptive_sweep"]["step_deg"].as_f64().unwrap_or(0.5))
                .ceil() as u64
                + 1)
            .clamp(3, 81);
            if n % 2 == 0 {
                n = (n + 1).min(81);
            }
            physical["alpha_points"] = json!(n);
        }
        for row in &mut rows {
            row["study"] = scenario.clone();
            row["study"]["kind"] = json!(scenario["kind"].as_str().unwrap_or("cruise"));
            row["study_config"] = physical.clone();
            row["sweep_attempts"] = json!(history);
        }
        evaluated.push(rows);
    }
    let primary_index = scenarios
        .iter()
        .position(|c| c["kind"] != "low_speed")
        .unwrap_or(0);
    let mut primary = evaluated.get(primary_index).cloned().unwrap_or_default();
    for row in &mut primary {
        let section = row["section"].clone();
        let mut cases = vec![];
        for items in &evaluated {
            if let Some(r) = items.iter().find(|r| r["section"] == section) {
                let mut r = r.clone();
                r.as_object_mut().map(|m| m.remove("study_config"));
                cases.push(r);
            }
        }
        row["studies"] = json!(cases);
        enrich(row, cfg);
    }
    service::save(
        &dir.join("study_summaries")
            .join(format!("{}.json", engine::safe_name(profile))),
        &json!(primary),
    )?;
    Ok(primary)
}

fn derive(row: &mut Value, cfg: &Value) {
    let section = row["section"].as_str().unwrap_or("root").to_owned();
    let pts = row["polar"]["points"]
        .as_array()
        .cloned()
        .unwrap_or_default();
    let derived = aero_metrics::derive_metrics(
        cfg,
        &section,
        &pts,
        row["polar"]["design_alpha_deg"].as_f64(),
    );
    if !row["metrics"].is_object() {
        row["metrics"] = json!({});
    }
    let original = row["metrics"].clone();
    if let Some(m) = derived.as_object() {
        for (k, v) in m {
            if pts.is_empty() {
                let aliases: &[&str] = match k.as_str() {
                    "efficiency" | "ld_max" => &["ld_max", "efficiency", "ldmax", "ld"],
                    "cd_min" => &["cd_min", "cdmin"],
                    "cl_max_sampled" => &["cl_max_sampled", "clmax", "cl_max"],
                    _ => &[],
                };
                if let Some(n) = aliases.iter().find_map(|key| original[*key].as_f64()) {
                    row["metrics"][k] = json!(n);
                    continue;
                }
            }
            row["metrics"][k] = v.clone();
        }
    }
    let fraction = if pts.is_empty() {
        row["metrics"]["valid_fraction"].as_f64().or_else(|| {
            row["metrics"]["valid_points"]
                .as_f64()
                .zip(row["metrics"]["attempted_points"].as_f64())
                .filter(|(_, n)| *n > 0.)
                .map(|(v, n)| v / n)
        })
    } else {
        Some(pts.iter().filter(|p| p["converged"] == true).count() as f64 / pts.len() as f64)
    };
    row["metrics"]["valid_fraction"] = json!(fraction);
    row["quality"] = json!({"scope":"2D section proxy","target_status":row["metrics"]["target_status"],"minimum_cd_at_boundary":row["metrics"]["minimum_cd_at_boundary"],"maximum_cl_at_boundary":row["metrics"]["maximum_cl_at_boundary"],"numerical_lift_peak_bracketed":row["metrics"]["numerical_lift_peak_bracketed"],"stall_confirmed":false,"effective_aerodynamic_chord_m":row["geometry"]["effective_aerodynamic_chord_m"],"section_cm_available":row["metrics"]["cm_abs_at_target"].is_number()});
}
/// Recompute only derived quantities from stored evidence; never invokes MSES.
pub fn enrich(row: &mut Value, cfg: &Value) {
    let primary_cfg = if row["study"].is_object() {
        condition_config(cfg, &row["study"])
    } else {
        cfg.clone()
    };
    derive(row, &primary_cfg);
    let mut cases = row["studies"].as_array().cloned().unwrap_or_default();
    for case in &mut cases {
        let saved = case["study"].clone();
        let current = cfg["conditions"]
            .as_array()
            .and_then(|cs| cs.iter().find(|c| c["id"] == saved["id"]))
            .cloned()
            .unwrap_or(saved);
        case["study"] = current.clone();
        let mut physical = condition_config(cfg, &current);
        if cfg["section"] == "wingtip" {
            physical["section"] = json!("tip");
        }
        derive(case, &physical);
    }
    if cases.is_empty() {
        let mut c = row.clone();
        c.as_object_mut().map(|o| {
            o.remove("studies");
            o.remove("validation");
        });
        c["study"] = json!({"id":"primary","kind":"cruise","weight":1.0,"required":true});
        cases.push(c);
    }
    let mut cd = 0.;
    let mut ld = 0.;
    let mut weight = 0.;
    let mut cruise = vec![];
    let mut all_required = true;
    let mut lowspeed = vec![];
    let mut low_seen = false;
    let mut low_complete = true;
    let mut required_success = true;
    for case in &cases {
        let required = case["study"]["required"].as_bool().unwrap_or(true);
        if case["study"]["kind"] == "low_speed" {
            low_seen = true;
            if case["success"] == true && case["metrics"]["numerical_lift_peak_bracketed"] == true {
                if let Some(cl) = case["metrics"]["cl_max_sampled"].as_f64() {
                    lowspeed.push(cl);
                } else if required {
                    low_complete = false;
                }
            } else if required {
                low_complete = false;
            }
            if required && case["success"] != true {
                required_success = false;
            }
            continue;
        }
        let pair = case["metrics"]["cd_at_target"]
            .as_f64()
            .zip(case["metrics"]["ld_at_target"].as_f64())
            .filter(|(c, l)| *c > 0. && c.is_finite() && l.is_finite());
        if case["success"] == true && case["metrics"]["target_metrics_valid"] == true {
            if let Some((c, l)) = pair {
                let w = case["study"]["weight"].as_f64().unwrap_or(1.);
                cd += w * c;
                ld += w * l;
                weight += w;
                cruise.push((c, w));
            } else if required {
                all_required = false;
            }
        } else if required {
            all_required = false;
        }
    }
    let complete = all_required && weight > 0.0;
    row["metrics"]["mission_complete"] = json!(complete);
    row["metrics"]["mission_cd"] = if complete {
        json!(cd / weight)
    } else {
        Value::Null
    };
    row["metrics"]["mission_ld"] = if complete {
        json!(ld / weight)
    } else {
        Value::Null
    };
    row["metrics"]["robustness"] = if complete && cruise.len() >= 2 {
        let mean = cd / weight;
        let variance = cruise
            .iter()
            .map(|(c, w)| w * (c - mean).powi(2))
            .sum::<f64>()
            / weight;
        json!(1.0 / (1.0 + variance.sqrt() / mean))
    } else {
        Value::Null
    };
    let low_valid = low_seen && low_complete && !lowspeed.is_empty();
    row["metrics"]["low_speed_cl_max"] = if low_valid {
        lowspeed
            .iter()
            .copied()
            .reduce(f64::min)
            .map_or(Value::Null, |v| json!(v))
    } else {
        Value::Null
    };
    row["metrics"]["low_speed_case_verified"] = json!(low_valid);
    row["metrics"]["low_speed_numerical_peak_bracketed"] = json!(low_valid);
    row["studies"] = json!(cases);
    if cfg["comparison_mode"] == "target" {
        row["target_requirement_met"] = json!(
            row["metrics"]["target_metrics_valid"] == true && all_required && required_success
        );
    }
}

pub fn validate_finalist(
    cfg: &Value,
    profile: &str,
    dir: &Path,
    cancel: &AtomicBool,
    baseline: &[Value],
) -> Result<Vec<Value>, String> {
    let mut refined_cfg = cfg.clone();
    refined_cfg["adaptive_sweep"]["enabled"] = json!(false);
    let half = cfg["alpha_halfwidth_deg"].as_f64().unwrap_or(3.0);
    let mut points = ((half * 2.0 / cfg["refinement"]["alpha_step_deg"].as_f64().unwrap_or(0.25))
        .ceil() as u64
        + 1)
    .clamp(3, 81);
    if points % 2 == 0 {
        points = (points + 1).min(81);
    }
    refined_cfg["alpha_points"] = json!(points);
    refined_cfg["mset_n"] = cfg["refinement"]["mset_n"].clone();
    let mut trials = vec![];
    for (i, ncrit) in cfg["refinement"]["n_crit_values"]
        .as_array()
        .unwrap_or(&vec![json!(9.0)])
        .iter()
        .enumerate()
    {
        if cancel.load(Ordering::Relaxed) {
            break;
        }
        refined_cfg["n_crit"] = ncrit.clone();
        let mut cs = conditions(&refined_cfg);
        for c in &mut cs {
            let own_half = c["alpha_halfwidth_deg"].as_f64().unwrap_or(half);
            let own_previous = c["alpha_points"]
                .as_u64()
                .unwrap_or(cfg["alpha_points"].as_u64().unwrap_or(13));
            let mut own_points = ((2. * own_half
                / cfg["refinement"]["alpha_step_deg"].as_f64().unwrap_or(0.25))
            .ceil() as u64
                + 1)
            .max(own_previous)
            .clamp(3, 81);
            if own_points % 2 == 0 {
                own_points = (own_points + 1).min(81);
            }
            c["alpha_points"] = json!(own_points);
            c["n_crit"] = ncrit.clone();
            c["mset_n"] = cfg["refinement"]["mset_n"].clone();
        }
        refined_cfg["conditions"] = json!(cs);
        let rows = run(
            &refined_cfg,
            profile,
            &dir.join("refinement").join(format!("trial_{i}")),
            cancel,
        )?;
        trials.push(json!({"n_crit":ncrit,"rows":rows}));
    }
    let mut out = baseline.to_vec();
    for row in &mut out {
        let section = row["section"].clone();
        let original = row["metrics"]["cd_at_target"].as_f64();
        let mut errors = vec![];
        let mut complete = true;
        for trial in &trials {
            let r = trial["rows"]
                .as_array()
                .and_then(|rows| rows.iter().find(|r| r["section"] == section));
            if let Some(r) = r.filter(|r| r["success"] == true) {
                if let Some((a, b)) = original
                    .zip(r["metrics"]["cd_at_target"].as_f64())
                    .filter(|(a, _)| *a > 0.)
                {
                    errors.push((b - a).abs() / a);
                } else {
                    complete = false;
                }
            } else {
                complete = false;
            }
        }
        let worst = errors.iter().copied().reduce(f64::max);
        row["validation"] = json!({"method":"finer alpha sampling + changed MSET grid + declared Ncrit cases","complete":complete&&!trials.is_empty(),"max_relative_cd_change":worst,"within_tolerance":complete&&worst.is_some_and(|e|e<=cfg["refinement"]["relative_tolerance"].as_f64().unwrap_or(0.05)),"tolerance":cfg["refinement"]["relative_tolerance"],"trials":trials,"note":"The initial ranking metrics are retained; refinement evidence is reported separately and is not experimental validation."});
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;
    fn case(id: &str, kind: &str, cd: f64, cl: f64) -> Value {
        json!({"section":"root","success":true,"study":{"id":id,"kind":kind,"weight":1.0},"polar":{"design_alpha_deg":0.5,"points":[{"alpha_deg":0.,"cl":cl-0.1,"cd":cd,"converged":true},{"alpha_deg":1.,"cl":cl+0.1,"cd":cd,"converged":true}]}})
    }
    #[test]
    fn all_required_cases_must_cover_the_target() {
        let mut row = case("one", "cruise", 0.01, 0.5);
        row["studies"] = json!([
            case("one", "cruise", 0.01, 0.5),
            case("two", "cruise", 0.02, 0.5)
        ]);
        enrich(
            &mut row,
            &json!({"cl_targets":{"root":0.5},"comparison_mode":"target"}),
        );
        assert_eq!(row["metrics"]["mission_complete"], true);
        assert!((row["metrics"]["mission_cd"].as_f64().unwrap() - 0.015).abs() < 1e-8);
        assert!(row["metrics"]["robustness"].as_f64().unwrap() < 1.);
        row["studies"][1]["success"] = json!(false);
        enrich(&mut row, &json!({"cl_targets":{"root":0.5}}));
        assert_eq!(row["metrics"]["mission_cd"], Value::Null);
    }
    #[test]
    fn cruise_maximum_never_becomes_low_speed_stall() {
        let mut row = case("one", "cruise", 0.01, 0.5);
        enrich(&mut row, &json!({"cl_targets":{"root":0.5}}));
        assert!(row["metrics"]["low_speed_cl_max"].is_null());
        assert_eq!(row["metrics"]["low_speed_case_verified"], false);
    }
    #[test]
    fn every_required_low_speed_case_needs_a_bracketed_peak() {
        let mut low = case("slow", "low_speed", 0.01, 0.5);
        low["polar"]["points"] = json!([{"alpha_deg":0.,"cl":0.5,"cd":0.01,"converged":true},{"alpha_deg":1.,"cl":0.8,"cd":0.02,"converged":true},{"alpha_deg":2.,"cl":0.7,"cd":0.03,"converged":true}]);
        low["metrics"] = json!({"cl_max_sampled":0.8});
        let mut failed = low.clone();
        failed["study"]["id"] = json!("slow_failed");
        failed["success"] = json!(false);
        let mut row = case("main", "cruise", 0.01, 0.5);
        row["studies"] = json!([case("main", "cruise", 0.01, 0.5), low, failed]);
        enrich(
            &mut row,
            &json!({"cl_targets":{"root":0.5},"comparison_mode":"target"}),
        );
        assert!(row["metrics"]["low_speed_cl_max"].is_null());
        assert_eq!(row["metrics"]["low_speed_case_verified"], false);
        assert_eq!(row["target_requirement_met"], false);
    }
}
