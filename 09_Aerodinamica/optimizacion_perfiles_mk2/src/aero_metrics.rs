//! Derived section metrics from saved requested samples. No solver calls, no
//! extrapolation, and no interpolation across a failed requested sample.
use serde_json::{json, Value};

#[derive(Clone, Copy)]
struct Point {
    index: usize,
    alpha: f64,
    requested: f64,
    cl: f64,
    cd: f64,
    cdw: Option<f64>,
    cm: Option<f64>,
}

fn finite(value: Option<&Value>) -> Option<f64> {
    value.and_then(Value::as_f64).filter(|v| v.is_finite())
}
fn point(value: &Value, index: usize) -> Option<Point> {
    if value.get("converged").and_then(Value::as_bool) == Some(false)
        || !(value.get("converged").and_then(Value::as_bool) == Some(true)
            || value.get("status").and_then(Value::as_str) == Some("converged"))
    {
        return None;
    }
    let alpha = finite(value.get("alpha_deg"))?;
    let cl = finite(value.get("cl"))?;
    let cd = finite(value.get("cd")).filter(|v| *v > 0.0)?;
    if !(cl / cd).is_finite() {
        return None;
    }
    Some(Point {
        index,
        alpha,
        requested: finite(value.get("requested_alpha_deg")).unwrap_or(alpha),
        cl,
        cd,
        cdw: finite(value.get("cdw")).or_else(|| finite(value.get("wave_cd"))),
        cm: finite(value.get("cm")),
    })
}
fn optional_lerp(a: Option<f64>, b: Option<f64>, t: f64) -> Option<f64> {
    a.zip(b)
        .map(|(a, b)| a + (b - a) * t)
        .filter(|x| x.is_finite())
}

#[derive(Clone, Copy)]
struct Target {
    alpha: f64,
    cd: f64,
    cdw: Option<f64>,
    cm: Option<f64>,
    left: usize,
    right: usize,
    slope: Option<f64>,
    exact: bool,
}

fn target_at_cl(points: &[Option<Point>], target: f64) -> (Option<Target>, &'static str) {
    let mut matches = Vec::<Target>::new();
    for p in points.iter().flatten() {
        if (p.cl - target).abs() <= 1e-9 {
            matches.push(Target {
                alpha: p.alpha,
                cd: p.cd,
                cdw: p.cdw,
                cm: p.cm,
                left: p.index,
                right: p.index,
                slope: None,
                exact: true,
            });
        }
    }
    for pair in points.windows(2) {
        let (Some(a), Some(b)) = (pair[0], pair[1]) else {
            continue;
        };
        if b.alpha <= a.alpha
            || (a.cl - b.cl).abs() < 1e-12
            || (target - a.cl) * (target - b.cl) >= 0.0
        {
            continue;
        }
        let t = (target - a.cl) / (b.cl - a.cl);
        matches.push(Target {
            alpha: a.alpha + (b.alpha - a.alpha) * t,
            cd: a.cd + (b.cd - a.cd) * t,
            cdw: optional_lerp(a.cdw, b.cdw, t),
            cm: optional_lerp(a.cm, b.cm, t),
            left: a.index,
            right: b.index,
            slope: Some((b.cl - a.cl) / (b.alpha - a.alpha)),
            exact: false,
        });
    }
    if matches.len() > 1 {
        return (None, "ambiguous_branches");
    }
    if let Some(found) = matches.first().copied() {
        if found.slope.is_some_and(|s| s <= 0.0) {
            return (None, "descending_branch_only");
        }
        return (
            Some(found),
            if found.exact {
                "exact_sample"
            } else {
                "interpolated"
            },
        );
    }
    let bounds = points
        .iter()
        .flatten()
        .map(|p| p.cl)
        .fold(None::<(f64, f64)>, |range, x| {
            Some(range.map_or((x, x), |(a, b)| (a.min(x), b.max(x))))
        });
    match bounds {
        None => (None, "no_valid_points"),
        Some((low, high)) if target >= low && target <= high => (None, "gap_in_convergence"),
        _ => (None, "out_of_range"),
    }
}

