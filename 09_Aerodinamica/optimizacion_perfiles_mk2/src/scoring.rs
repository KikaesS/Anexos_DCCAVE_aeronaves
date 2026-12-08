//! Pure re-scoring of saved section results. No solver, filesystem or network calls.
//! The same condition and sweep must be used for every member of a cohort.

use serde_json::{json, Map, Value};
use std::collections::BTreeSet;

const COUNT: usize = 14;
const NAMES: [&str; COUNT] = [
    "efficiency",
    "cd_min",
    "cl_max_sampled",
    "cd_at_target",
    "ld_at_target",
    "cm_abs_at_target",
    "lift_slope",
    "wave_cd_at_target",
    "stall_margin_deg",
    "valid_fraction",
    "mission_cd",
    "mission_ld",
    "low_speed_cl_max",
    "robustness",
];
const MINIMIZE: [bool; COUNT] = [
    false, true, false, true, false, true, false, true, false, false, true, false, false, false,
];
const ALLOW_ZERO: [bool; COUNT] = [
    false, false, false, false, false, true, false, true, true, true, false, false, false, false,
];

/// Ordered, machine-readable criterion registry. Canonical weights are fractions.
pub fn criteria() -> Value {
    let labels = [
        "L/D máximo muestreado",
        "CD mínimo muestreado",
        "CL máximo muestreado",
        "CD al CL objetivo",
        "L/D al CL objetivo",
        "|Cm| al CL objetivo",
        "Pendiente de sustentación",
        "CD de onda al CL objetivo",
        "Margen al pico numérico de CL",
        "Fracción convergida",
        "CD medio de misión",
        "L/D medio de misión",
        "CL máximo numérico de baja velocidad",
        "Consistencia de CD entre condiciones",
    ];
    let requires = ["finite converged CL/CD samples", "finite converged CL/CD samples", "sampled maximum, not physical stall",
        "target_metrics_valid=true; converged enclosing target bracket, no extrapolation",
        "target_metrics_valid=true; converged enclosing target bracket, no extrapolation",
        "target_metrics_valid=true and actual moment output; never substitute CL/CD",
        "finite local slope from adjacent converged samples; unit 1/deg, not a validated attached-flow linear range",
        "target_metrics_valid=true and actual wave-drag output",
        "numerical_lift_peak_bracketed=true; bracketed_estimate only, not a physical stall margin",
        "usable converged points / requested points",
        "mission_complete=true; weighted mean CD at target over all required cruise conditions",
        "mission_complete=true; weighted mean L/D at target over all required cruise conditions",
        "low_speed_case_verified=true and low_speed_numerical_peak_bracketed=true; configured low_speed case, not physical stall",
        "mission_complete=true; 1/(1+CV of CD_at_target across declared cruise conditions); consistency, not confidence"];
    Value::Array(
        (0..COUNT)
            .map(|i| {
                json!({"key":NAMES[i],"order":i,"label":labels[i],
        "direction":if MINIMIZE[i]{"min"}else{"max"},"higher_is_better":!MINIMIZE[i],
        "unit":if i==6{"1/deg"}else if i==8{"deg"}else{"dimensionless"},
        "requires":requires[i],"minimum":0.0,"minimum_inclusive":ALLOW_ZERO[i],
        "maximum":if i==9||i==13{Some(1.0)}else{None},
        "default_weight":if i==0{0.5}else if i==1||i==2{0.25}else{0.0}})
            })
            .collect(),
    )
}

fn number(value: &Value) -> Option<f64> {
    value.as_f64().filter(|x| x.is_finite())
}
fn first<'a>(value: &'a Value, keys: &[&str]) -> Option<&'a Value> {
    keys.iter().find_map(|key| value.get(*key))
}
fn metric_index(key: &str) -> Option<usize> {
    match key {
        "ld_max" | "ldmax" | "ld" | "efficiency" | "l_d" => Some(0),
        "cd_min" | "cdmin" => Some(1),
        "cl_max_sampled" | "cl_max" | "clmax" => Some(2),
        _ => NAMES.iter().position(|name| *name == key),
    }
}
fn metric(source: &Value, index: usize) -> Option<f64> {
    let keys: &[&str] = match index {
        0 => &["ld_max", "efficiency", "ldmax", "ld", "l_d"],
        1 => &["cd_min", "cdmin"],
        2 => &["cl_max_sampled", "cl_max", "clmax"],
        _ => return source.get(NAMES[index]).and_then(number),
    };
    first(source, keys).and_then(number)
}
fn messages(value: Option<&Value>) -> Vec<String> {
    match value {
        Some(Value::String(text)) => vec![text.clone()],
        Some(Value::Array(items)) => items
            .iter()
            .filter_map(Value::as_str)
            .map(str::to_owned)
            .collect(),
        _ => Vec::new(),
    }
}
fn count(source: &Value, keys: &[&str]) -> Option<u64> {
    first(source, keys).and_then(Value::as_u64)
}
fn stall_bracketed(source: &Value) -> bool {
    source
        .get("cl_max_stall_confirmed")
        .and_then(Value::as_bool)
        == Some(true)
        || source.get("stall_bracketed").and_then(Value::as_bool) == Some(true)
}
fn push_unique(items: &mut Vec<String>, message: String) {
    if !items.contains(&message) {
        items.push(message);
    }
}

/// Summarize explicitly converged, finite CL/CD pairs with strictly positive CD.
///
/// The result's CL maximum is always the largest converged sample. A failed point
/// or sweep endpoint never establishes stall. A caller with separate bracket
/// evidence can add `stall_bracketed=true` to its stored metrics afterwards.
pub fn metrics(points: &[Value]) -> Value {
    let mut pairs: Vec<(f64, f64)> = Vec::new();
    for point in points {
        let flag = point.get("converged").and_then(Value::as_bool);
        let status = point.get("status").and_then(Value::as_str).unwrap_or("");
        if flag == Some(false) || !(flag == Some(true) || status.eq_ignore_ascii_case("converged"))
        {
            continue;
        }
        if let (Some(cl), Some(cd)) = (
            first(point, &["cl", "CL"]).and_then(number),
            first(point, &["cd", "CD"]).and_then(number),
        ) {
            if cd > 0.0 && (cl / cd).is_finite() {
                pairs.push((cl, cd));
            }
        }
    }
    let mut warnings = Vec::new();
    if pairs.len() != points.len() {
        warnings.push(format!(
            "{} of {} samples were not usable converged CL/CD pairs",
            points.len() - pairs.len(),
            points.len()
        ));
    }
    let ld = pairs.iter().map(|(cl, cd)| cl / cd).reduce(f64::max);
    let cd = pairs.iter().map(|(_, cd)| *cd).reduce(f64::min);
    let cl = pairs.iter().map(|(cl, _)| *cl).reduce(f64::max);
    json!({"efficiency":ld,"ld_max":ld,"cd_min":cd,"cl_max_sampled":cl,
        "success":!pairs.is_empty(),"valid_points":pairs.len(),"converged_points":pairs.len(),
        "valid_fraction":if points.is_empty(){0.0}else{pairs.len() as f64/points.len() as f64},
        "total_points":points.len(),"attempted_points":points.len(),"stall_bracketed":false,
        "cl_max_stall_confirmed":false,"cl_max_label":"maximum converged sample","warnings":warnings})
}

fn weights(config: &Value) -> Result<[f64; COUNT], String> {
    let Some(value) = config.get("weights") else {
        let mut values = [0.0; COUNT];
        values[0] = 0.5;
        values[1] = 0.25;
        values[2] = 0.25;
        return Ok(values);
    };
    let object = value.as_object().ok_or("weights must be an object")?;
    let mut values = [0.0; COUNT];
    let mut seen = [false; COUNT];
    for (key, value) in object {
        let index = metric_index(key).ok_or_else(|| format!("unknown metric weight: {key}"))?;
        if seen[index] {
            return Err(format!("duplicate aliases for metric: {}", NAMES[index]));
        }
        seen[index] = true;
        let n = number(value)
            .filter(|x| *x >= 0.0)
            .ok_or_else(|| format!("weight for {key} must be finite and nonnegative"))?;
        values[index] = n;
    }
    let total: f64 = values.iter().sum();
    if !total.is_finite() || total <= 0.0 {
        return Err(
            "at least one finite positive weight is required and the sum must be finite".into(),
        );
    }
    Ok(values.map(|x| x / total))
}

/// Validate aliases and return all canonical normalized weights, including zeros.
pub fn normalized_weights(config: &Value) -> Result<Value, String> {
    let weights = weights(config)?;
    Ok(Value::Object(
        NAMES
            .iter()
            .enumerate()
            .map(|(i, key)| (key.to_string(), json!(weights[i])))
            .collect(),
    ))
}

fn qualified(source: &Value, index: usize) -> Result<(), String> {
    let flag = |key: &str| source.get(key).and_then(Value::as_bool) == Some(true);
    if [3, 4, 5, 7].contains(&index) && !flag("target_metrics_valid") {
        return Err(format!(
            "{} requires target_metrics_valid=true and actual target data",
            NAMES[index]
        ));
    }
    if index == 8 {
        let basis = source
            .get("stall_margin_basis")
            .and_then(Value::as_str)
            .unwrap_or("bracketed_estimate");
        if !flag("numerical_lift_peak_bracketed") || basis != "bracketed_estimate" {
            return Err("stall_margin_deg requires a bracketed numerical lift peak; a sampled endpoint is not a stall margin".into());
        }
    }
    if index == 12
        && !(flag("low_speed_case_verified") && flag("low_speed_numerical_peak_bracketed"))
    {
        return Err(
            "low_speed_cl_max requires a verified low_speed case and bracketed numerical peak"
                .into(),
        );
    }
    if [10, 11, 13].contains(&index) && !flag("mission_complete") {
        return Err(format!(
            "{} requires mission_complete=true for all required cruise conditions",
            NAMES[index]
        ));
    }
    Ok(())
}

fn valid_domain(value: f64, index: usize) -> bool {
    (if ALLOW_ZERO[index] {
        value >= 0.0
    } else {
        value > 0.0
    }) && (!(index == 9 || index == 13) || value <= 1.0)
}

fn constraints(config: &Value) -> Result<Vec<(usize, Option<f64>, Option<f64>)>, String> {
    let Some(value) = config.get("ranking_constraints") else {
        return Ok(vec![]);
    };
    let object = value
        .as_object()
        .ok_or("ranking_constraints must be an object of metric:{min,max}")?;
    let mut result = vec![];
    let mut seen = BTreeSet::new();
    for (key, range) in object {
        let index =
            metric_index(key).ok_or_else(|| format!("unknown constrained metric: {key}"))?;
        if !seen.insert(index) {
            return Err(format!("duplicate constraint aliases for {}", NAMES[index]));
        }
        let fields = range
            .as_object()
            .ok_or_else(|| format!("constraint for {key} must be an object"))?;
        if fields.keys().any(|key| key != "min" && key != "max") {
            return Err(format!("constraint for {key} supports min/max only"));
        }
        let parse = |key: &str| -> Result<Option<f64>, String> {
            match fields.get(key) {
                None | Some(Value::Null) => Ok(None),
                Some(v) => number(v)
                    .map(Some)
                    .ok_or_else(|| format!("constraint {key} for {} must be finite", NAMES[index])),
            }
        };
        let low = parse("min")?;
        let high = parse("max")?;
        if low.is_none() && high.is_none() {
            return Err(format!("constraint for {key} needs min or max"));
        }
        if matches!((low,high),(Some(a),Some(b))if a>b) {
            return Err(format!("constraint minimum exceeds maximum for {key}"));
        }
        result.push((index, low, high));
    }
    Ok(result)
}

fn quantile(ordered: &[f64], probability: f64) -> f64 {
    let index = (ordered.len() - 1) as f64 * probability;
    let lower = index.floor() as usize;
    let upper = index.ceil() as usize;
    let fraction = index - lower as f64;
    ordered[lower] * (1.0 - fraction) + ordered[upper] * fraction
}

struct Row {
    record: Value,
    id: String,
    values: [Option<f64>; COUNT],
    active_values: [f64; COUNT],
    valid: bool,
    status: &'static str,
    errors: Vec<String>,
    warnings: Vec<String>,
    normalized: [Option<f64>; COUNT],
    score: Option<f64>,
    rank: Option<usize>,
    pareto: Option<bool>,
    provisional: bool,
}

fn dominates(a: &Row, b: &Row, active: &[usize]) -> bool {
    let mut better = false;
    for &i in active {
        let (left, right) = (a.active_values[i], b.active_values[i]);
        if MINIMIZE[i] {
            if left > right {
                return false;
            }
            better |= left < right;
        } else {
            if left < right {
                return false;
            }
            better |= left > right;
        }
    }
    better
}

fn failure(message: String) -> Value {
    json!({"ok":false,"error":message,"rows":[],"bounds":{},"weights":{}})
}

/// Rank one aircraft section's saved results with editable weights.
///
/// Returns JSON audit data including rows, normalized weights, bounds and Pareto
/// flags. Invalid/excluded/failed evaluations remain visible with a null score.
/// Provisional eligibility is preserved and cannot become `recommended=true`.
/// Errors in user configuration return `{ok:false,error,rows:[]}`, not a panic.
pub fn rank(records: &[Value], config: &Value) -> Value {
    match rank_impl(records, config) {
        Ok(value) => value,
        Err(message) => failure(message),
    }
}