fn adjacent_slope(points: &[Option<Point>], alpha: f64) -> Option<(f64, Vec<usize>)> {
    let center = points
        .iter()
        .flatten()
        .min_by(|a, b| (a.alpha - alpha).abs().total_cmp(&(b.alpha - alpha).abs()))?;
    let i = center.index;
    if i > 0 && i + 1 < points.len() {
        if let (Some(a), Some(b), Some(c)) = (points[i - 1], points[i], points[i + 1]) {
            if a.alpha < b.alpha && b.alpha < c.alpha {
                return Some((
                    (c.cl - a.cl) / (c.alpha - a.alpha),
                    vec![a.index, b.index, c.index],
                ));
            }
        }
    }
    let candidates: Vec<_> = points
        .windows(2)
        .filter_map(|pair| {
            let (Some(a), Some(b)) = (pair[0], pair[1]) else {
                return None;
            };
            (b.alpha > a.alpha).then_some((
                (b.cl - a.cl) / (b.alpha - a.alpha),
                vec![a.index, b.index],
                ((a.alpha + b.alpha) / 2.0 - alpha).abs(),
            ))
        })
        .collect();
    candidates
        .into_iter()
        .min_by(|a, b| a.2.total_cmp(&b.2))
        .map(|(s, indices, _)| (s, indices))
}

fn contiguous_bounds(points: &[Option<Point>], target: Target) -> Option<(f64, f64)> {
    let mut low = target.left;
    let mut high = target.right;
    while low > 0 {
        match (points[low - 1], points[low]) {
            (Some(a), Some(b)) if a.alpha < b.alpha => low -= 1,
            _ => break,
        }
    }
    while high + 1 < points.len() {
        match (points[high], points[high + 1]) {
            (Some(a), Some(b)) if a.alpha < b.alpha => high += 1,
            _ => break,
        }
    }
    Some((points[low]?.alpha, points[high]?.alpha))
}