fn rank_impl(records: &[Value], config: &Value) -> Result<Value, String> {
    let weights = weights(config)?;
    let active: Vec<usize> = (0..COUNT).filter(|&i| weights[i] > 0.0).collect();
    let constraints = constraints(config)?;
    let mode = first(config, &["normalization", "bounds_mode"])
        .and_then(Value::as_str)
        .unwrap_or("robust");
    let mode = match mode {
        "fixed" => "fixed",
        "robust" => "robust",
        "cohort" | "minmax" | "min_max" => "cohort",
        _ => return Err("normalization must be fixed, robust, or cohort".into()),
    };
    let (low_q, high_q) = match config.get("robust_quantiles") {
        None => (0.05, 0.95),
        Some(Value::Array(values)) if values.len() == 2 => {
            let low = number(&values[0]).ok_or("robust quantiles must be numeric")?;
            let high = number(&values[1]).ok_or("robust quantiles must be numeric")?;
            (low, high)
        }
        _ => return Err("robust_quantiles must contain two values".into()),
    };
    if !(0.0 <= low_q && low_q < high_q && high_q <= 1.0) {
        return Err("robust quantiles must satisfy 0 <= low < high <= 1".into());
    }
    let mut rows: Vec<Row> = Vec::new();
    let mut identifiers = BTreeSet::new();
    let mut sections = BTreeSet::new();
    let mut conditions = BTreeSet::new();
    let mut missing_condition = false;
    for record in records {
        let id = first(record, &["airfoil_id", "profile", "id", "name"])
            .and_then(Value::as_str)
            .filter(|s| !s.trim().is_empty())
            .ok_or("each candidate needs a nonempty profile or airfoil_id")?
            .to_owned();
        if !identifiers.insert(id.clone()) {
            return Err(format!("duplicate profile in ranking cohort: {id}"));
        }
        let section = record.get("section").and_then(Value::as_str).unwrap_or("");
        if !section.is_empty() {
            sections.insert(section.to_owned());
        }
        let source = record
            .get("metrics")
            .filter(|x| x.is_object())
            .unwrap_or(record);
        let values = std::array::from_fn(|i| metric(source, i));
        let assessment = record.get("eligibility");
        let eligible = record
            .get("eligible")
            .map_or(true, |x| x.as_bool() == Some(true))
            && assessment
                .and_then(|e| e.get("eligible"))
                .map_or(true, |x| x.as_bool() == Some(true))
            && assessment
                .and_then(|e| e.get("decision"))
                .and_then(Value::as_str)
                != Some("excluded");
        let decision = assessment
            .and_then(|e| e.get("decision"))
            .and_then(Value::as_str)
            .unwrap_or("");
        // Absence of an assessment is unresolved application evidence too.
        let provisional = decision != "accepted"
            || record.get("provisional").and_then(Value::as_bool) == Some(true);
        let status = record
            .get("status")
            .and_then(Value::as_str)
            .unwrap_or("")
            .to_lowercase();
        let completed = status.is_empty()
            || [
                "completed",
                "success",
                "converged",
                "ranked",
                "ok",
                "partial",
            ]
            .contains(&status.as_str());
        let partial_gate = status != "partial"
            || record.get("success").and_then(Value::as_bool) == Some(true)
            || source.get("success").and_then(Value::as_bool) == Some(true);
        let success = completed
            && record
                .get("success")
                .map_or(true, |x| x.as_bool() == Some(true))
            && source
                .get("success")
                .map_or(true, |x| x.as_bool() == Some(true))
            && partial_gate
            && record
                .get("transition_model_valid")
                .and_then(Value::as_bool)
                != Some(false)
            && count(source, &["valid_points", "converged_points"]) != Some(0);
        let condition = first(record, &["condition_id"])
            .or_else(|| source.get("condition_id"))
            .and_then(Value::as_str)
            .unwrap_or("");
        if condition.is_empty() {
            missing_condition = true;
        } else if eligible && success {
            conditions.insert(condition.to_owned());
        }
        let mut errors = Vec::<String>::new();
        let mut warnings = messages(record.get("warnings"));
        for warning in messages(source.get("warnings"))
            .into_iter()
            .chain(messages(assessment.and_then(|e| e.get("warnings"))))
        {
            push_unique(&mut warnings, warning);
        }
        if !eligible {
            errors.push("candidate excluded by eligibility filter".into());
        }
        if !success {
            errors.push("solver evaluation failed, incomplete or had no usable samples".into());
        }
        for i in [1, 3, 7, 10] {
            if values[i].is_some_and(|value| !valid_domain(value, i)) {
                push_unique(
                    &mut errors,
                    format!(
                        "{} violates the positive/nonnegative drag requirement",
                        NAMES[i]
                    ),
                );
            }
        }
        for &i in &active {
            if values[i].is_none_or(|x| !valid_domain(x, i)) {
                errors.push(format!(
                    "{} is missing, nonfinite or outside its physical metric domain",
                    NAMES[i]
                ));
            }
            if let Err(error) = qualified(source, i) {
                push_unique(&mut errors, error);
            }
        }
        // A hard requirement is enforced even when its score weight is zero.
        for &(i, low, high) in &constraints {
            if let Err(error) = qualified(source, i) {
                push_unique(&mut errors, error);
            }
            match values[i] {
                None=>push_unique(&mut errors,format!("constraint requires missing metric {}",NAMES[i])),
                Some(value) if !valid_domain(value,i)=>push_unique(&mut errors,format!("constrained metric {} is outside its physical domain",NAMES[i])),
                Some(value) if low.is_some_and(|low|value<low)||high.is_some_and(|high|value>high)=>push_unique(&mut errors,format!("hard constraint failed for {}: value={value}, min={low:?}, max={high:?}",NAMES[i])),
                _=>(),
            }
        }
        let stall = stall_bracketed(source);
        if active.contains(&2) && !stall {
            push_unique(
                &mut warnings,
                "CL maximum is the maximum converged sample; stall was not confirmed".into(),
            );
        }
        if count(source, &["valid_points", "converged_points"]).is_some_and(|n| n < 3) {
            push_unique(
                &mut warnings,
                "fewer than three converged samples; extrema depend strongly on sweep coverage"
                    .into(),
            );
        }
        if let (Some(valid), Some(total)) = (
            count(source, &["valid_points", "converged_points"]),
            count(source, &["total_points", "attempted_points"]),
        ) {
            if valid < total {
                push_unique(
                    &mut warnings,
                    format!(
                        "{} of {total} samples were not usable; extrema depend on sweep coverage",
                        total - valid
                    ),
                );
            }
        }
        if provisional {
            push_unique(&mut warnings,"Provisional eligibility: application evidence requires review before a final recommendation".into());
        }
        let row_status = if !eligible {
            "excluded"
        } else if !success {
            "failed"
        } else if !errors.is_empty() {
            "invalid_metrics"
        } else {
            "ranked"
        };
        rows.push(Row {
            record: record.clone(),
            id,
            values,
            active_values: values.map(|x| x.unwrap_or(0.0)),
            valid: errors.is_empty(),
            status: row_status,
            errors,
            warnings,
            normalized: [None; COUNT],
            score: None,
            rank: None,
            pareto: None,
            provisional,
        });
    }
    if sections.len() > 1 {
        return Err("rank sections separately; mixed section values found".into());
    }
    if config
        .get("require_same_condition")
        .and_then(Value::as_bool)
        != Some(false)
        && conditions.len() > 1
    {
        return Err("cannot rank different condition_id values in one cohort".into());
    }
    let mut bounds: [Option<(f64, f64)>; COUNT] = [None; COUNT];
    for &i in &active {
        let pair = if mode == "fixed" {
            let map = config
                .get("fixed_bounds")
                .and_then(Value::as_object)
                .ok_or("fixed_bounds object is required")?;
            let values = map
                .iter()
                .find(|(key, _)| metric_index(key) == Some(i))
                .and_then(|(_, v)| v.as_array())
                .filter(|v| v.len() == 2)
                .ok_or_else(|| format!("fixed bounds required for {}", NAMES[i]))?;
            let low = number(&values[0]).ok_or("fixed bounds must be numeric")?;
            let high = number(&values[1]).ok_or("fixed bounds must be numeric")?;
            if low >= high || !(high - low).is_finite() {
                return Err(format!(
                    "fixed bounds for {} require finite low < high",
                    NAMES[i]
                ));
            }
            Some((low, high))
        } else {
            let mut ordered: Vec<f64> = rows
                .iter()
                .filter(|row| row.valid)
                .map(|row| row.active_values[i])
                .collect();
            ordered.sort_by(f64::total_cmp);
            if ordered.is_empty() {
                None
            } else if mode == "robust" {
                Some((quantile(&ordered, low_q), quantile(&ordered, high_q)))
            } else {
                Some((ordered[0], ordered[ordered.len() - 1]))
            }
        };
        if pair.is_some_and(|(low, high)| !(high - low).is_finite()) {
            return Err(format!("normalization span for {} is not finite", NAMES[i]));
        }
        bounds[i] = pair;
    }
    for row in rows.iter_mut().filter(|r| r.valid) {
        let mut score = 0.0;
        for &i in &active {
            let (low, high) = bounds[i].ok_or("internal error: missing normalization bounds")?;
            let utility = if low == high {
                0.5
            } else {
                ((row.active_values[i] - low) / (high - low)).clamp(0.0, 1.0)
            };
            let utility = if MINIMIZE[i] { 1.0 - utility } else { utility };
            row.normalized[i] = Some(utility);
            score += weights[i] * utility;
        }
        row.score = Some(100.0 * score);
    }
    let pareto: Vec<Option<bool>> = rows
        .iter()
        .map(|row| {
            if row.valid {
                Some(
                    !rows
                        .iter()
                        .any(|other| other.valid && dominates(other, row, &active)),
                )
            } else {
                None
            }
        })
        .collect();
    for (row, pareto) in rows.iter_mut().zip(pareto) {
        row.pareto = pareto;
    }
    rows.sort_by(|a, b| {
        b.valid
            .cmp(&a.valid)
            .then_with(|| match (a.score, b.score) {
                (Some(a), Some(b)) => b.total_cmp(&a),
                _ => std::cmp::Ordering::Equal,
            })
            .then_with(|| a.id.to_lowercase().cmp(&b.id.to_lowercase()))
            .then_with(|| a.id.cmp(&b.id))
    });
    let mut previous_score: Option<f64> = None;
    let mut previous_rank = None;
    for (position, row) in rows.iter_mut().enumerate().filter(|(_, r)| r.valid) {
        let score = row.score.unwrap_or(0.0);
        if previous_score.is_none_or(|prior| (prior - score).abs() > 1e-10) {
            previous_rank = Some(position + 1);
        }
        row.rank = previous_rank;
        previous_score = Some(score);
    }
    let mut output = Vec::new();
    for row in rows {
        let mut record = row.record.as_object().cloned().unwrap_or_default();
        let mut metric_map = record
            .get("metrics")
            .and_then(Value::as_object)
            .cloned()
            .unwrap_or_default();
        let source = Value::Object(metric_map.clone());
        for (i, name) in NAMES.iter().enumerate() {
            metric_map.insert(name.to_string(), json!(row.values[i]));
        }
        metric_map.insert("ld_max".into(), json!(row.values[0]));
        metric_map.insert(
            "valid_points".into(),
            json!(count(&source, &["valid_points", "converged_points"])),
        );
        metric_map.insert(
            "total_points".into(),
            json!(count(&source, &["total_points", "attempted_points"])),
        );
        let stall = stall_bracketed(&source);
        metric_map.insert("cl_max_stall_confirmed".into(), json!(stall));
        metric_map.insert(
            "cl_max_label".into(),
            json!(if stall {
                "bracketed numerical estimate"
            } else {
                "maximum converged sample"
            }),
        );
        let mut normalized = Map::new();
        for &i in &active {
            normalized.insert(NAMES[i].to_owned(), json!(row.normalized[i]));
        }
        if active.contains(&0) {
            normalized.insert("ld_max".into(), json!(row.normalized[0]));
        }
        if let Some(status) = record.get("status").cloned() {
            record.insert("evaluation_status".into(), status);
        }
        record.insert("airfoil_id".into(), json!(row.id));
        if !record.contains_key("profile") {
            record.insert("profile".into(), json!(row.id));
        }
        for (key, value) in [
            ("rank", json!(row.rank)),
            ("score", json!(row.score)),
            ("valid", json!(row.valid)),
            ("status", json!(row.status)),
            ("metrics", Value::Object(metric_map)),
            ("normalized_metrics", Value::Object(normalized)),
            ("efficiency", json!(row.values[0])),
            ("cd_min", json!(row.values[1])),
            ("cl_max_sampled", json!(row.values[2])),
            ("normalized_efficiency", json!(row.normalized[0])),
            ("normalized_cd_min", json!(row.normalized[1])),
            ("normalized_cl_max_sampled", json!(row.normalized[2])),
            ("pareto_optimal", json!(row.pareto)),
            (
                "converged_points",
                json!(count(&source, &["valid_points", "converged_points"])),
            ),
            (
                "total_points",
                json!(count(&source, &["total_points", "attempted_points"])),
            ),
            ("provisional", json!(row.provisional)),
            ("recommended", json!(row.valid && !row.provisional)),
            ("warnings", json!(row.warnings)),
            ("errors", json!(row.errors)),
        ] {
            record.insert(key.into(), value);
        }
        for (i, key) in NAMES.iter().enumerate() {
            record.insert((*key).into(), json!(row.values[i]));
            record.insert(format!("normalized_{key}"), json!(row.normalized[i]));
        }
        output.push(Value::Object(record));
    }
    let best_accepted = output
        .iter()
        .find(|row| row["recommended"] == true)
        .cloned();
    let mut bounds_map = Map::new();
    let mut weights_map = Map::new();
    for (i, name) in NAMES.iter().enumerate() {
        weights_map.insert(name.to_string(), json!(weights[i]));
        if let Some(pair) = bounds[i] {
            bounds_map.insert(name.to_string(), json!([pair.0, pair.1]));
        }
    }
    if let Some(pair) = bounds[0] {
        bounds_map.insert("ld_max".into(), json!([pair.0, pair.1]));
    }
    let mut warnings=vec!["Scores compare sampled 2D section results, not full-aircraft performance or validated stall limits."];
    if mode != "fixed" {
        warnings.push("Normalization bounds depend on the valid cohort; save these bounds for reproducible later comparisons.");
    }
    if missing_condition {
        warnings.push("Some condition_id values are absent; caller must ensure identical flight conditions and sweep definitions.");
    }
    if active.contains(&3) && active.contains(&4) {
        warnings.push("At a fixed CL, minimizing CD_at_target and maximizing L/D_at_target are mathematically redundant; their weights reward the same performance objective.");
    }
    if active.contains(&8) || active.contains(&12) {
        warnings.push("Lift-peak criteria use qualified numerical estimates, never a validated physical stall limit.");
    }
    if active.contains(&13) {
        warnings.push("Robustness measures CD consistency across the declared cruise conditions, not physical or statistical confidence; a single condition provides no cross-condition comparison.");
    }
    Ok(
        json!({"ok":true,"rows":output,"best_accepted":best_accepted,"weights":weights_map,"bounds":bounds_map,
        "normalization":mode,"pareto_metrics":active.iter().map(|&i|NAMES[i]).collect::<Vec<_>>(),"warnings":warnings}),
    )
}

/// One-at-a-time relative weight perturbations on a frozen baseline cohort and
/// normalized utilities. This changes no physical data or normalization bounds.
/// Only active criteria are perturbed; it is not a global robustness guarantee.
pub fn sensitivity(records: &[Value], config: &Value) -> Value {
    let delta = if let Some(value) = config.get("sensitivity_delta") {
        number(value)
    } else if let Some(value) = config.get("sensitivity_percent") {
        number(value).map(|x| x / 100.0)
    } else {
        Some(0.2)
    };
    let Some(delta) = delta.filter(|x| *x > 0.0 && *x <= 1.0) else {
        return failure(
            "sensitivity_delta must be in (0,1], or sensitivity_percent in (0,100]".into(),
        );
    };
    let weights = match weights(config) {
        Ok(weights) => weights,
        Err(error) => return failure(error),
    };
    let baseline = rank(records, config);
    if baseline["ok"] != true {
        return baseline;
    }
    let rows = baseline["rows"].as_array().cloned().unwrap_or_default();
    let cohort: Vec<Value> = rows
        .into_iter()
        .filter(|row| row["valid"] == true)
        .collect();
    let winners = |weights: &[f64; COUNT]| -> Value {
        let mut scores: Vec<(String, f64, bool, bool)> = cohort
            .iter()
            .map(|row| {
                let score = 100.0
                    * (0..COUNT)
                        .filter(|&i| weights[i] > 0.0)
                        .map(|i| {
                            weights[i] * row["normalized_metrics"][NAMES[i]].as_f64().unwrap_or(0.0)
                        })
                        .sum::<f64>();
                (
                    row["profile"].as_str().unwrap_or("").to_owned(),
                    score,
                    row["recommended"] == true,
                    row["provisional"] == true,
                )
            })
            .collect();
        scores.sort_by(|a, b| {
            b.1.total_cmp(&a.1)
                .then_with(|| a.0.to_lowercase().cmp(&b.0.to_lowercase()))
                .then_with(|| a.0.cmp(&b.0))
        });
        let item = |row: &(String, f64, bool, bool)| json!({"profile":row.0,"score":row.1,"provisional":row.3});
        let top = scores.first().map(item);
        let accepted = scores.iter().find(|row| row.2).map(item);
        let top_score = scores.first().map(|row| row.1);
        let tied: Vec<String> = scores
            .iter()
            .filter(|row| top_score.is_some_and(|score| (score - row.1).abs() <= 1e-10))
            .map(|row| row.0.clone())
            .collect();
        json!({"top":top,"accepted":accepted,"top_ties":tied})
    };
    let base_winners = winners(&weights);
    let mut scenarios = vec![];
    let mut changed = 0usize;
    let mut accepted_changed = 0usize;
    for i in 0..COUNT {
        if weights[i] == 0.0 {
            continue;
        }
        for direction in [-1.0, 1.0] {
            let mut perturbed = weights;
            perturbed[i] *= 1.0 + direction * delta;
            let total: f64 = perturbed.iter().sum();
            if total <= 0.0 {
                scenarios.push(json!({"criterion":NAMES[i],"relative_change":direction*delta,"ok":false,"error":"perturbation removes the sole active objective"}));
                continue;
            }
            for value in &mut perturbed {
                *value /= total;
            }
            let winner = winners(&perturbed);
            let winner_changed = winner["top"]["profile"] != base_winners["top"]["profile"];
            let accepted_winner_changed =
                winner["accepted"]["profile"] != base_winners["accepted"]["profile"];
            if winner_changed {
                changed += 1;
            }
            if accepted_winner_changed {
                accepted_changed += 1;
            }
            let mapped: Map<String, Value> = NAMES
                .iter()
                .enumerate()
                .map(|(i, key)| (key.to_string(), json!(perturbed[i])))
                .collect();
            scenarios.push(json!({"ok":true,"criterion":NAMES[i],"relative_change":direction*delta,"weights":mapped,
                "winners":winner,"winner_changed":winner_changed,"accepted_winner_changed":accepted_winner_changed}));
        }
    }
    let unique_stable = changed == 0
        && base_winners["top_ties"]
            .as_array()
            .is_some_and(|ties| ties.len() == 1)
        && scenarios
            .iter()
            .filter(|case| case["ok"] == true)
            .all(|case| {
                case["winners"]["top_ties"]
                    .as_array()
                    .is_some_and(|ties| ties.len() == 1)
            });
    json!({"ok":true,"baseline":base_winners,"baseline_weights":baseline["weights"],"bounds":baseline["bounds"],
        "cohort_count":cohort.len(),"informative":cohort.len()>=2,"stable_winner":if cohort.len()<2{None}else{Some(unique_stable)},"relative_perturbation":delta,"scenarios":scenarios,
        "winner_changes":changed,"accepted_winner_changes":accepted_changed,
        "warnings":["One-at-a-time local weight sensitivity only; normalization and eligible baseline cohort are frozen. This is not physical or statistical confidence.",
            "Inactive objectives are not enabled by this analysis; accepted winners remain separate from provisional candidates."]})
}