/// Independent post-processing contract used by the runner and saved-case replay.
/// `cl_targets.{section}` takes precedence over scalar `target_cl`. A CL target is
/// never inferred from the whole-aircraft CL. Missing Cm remains unavailable.
pub fn derive_metrics(
    config: &Value,
    section: &str,
    samples: &[Value],
    design_alpha: Option<f64>,
) -> Value {
    let points: Vec<_> = samples
        .iter()
        .enumerate()
        .map(|(i, v)| point(v, i))
        .collect();
    let configured = config
        .get("cl_targets")
        .and_then(|v| v.get(section))
        .or_else(|| config.get("target_cl"));
    let requested_target = finite(configured);
    let (target, target_status) = match configured {
        None | Some(Value::Null) => (None, "not_configured"),
        Some(_) if requested_target.is_none() => (None, "invalid_target"),
        _ => target_at_cl(&points, requested_target.unwrap()),
    };
    let design = design_alpha.and_then(|a| {
        points
            .iter()
            .flatten()
            .find(|p| (p.requested - a).abs() <= 0.001)
            .copied()
    });
    let design_status = if design.is_some() {
        "exact_converged_sample"
    } else if design_alpha.is_some() {
        "not_converged_or_not_sampled"
    } else {
        "not_provided"
    };
    let anchor = target.map(|t| t.alpha).or_else(|| design.map(|p| p.alpha));
    let slope_data = if let Some(t) = target.filter(|t| !t.exact) {
        t.slope.map(|s| (s, vec![t.left, t.right]))
    } else {
        anchor.and_then(|alpha| adjacent_slope(&points, alpha))
    };
    let slope = slope_data.as_ref().map(|v| v.0).filter(|v| v.is_finite());
    let global_max = points.iter().flatten().map(|p| p.cl).reduce(f64::max);
    let minimum_cd = points.iter().flatten().map(|p| p.cd).reduce(f64::min);
    let ld_max = points
        .iter()
        .flatten()
        .map(|p| p.cl / p.cd)
        .reduce(f64::max);
    let valid_ends = points
        .iter()
        .flatten()
        .next()
        .zip(points.iter().flatten().last());
    let maximum_boundary = global_max
        .zip(valid_ends)
        .map(|(cl, (first, last))| (first.cl - cl).abs() < 1e-9 || (last.cl - cl).abs() < 1e-9);
    let minimum_boundary = minimum_cd
        .zip(valid_ends)
        .map(|(cd, (first, last))| (first.cd - cd).abs() < 1e-12 || (last.cd - cd).abs() < 1e-12);
    let drop = finite(config.get("lift_peak_min_drop"))
        .filter(|v| *v >= 0.0)
        .unwrap_or(0.005);
    let peak = points.windows(3).find_map(|triple| {
        let (Some(a), Some(b), Some(c)) = (triple[0], triple[1], triple[2]) else {
            return None;
        };
        (a.alpha < b.alpha
            && b.alpha < c.alpha
            && b.cl - a.cl > drop
            && b.cl - c.cl > drop
            && global_max.is_some_and(|m| (m - b.cl).abs() < 1e-9))
        .then_some((a, b, c))
    });
    let bracket=peak.map(|(a,b,c)|json!({"alpha_low_deg":a.alpha,"alpha_peak_sample_deg":b.alpha,"alpha_high_deg":c.alpha,
        "cl_peak_sample":b.cl,"indices":[a.index,b.index,c.index],"minimum_cl_drop":drop,
        "evidence":"Three adjacent requested samples converged; the sampled global CL maximum has lower converged CL on both sides. Numerical bracket only, not validated aerodynamic stall."}));
    let sampled_bounds = target.and_then(|t| contiguous_bounds(&points, t));
    let upper = target
        .zip(sampled_bounds)
        .map(|(t, (_, b))| (b - t.alpha).max(0.0));
    let lower = target
        .zip(sampled_bounds)
        .map(|(t, (a, _))| (t.alpha - a).max(0.0));
    let stall_margin = target
        .zip(peak)
        .and_then(|(t, (_, b, _))| (t.alpha <= b.alpha).then_some(b.alpha - t.alpha));
    let target_ok = target.is_some();
    json!({
        "cl_max_sampled":global_max,"cd_min":minimum_cd,"ld_max":ld_max,"efficiency":ld_max,
        "maximum_cl_at_boundary":maximum_boundary,"minimum_cd_at_boundary":minimum_boundary,
        "extrema_boundary_basis":"first or last converged sample; not evidence of stall or a global optimum",
        "cl_target":requested_target,"target_status":target_status,"target_interpolation_status":target_status,"common_cl_covered":target_ok,"target_metrics_valid":target_ok,
        "alpha_at_target_deg":target.map(|t|t.alpha),"cd_at_target":target.map(|t|t.cd),
        "ld_at_target":target.zip(requested_target).map(|(t,cl)|cl/t.cd),
        "wave_cd_at_target":target.and_then(|t|t.cdw).map(clip_wave),"cdw_at_target":target.and_then(|t|t.cdw).map(clip_wave),
        "cm_at_target":target.and_then(|t|t.cm),"cm_abs_at_target":target.and_then(|t|t.cm).map(f64::abs),
        "cm_availability":if points.iter().flatten().any(|p|p.cm.is_some()){"available_for_some_samples"}else{"not_exported_by_ALAS"},
        "target_evidence":target.map(|t|json!({"method":if t.exact{"exact converged requested sample"}else{"linear interpolation between adjacent converged requested samples"},
            "sample_indices":[t.left,t.right],"no_extrapolation":true,"does_not_bridge_failures":true})),
        "design_alpha_deg":design_alpha,"design_status":design_status,"design_cl":design.map(|p|p.cl),"design_cd":design.map(|p|p.cd),
        "design_ld":design.map(|p|p.cl/p.cd),"design_cdw":design.and_then(|p|p.cdw),"design_cm":design.and_then(|p|p.cm),
        "lift_slope":slope,"lift_slope_per_deg":slope,"lift_slope_per_rad":slope.map(|s|s*180.0/std::f64::consts::PI),
        "lift_slope_anchor_alpha_deg":anchor,"lift_slope_reference":if target.is_some(){"target CL"}else{"design sample"},
        "lift_slope_evidence":slope_data.map(|(_,indices)|json!({"method":"local secant or central secant over adjacent converged samples; not a validated linear lift range", "sample_indices":indices})),
        "sampled_alpha_upper_margin_deg":upper,"sampled_alpha_lower_margin_deg":lower,
        "sampled_alpha_margin_deg":upper.zip(lower).map(|(a,b)|a.min(b)),
        "sampled_margin_label":"Distance to the contiguous converged sampled alpha boundary; not stall margin",
        "numerical_lift_peak_bracketed":peak.is_some(),"numerical_lift_peak_bracket":bracket,
        "stall_margin_deg":stall_margin,"stall_margin_label":"Distance to a bracketed numerical CL peak sample, not a validated physical stall angle",
        "stall_margin_basis":if stall_margin.is_some(){Some("bracketed_estimate")}else{None},"sampled_margin_basis":"sampled_bound",
        "stall_confirmed":false,"cl_max_stall_confirmed":false,"physical_cl_max_validated":false,
        "cl_max_label":if peak.is_some(){"maximum converged sample with numerical lift-peak bracket"}else{"maximum converged sample"}
    })
}

/// La integración de MSES da ondas negativas del orden de 1e-6 sin choque: son redondeo.
const WAVE_ROUNDING: f64 = 2e-5;