#[cfg(test)]
mod tests {
    use super::*;
    fn record(id: &str, ld: f64, cd: f64, cl: f64) -> Value {
        json!({"profile":id,"section":"root","status":"completed",
        "metrics":{"efficiency":ld,"cd_min":cd,"cl_max_sampled":cl,"valid_points":10,"total_points":12}})
    }
    fn fixed(weights: Value) -> Value {
        json!({"weights":weights,"normalization":"fixed",
        "fixed_bounds":{"efficiency":[0,100],"cd_min":[0,0.02],"clmax":[0,2]}})
    }
    #[test]
    fn exact_weighted_score_and_drag_inversion() {
        let result = rank(
            &[record("a", 80.0, 0.005, 1.6)],
            &fixed(json!({"efficiency":50,"cd_min":25,"clmax":25})),
        );
        assert_eq!(result["ok"], true);
        assert!((result["rows"][0]["score"].as_f64().unwrap() - 78.75).abs() < 1e-10);
        assert_eq!(result["rows"][0]["profile"], "a");
        assert_eq!(result["rows"][0]["section"], "root");
        assert_eq!(result["rows"][0]["normalized_cd_min"], 0.75);
        assert_eq!(result["rows"][0]["converged_points"], 10);
        assert_eq!(result["rows"][0]["total_points"], 12);
    }
    #[test]
    fn editing_weights_changes_winner_and_never_mutates_saved_records() {
        let data = vec![
            record("efficient", 90.0, 0.01, 1.0),
            record("lifting", 50.0, 0.01, 1.9),
        ];
        let saved = data.clone();
        assert_eq!(
            rank(&data, &fixed(json!({"efficiency":1})))["rows"][0]["profile"],
            "efficient"
        );
        assert_eq!(
            rank(&data, &fixed(json!({"clmax":1})))["rows"][0]["profile"],
            "lifting"
        );
        assert_eq!(data, saved);
    }
    #[test]
    fn failures_exclusions_and_missing_active_metrics_cannot_change_bounds() {
        let good = record("good", 50.0, 0.01, 1.2);
        let mut bad = record("bad", 1e6, 0.001, 9.0);
        bad["status"] = json!("failed");
        let mut excluded = record("excluded", 1e9, 0.001, 9.0);
        excluded["eligible"] = json!(false);
        let mut missing = record("missing", 999.0, 0.001, 1.0);
        missing["metrics"]["cl_max_sampled"] = Value::Null;
        let result = rank(
            &[good, bad, excluded, missing],
            &json!({"normalization":"cohort"}),
        );
        assert_eq!(result["bounds"]["ld_max"], json!([50.0, 50.0]));
        assert_eq!(result["rows"][0]["score"], 50.0);
        assert!(result["rows"].as_array().unwrap()[1..]
            .iter()
            .all(|row| row["score"].is_null()));
    }
    #[test]
    fn zero_weight_disables_missing_metric_without_per_candidate_reallocation() {
        let mut item = record("a", 80.0, 0.01, 1.0);
        item["metrics"]["cl_max_sampled"] = Value::Null;
        assert_eq!(
            rank(&[item.clone()], &fixed(json!({"efficiency":1})))["rows"][0]["valid"],
            true
        );
        assert_eq!(rank(&[item], &json!({}))["rows"][0]["valid"], false);
    }
    #[test]
    fn negative_zero_and_string_metrics_are_invalid() {
        for bad in [json!(0), json!(-1), json!("0.01"), Value::Null, json!(true)] {
            let mut item = record("a", 50.0, 0.01, 1.2);
            item["metrics"]["cd_min"] = bad;
            assert_eq!(rank(&[item], &json!({}))["rows"][0]["valid"], false);
        }
    }
    #[test]
    fn robust_quantiles_clip_outliers_and_fixed_bounds_keep_scores_comparable() {
        let data = vec![
            record("a", 10.0, 0.01, 1.2),
            record("b", 20.0, 0.01, 1.2),
            record("outlier", 1000.0, 0.01, 1.2),
        ];
        let result = rank(
            &data,
            &json!({"weights":{"efficiency":1},"robust_quantiles":[0.25,0.75]}),
        );
        assert_eq!(result["bounds"]["ld_max"], json!([15.0, 510.0]));
        assert_eq!(result["rows"][0]["score"], 100.0);
        let config = fixed(json!({"efficiency":1}));
        let before = rank(&data[..2], &config);
        let after = rank(&data, &config);
        let find = |r: &Value, id: &str| {
            r["rows"]
                .as_array()
                .unwrap()
                .iter()
                .find(|row| row["profile"] == id)
                .unwrap()["score"]
                .clone()
        };
        assert_eq!(find(&before, "a"), find(&after, "a"));
    }
    #[test]
    fn equal_cohort_neutral_and_ties_deterministic() {
        let result = rank(
            &[record("b", 50.0, 0.01, 1.2), record("a", 50.0, 0.01, 1.2)],
            &json!({}),
        );
        assert_eq!(result["rows"][0]["profile"], "a");
        assert_eq!(result["rows"][0]["score"], 50.0);
        assert_eq!(result["rows"][0]["rank"], 1);
        assert_eq!(result["rows"][1]["rank"], 1);
    }
    #[test]
    fn pareto_uses_raw_active_metrics_and_correct_drag_direction() {
        let data = vec![
            record("dominated", 20.0, 0.015, 1.0),
            record("efficient", 90.0, 0.01, 1.2),
            record("lifting", 70.0, 0.005, 1.9),
        ];
        let result = rank(&data, &json!({}));
        for row in result["rows"].as_array().unwrap() {
            assert_eq!(row["pareto_optimal"], row["profile"] != "dominated");
        }
    }
    #[test]
    fn metrics_only_accepts_explicit_convergence_and_never_claims_stall() {
        let result = metrics(&[
            json!({"cl":1,"cd":0.01,"converged":true}),
            json!({"CL":1.5,"CD":0.02,"status":"converged"}),
            json!({"cl":9,"cd":0.001,"converged":false,"status":"converged"}),
            json!({"cl":8,"cd":0.001}),
            json!({"cl":2,"cd":-1,"converged":true}),
        ]);
        assert_eq!(result["efficiency"], 100.0);
        assert_eq!(result["cl_max_sampled"], 1.5);
        assert_eq!(result["valid_points"], 2);
        assert_eq!(result["total_points"], 5);
        assert_eq!(result["stall_bracketed"], false);
        assert_eq!(metrics(&[])["success"], false);
    }
    #[test]
    fn explicit_later_bracket_evidence_keeps_numerical_estimate_label() {
        let mut item = record("a", 50.0, 0.01, 1.2);
        item["metrics"]["cl_max_stall_confirmed"] = json!(false);
        item["metrics"]["stall_bracketed"] = json!(true);
        let result = rank(&[item], &json!({}));
        assert_eq!(result["rows"][0]["metrics"]["cl_max_stall_confirmed"], true);
        assert_eq!(
            result["rows"][0]["metrics"]["cl_max_label"],
            "bracketed numerical estimate"
        );
    }
    #[test]
    fn provisional_candidates_score_but_never_become_accepted_recommendation() {
        let mut provisional = record("provisional", 90.0, 0.005, 1.9);
        provisional["eligibility"] =
            json!({"eligible":true,"decision":"review","warnings":["unverified use"]});
        let mut documented = record("documented", 50.0, 0.01, 1.2);
        documented["eligibility"] = json!({"eligible":true,"decision":"accepted"});
        let result = rank(&[provisional, documented], &json!({}));
        assert_eq!(result["rows"][0]["provisional"], true);
        assert_eq!(result["rows"][0]["recommended"], false);
        assert_eq!(result["best_accepted"]["profile"], "documented");
    }
    #[test]
    fn no_eligibility_assessment_cannot_be_a_final_recommendation() {
        let result = rank(&[record("unknown", 90.0, 0.005, 1.9)], &json!({}));
        assert_eq!(result["rows"][0]["valid"], true);
        assert_eq!(result["rows"][0]["provisional"], true);
        assert_eq!(result["rows"][0]["recommended"], false);
        assert!(result["best_accepted"].is_null());
    }
    #[test]
    fn zero_valid_records_is_safe_and_never_declares_a_winner() {
        let mut failed = record("failed", 90.0, 0.005, 1.9);
        failed["status"] = json!("failed");
        let mut zero = record("zero", 90.0, 0.005, 1.9);
        zero["metrics"]["valid_points"] = json!(0);
        let result = rank(&[failed, zero], &json!({}));
        assert_eq!(result["ok"], true);
        assert!(result["best_accepted"].is_null());
        assert_eq!(result["bounds"], json!({}));
        assert!(result["rows"]
            .as_array()
            .unwrap()
            .iter()
            .all(|row| row["score"].is_null() && row["rank"].is_null()));
    }
    #[test]
    fn malformed_configs_and_mixed_groups_return_errors() {
        let data = vec![record("a", 50.0, 0.01, 1.2)];
        for config in [
            json!({"weights":{}}),
            json!({"weights":{"efficiency":-1}}),
            json!({"weights":{"efficiency":true}}),
            json!({"weights":{"unknown":1}}),
            json!({"weights":{"ld_max":1,"efficiency":1}}),
            json!({"normalization":"fixed"}),
            json!({"normalization":"bad"}),
            json!({"robust_quantiles":[0.9,0.1]}),
        ] {
            assert_eq!(rank(&data, &config)["ok"], false);
        }
        let mut tip = record("tip", 50.0, 0.01, 1.2);
        tip["section"] = json!("tip");
        assert_eq!(rank(&[data[0].clone(), tip], &json!({}))["ok"], false);
        assert_eq!(
            rank(&[data[0].clone(), data[0].clone()], &json!({}))["ok"],
            false
        );
        let mut a = data[0].clone();
        a["condition_id"] = json!("flight_a");
        let mut b = record("b", 50.0, 0.01, 1.2);
        b["condition_id"] = json!("flight_b");
        assert_eq!(rank(&[a, b], &json!({}))["ok"], false);
    }
    #[test]
    fn incomplete_evaluation_never_ranked_and_target_values_preserved() {
        let mut pending = record("pending", 999.0, 0.001, 9.0);
        pending["status"] = json!("running");
        let mut done = record("done", 50.0, 0.01, 1.2);
        done["metrics"]["cl_at_target"] = json!(0.6);
        let result = rank(&[pending, done], &json!({}));
        assert_eq!(result["rows"][0]["profile"], "done");
        assert_eq!(result["rows"][0]["metrics"]["cl_at_target"], 0.6);
        assert!(result["rows"][1]["score"].is_null());
        assert_eq!(rank(&[], &json!({}))["rows"], json!([]));
    }
    #[test]
    fn engine_ok_and_partial_terminal_statuses_use_explicit_success_gate() {
        for status in ["ok", "partial"] {
            let mut item = record("a", 50.0, 0.01, 1.2);
            item["status"] = json!(status);
            item["success"] = json!(true);
            assert_eq!(rank(&[item.clone()], &json!({}))["rows"][0]["valid"], true);
            item["success"] = json!(false);
            assert_eq!(rank(&[item], &json!({}))["rows"][0]["valid"], false);
        }
        let mut unverified = record("partial", 50.0, 0.01, 1.2);
        unverified["status"] = json!("partial");
        assert_eq!(rank(&[unverified], &json!({}))["rows"][0]["valid"], false);
        let mut transition = record("invalid_transition", 50.0, 0.01, 1.2);
        transition["transition_model_valid"] = json!(false);
        assert_eq!(rank(&[transition], &json!({}))["rows"][0]["valid"], false);
    }

    fn complete_metrics(id: &str) -> Value {
        let mut item = record(id, 70.0, 0.01, 1.2);
        for (key, value) in [
            ("cd_at_target", 0.01),
            ("ld_at_target", 70.0),
            ("cm_abs_at_target", 0.03),
            ("lift_slope", 0.1),
            ("wave_cd_at_target", 0.001),
            ("stall_margin_deg", 3.0),
            ("valid_fraction", 0.8),
            ("mission_cd", 0.012),
            ("mission_ld", 60.0),
            ("low_speed_cl_max", 1.5),
            ("robustness", 0.9),
        ] {
            item["metrics"][key] = json!(value);
        }
        for key in [
            "target_metrics_valid",
            "numerical_lift_peak_bracketed",
            "low_speed_case_verified",
            "low_speed_numerical_peak_bracketed",
            "mission_complete",
        ] {
            item["metrics"][key] = json!(true);
        }
        item["metrics"]["stall_margin_basis"] = json!("bracketed_estimate");
        item["eligibility"] = json!({"eligible":true,"decision":"accepted"});
        item
    }
    #[test]
    fn registry_and_normalized_weights_are_extensible_and_canonical() {
        let registry = criteria();
        let registry = registry.as_array().unwrap();
        assert_eq!(registry.len(), 14);
        assert_eq!(registry[0]["key"], "efficiency");
        assert_eq!(registry[3]["direction"], "min");
        assert_eq!(registry[6]["unit"], "1/deg");
        let mapped =
            normalized_weights(&json!({"weights":{"ld_max":2,"mission_cd":1,"robustness":1}}))
                .unwrap();
        assert_eq!(mapped["efficiency"], 0.5);
        assert_eq!(mapped["mission_cd"], 0.25);
        assert_eq!(mapped["robustness"], 0.25);
        assert!(mapped.get("ld_max").is_none());
        assert_eq!(
            mapped
                .as_object()
                .unwrap()
                .values()
                .map(|v| v.as_f64().unwrap())
                .sum::<f64>(),
            1.0
        );
        assert!(normalized_weights(&json!({"weights":{"efficiency":1,"ld_max":1}})).is_err());
    }
    #[test]
    fn each_of_fourteen_criteria_respects_its_declared_direction() {
        for i in 0..COUNT {
            let mut low = complete_metrics("low");
            let mut high = complete_metrics("high");
            low["metrics"][NAMES[i]] = json!(0.2);
            high["metrics"][NAMES[i]] = json!(0.8);
            let mut cfg = json!({"weights":{},"normalization":"cohort"});
            cfg["weights"][NAMES[i]] = json!(1);
            let result = rank(&[low, high], &cfg);
            assert_eq!(result["ok"], true, "{}", NAMES[i]);
            assert_eq!(
                result["rows"][0]["profile"],
                if MINIMIZE[i] { "low" } else { "high" },
                "{}",
                NAMES[i]
            );
            assert_eq!(result["rows"][0]["score"], 100.0, "{}", NAMES[i]);
            assert_eq!(result["rows"][1]["pareto_optimal"], false, "{}", NAMES[i]);
        }
    }
    #[test]
    fn unavailable_optional_moment_is_not_substituted_or_renormalized() {
        let mut item = complete_metrics("no_moment");
        item["metrics"]
            .as_object_mut()
            .unwrap()
            .remove("cm_abs_at_target");
        item["metrics"]["cm_at_target"] = json!(-0.03);
        let result = rank(
            &[item.clone()],
            &json!({"weights":{"efficiency":1,"cm_abs_at_target":1}}),
        );
        assert_eq!(result["rows"][0]["valid"], false);
        assert!(result["rows"][0]["score"].is_null());
        assert_eq!(
            rank(&[item], &json!({"weights":{"efficiency":1}}))["rows"][0]["valid"],
            true
        );
    }
    #[test]
    fn zero_moment_and_wave_drag_are_valid_but_nonpositive_total_drag_never_is() {
        let mut item = complete_metrics("zero");
        item["metrics"]["cm_abs_at_target"] = json!(0);
        item["metrics"]["wave_cd_at_target"] = json!(0);
        assert_eq!(
            rank(
                &[item.clone()],
                &json!({"weights":{"cm_abs_at_target":1,"wave_cd_at_target":1}})
            )["rows"][0]["valid"],
            true
        );
        item["metrics"]["cd_at_target"] = json!(0);
        assert_eq!(
            rank(&[item], &json!({"weights":{"valid_fraction":1}}))["rows"][0]["valid"],
            false
        );
    }
    #[test]
    fn target_and_mission_metrics_require_explicit_evidence() {
        for (metric, flag) in [
            ("cd_at_target", "target_metrics_valid"),
            ("ld_at_target", "target_metrics_valid"),
            ("cm_abs_at_target", "target_metrics_valid"),
            ("wave_cd_at_target", "target_metrics_valid"),
            ("mission_cd", "mission_complete"),
            ("mission_ld", "mission_complete"),
            ("robustness", "mission_complete"),
        ] {
            let mut item = complete_metrics("unverified");
            item["metrics"].as_object_mut().unwrap().remove(flag);
            let mut cfg = json!({"weights":{}});
            cfg["weights"][metric] = json!(1);
            assert_eq!(rank(&[item], &cfg)["rows"][0]["valid"], false, "{metric}");
        }
    }
    #[test]
    fn lift_peak_criteria_reject_sampled_endpoints_and_unverified_low_speed() {
        let mut sampled = complete_metrics("sampled");
        sampled["metrics"]["stall_margin_basis"] = json!("sampled_bound");
        assert_eq!(
            rank(&[sampled], &json!({"weights":{"stall_margin_deg":1}}))["rows"][0]["valid"],
            false
        );
        for flag in [
            "low_speed_case_verified",
            "low_speed_numerical_peak_bracketed",
        ] {
            let mut item = complete_metrics("unknown_low_speed");
            item["metrics"][flag] = json!(false);
            assert_eq!(
                rank(&[item], &json!({"weights":{"low_speed_cl_max":1}}))["rows"][0]["valid"],
                false
            );
        }
        let result = rank(
            &[complete_metrics("verified")],
            &json!({"weights":{"stall_margin_deg":1,"low_speed_cl_max":1}}),
        );
        assert_eq!(result["rows"][0]["valid"], true);
        assert!(result["warnings"].as_array().unwrap().iter().any(|v| v
            .as_str()
            .unwrap()
            .contains("never a validated physical stall")));
    }
    #[test]
    fn hard_constraints_apply_before_normalization_even_to_zero_weight_metrics() {
        let mut rejected = complete_metrics("rejected");
        rejected["metrics"]["efficiency"] = json!(999.0);
        rejected["metrics"]["cm_abs_at_target"] = json!(0.3);
        let result = rank(
            &[rejected, complete_metrics("accepted")],
            &json!({"weights":{"efficiency":1},"ranking_constraints":{"cm_abs_at_target":{"max":0.1}}}),
        );
        assert_eq!(result["rows"][0]["profile"], "accepted");
        assert_eq!(result["bounds"]["efficiency"], json!([70.0, 70.0]));
        assert!(result["rows"][1]["errors"]
            .as_array()
            .unwrap()
            .iter()
            .any(|error| error.as_str().unwrap().contains("hard constraint failed")));
        let missing = rank(
            &[record("missing", 50.0, 0.01, 1.2)],
            &json!({"ranking_constraints":{"cm_abs_at_target":{"max":0.1}}}),
        );
        assert_eq!(missing["rows"][0]["valid"], false);
        for constraint in [
            json!({"unknown":{"min":0}}),
            json!({"efficiency":{"min":2,"max":1}}),
            json!({"efficiency":{"min":"bad"}}),
            json!({"efficiency":{}}),
        ] {
            assert_eq!(
                rank(&[], &json!({"ranking_constraints":constraint}))["ok"],
                false
            );
        }
    }
    #[test]
    fn ratio_domains_and_fixed_new_metric_bounds_are_enforced() {
        for key in ["valid_fraction", "robustness"] {
            let mut item = complete_metrics("invalid_ratio");
            item["metrics"][key] = json!(1.01);
            let mut cfg = json!({"weights":{}});
            cfg["weights"][key] = json!(1);
            assert_eq!(rank(&[item], &cfg)["rows"][0]["valid"], false);
        }
        let result = rank(
            &[complete_metrics("drag")],
            &json!({"weights":{"mission_cd":1},"normalization":"fixed","fixed_bounds":{"mission_cd":[0.0,0.02]}}),
        );
        assert!((result["rows"][0]["score"].as_f64().unwrap() - 40.0).abs() < 1e-10);
    }
    #[test]
    fn common_cl_drag_and_efficiency_redundancy_is_explicit() {
        let result = rank(
            &[complete_metrics("target")],
            &json!({"weights":{"cd_at_target":1,"ld_at_target":1}}),
        );
        assert!(result["warnings"]
            .as_array()
            .unwrap()
            .iter()
            .any(|v| v.as_str().unwrap().contains("mathematically redundant")));
    }
    #[test]
    fn sensitivity_detects_weight_winner_change_with_frozen_bounds_and_separates_provisional() {
        let mut a = record("a_eff", 90.0, 0.015, 1.2);
        a["eligibility"] = json!({"eligible":true,"decision":"review"});
        let mut b = record("b_drag", 50.0, 0.005, 1.2);
        b["eligibility"] = json!({"eligible":true,"decision":"accepted"});
        let data = vec![a, b];
        let saved = data.clone();
        let result = sensitivity(
            &data,
            &json!({"weights":{"efficiency":1,"cd_min":1},"sensitivity_percent":20}),
        );
        assert_eq!(result["ok"], true);
        assert_eq!(result["baseline"]["top"]["profile"], "a_eff");
        assert_eq!(result["winner_changes"], 2);
        assert_eq!(result["accepted_winner_changes"], 0);
        assert_eq!(result["baseline"]["accepted"]["profile"], "b_drag");
        assert_eq!(data, saved);
        assert_eq!(result["cohort_count"], 2);
        assert_eq!(result["scenarios"].as_array().unwrap().len(), 4);
        let single = sensitivity(&[complete_metrics("one")], &json!({"sensitivity_delta":1}));
        assert_eq!(single["ok"], true);
        assert_eq!(single["winner_changes"], 0);
        assert_eq!(single["informative"], false);
        assert!(single["stable_winner"].is_null());
        assert_eq!(sensitivity(&[], &json!({}))["informative"], false);
        assert_eq!(
            sensitivity(&[], &json!({"sensitivity_percent":101}))["ok"],
            false
        );
        let tie = sensitivity(
            &[record("a", 50.0, 0.01, 1.2), record("b", 50.0, 0.01, 1.2)],
            &json!({}),
        );
        assert_eq!(tie["winner_changes"], 0);
        assert_eq!(tie["stable_winner"], false);
    }
}