fn clip_wave(cdw: f64) -> f64 {
    if (-WAVE_ROUNDING..0.0).contains(&cdw) {
        0.0
    } else {
        cdw
    }
}

#[cfg(test)]
mod clip_wave_tests {
    use super::clip_wave;

    #[test]
    fn rounding_is_clipped_and_real_values_are_kept() {
        assert_eq!(clip_wave(-5e-6), 0.0);
        assert_eq!(clip_wave(7e-4), 7e-4);
        assert_eq!(clip_wave(-1e-3), -1e-3);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn p(alpha: f64, cl: f64, cd: f64) -> Value {
        json!({"alpha_deg":alpha,"requested_alpha_deg":alpha,"cl":cl,"cd":cd,"cdw":cd/4.0,"converged":true})
    }
    #[test]
    fn interpolates_same_cl_and_optional_moment() {
        let mut a = p(0.0, 0.4, 0.008);
        a["cm"] = json!(-0.04);
        let mut b = p(2.0, 0.8, 0.016);
        b["cm"] = json!(-0.06);
        let r = derive_metrics(
            &json!({"cl_targets":{"root":0.6},"target_cl":0.7}),
            "root",
            &[a, b],
            Some(0.0),
        );
        assert_eq!(r["target_status"], "interpolated");
        assert!((r["cd_at_target"].as_f64().unwrap() - 0.012).abs() < 1e-12);
        assert!((r["ld_at_target"].as_f64().unwrap() - 50.0).abs() < 1e-12);
        assert!((r["cm_abs_at_target"].as_f64().unwrap() - 0.05).abs() < 1e-12);
        assert_eq!(r["lift_slope"], 0.2);
        assert_eq!(r["design_cl"], 0.4);
        assert!(r["stall_margin_deg"].is_null());
    }
    #[test]
    fn never_bridges_failure_or_extrapolates() {
        let points = [
            p(0.0, 0.4, 0.008),
            json!({"alpha_deg":1.0,"converged":false}),
            p(2.0, 0.8, 0.016),
        ];
        assert_eq!(
            derive_metrics(&json!({"target_cl":0.6}), "root", &points, None)["target_status"],
            "gap_in_convergence"
        );
        assert_eq!(
            derive_metrics(&json!({"target_cl":1.0}), "root", &points, None)["target_status"],
            "out_of_range"
        );
    }
    #[test]
    fn missing_moment_is_unavailable_and_peak_needs_converged_falling_lift() {
        let points = [p(0.0, 0.4, 0.008), p(1.0, 0.8, 0.016), p(2.0, 0.7, 0.03)];
        let r = derive_metrics(&json!({"target_cl":0.6}), "root", &points, Some(1.0));
        assert_eq!(r["numerical_lift_peak_bracketed"], true);
        assert!((r["stall_margin_deg"].as_f64().unwrap() - 0.5).abs() < 1e-12);
        assert_eq!(r["stall_confirmed"], false);
        assert!(r["cm_at_target"].is_null());
        let failed = [
            p(0.0, 0.4, 0.008),
            p(1.0, 0.8, 0.016),
            json!({"alpha_deg":2.0,"converged":false}),
        ];
        let r = derive_metrics(&json!({"target_cl":0.6}), "root", &failed, Some(1.0));
        assert_eq!(r["numerical_lift_peak_bracketed"], false);
        assert!(r["stall_margin_deg"].is_null());
    }
    #[test]
    fn ambiguous_post_peak_branches_are_not_arbitrarily_ranked() {
        let r = derive_metrics(
            &json!({"target_cl":0.75}),
            "tip",
            &[p(0.0, 0.4, 0.008), p(1.0, 0.8, 0.016), p(2.0, 0.7, 0.03)],
            None,
        );
        assert_eq!(r["target_status"], "ambiguous_branches");
        assert!(r["ld_at_target"].is_null());
    }
    #[test]
    fn sampled_endpoint_does_not_claim_peak_or_physical_stall() {
        let r = derive_metrics(
            &json!({}),
            "root",
            &[p(0.0, 0.4, 0.008), p(1.0, 0.8, 0.016), p(2.0, 1.0, 0.03)],
            Some(1.0),
        );
        assert_eq!(r["target_status"], "not_configured");
        assert_eq!(r["numerical_lift_peak_bracketed"], false);
        assert_eq!(r["design_cl"], 0.8);
        assert!(r["cm_at_target"].is_null());
    }
}
