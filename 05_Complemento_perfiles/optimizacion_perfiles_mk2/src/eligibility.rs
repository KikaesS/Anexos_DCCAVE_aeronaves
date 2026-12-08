//! Auditable screening policy, not an aerodynamic application classifier.
//! Numeric limits are editable project choices. All geometry uses chord fractions.

use serde_json::{json, Value};
use std::collections::BTreeSet;

fn number(value: &Value) -> Option<f64> {
    value.as_f64().filter(|x| x.is_finite())
}

fn tag(value: &str) -> String {
    value
        .trim()
        .to_lowercase()
        .chars()
        .map(|c| {
            if c.is_whitespace() || c == '-' {
                '_'
            } else {
                c
            }
        })
        .collect::<String>()
        .split('_')
        .filter(|s| !s.is_empty())
        .collect::<Vec<_>>()
        .join("_")
}

fn strings(value: Option<&Value>) -> Vec<String> {
    match value {
        Some(Value::Array(items)) => items
            .iter()
            .filter_map(Value::as_str)
            .map(str::to_owned)
            .collect(),
        Some(Value::String(text)) => text
            .split([',', ';', '|', '\n'])
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .map(str::to_owned)
            .collect(),
        _ => Vec::new(),
    }
}

fn tags(value: Option<&Value>) -> BTreeSet<String> {
    strings(value)
        .iter()
        .map(|s| tag(s))
        .filter(|s| !s.is_empty())
        .collect()
}

fn first<'a>(value: &'a Value, keys: &[&str]) -> Option<&'a Value> {
    keys.iter().find_map(|key| value.get(*key))
}

fn ratio_config(
    config: &Value,
    keys: &[&str],
    default: Option<f64>,
) -> Result<Option<f64>, String> {
    match first(config, keys) {
        None => Ok(default),
        Some(Value::Null) => Ok(None),
        Some(value) => number(value)
            .filter(|x| (0.0..=1.0).contains(x))
            .map(Some)
            .ok_or_else(|| {
                format!(
                    "{} must be a numeric chord fraction between 0 and 1",
                    keys[0]
                )
            }),
    }
}

fn supplied_ratio(meta: &Value, keys: &[&str], percent_key: &str) -> Result<Option<f64>, ()> {
    let value = match first(meta, keys) {
        Some(Value::Null) | None => match meta.get(percent_key) {
            Some(Value::Null) | None => return Ok(None),
            Some(v) => number(v).map(|n| n / 100.0).ok_or(())?,
        },
        Some(v) => number(v).ok_or(())?,
    };
    if (0.0..=1.0).contains(&value) {
        Ok(Some(value))
    } else {
        Err(())
    }
}

fn bool_config(config: &Value, key: &str, default: bool) -> Result<bool, String> {
    match config.get(key) {
        None => Ok(default),
        Some(value) => value
            .as_bool()
            .ok_or_else(|| format!("{key} must be a boolean")),
    }
}

fn error(message: String) -> Value {
    json!({"ok":false,"eligible":false,"decision":"excluded","reasons":["invalid_config"],
           "warnings":[],"error":message,"evidence":{}})
}

/// Screen a candidate using structured intended-use evidence and explicit policy.
///
/// Returns `{eligible,decision,reasons,warnings,evidence}`. Unknown profiles are
/// admitted provisionally by default, with `decision="review"`; strict mode does
/// not admit them. A denylist, forbidden application or geometry violation always
/// wins over allowlists. A final aircraft-specific selection still needs review.
pub fn eligibility(meta: &Value, config: &Value) -> Value {
    match evaluate(meta, config) {
        Ok(value) => value,
        Err(message) => error(message),
    }
}

fn evaluate(meta: &Value, config: &Value) -> Result<Value, String> {
    let identifier = first(meta, &["airfoil_id", "profile", "id", "name"])
        .and_then(Value::as_str)
        .filter(|s| !s.trim().is_empty())
        .ok_or("airfoil metadata needs a nonempty profile or airfoil_id")?;
    let thickness_min = ratio_config(config, &["min_thickness", "thickness_min"], Some(0.06))?;
    let thickness_max = ratio_config(config, &["max_thickness", "thickness_max"], Some(0.18))?;
    let camber_min = ratio_config(config, &["min_camber", "camber_min"], None)?;
    let camber_max = ratio_config(config, &["max_camber", "camber_max"], Some(0.08))?;
    for (low, high, label) in [
        (thickness_min, thickness_max, "thickness"),
        (camber_min, camber_max, "camber"),
    ] {
        if matches!((low,high), (Some(a),Some(b)) if a>b) {
            return Err(format!("minimum {label} exceeds maximum"));
        }
    }
    let thin_threshold = ratio_config(config, &["thin_threshold"], Some(0.08))?
        .ok_or("thin_threshold cannot be null")?;
    let allow_thin = bool_config(config, "allow_thin_profiles", false)?;
    let require_provenance = bool_config(config, "require_documented_provenance", true)?;
    let require_review = bool_config(config, "require_reviewed_allowlist", false)?;
    let mut allow_uncertain = bool_config(config, "allow_uncertain", true)?;
    if let Some(policy) = config.get("unknown_policy") {
        allow_uncertain = match policy.as_str() {
            Some("strict") => false,
            Some("review" | "provisional") => true,
            _ => return Err("unknown_policy must be strict, review, or provisional".into()),
        };
    }
    let forbidden_default = json!([
        "rotor",
        "rotor_blade",
        "helicopter",
        "helicopter_rotor",
        "helicopter_rotor_blade",
        "rotorcraft",
        "propeller",
        "propeller_blade",
        "wind_turbine",
        "wind_turbine_blade"
    ]);
    let wing_default = json!([
        "wing",
        "fixed_wing",
        "aircraft_wing",
        "transonic_wing",
        "transport_wing",
        "jet_transport",
        "sailplane_wing",
        "glider_wing",
        "fixed_wing_aircraft"
    ]);
    let forbidden_uses = tags(Some(
        config.get("forbidden_uses").unwrap_or(&forbidden_default),
    ));
    let wing_uses = tags(Some(config.get("wing_uses").unwrap_or(&wing_default)));
    let uses = tags(first(meta, &["intended_uses", "applications"]));
    let matched: Vec<String> = uses.intersection(&forbidden_uses).cloned().collect();
    let has_id = |key: &str| {
        strings(config.get(key))
            .iter()
            .any(|id| id.trim().to_lowercase() == identifier.to_lowercase())
    };
    let allowlisted = has_id("allow_ids");
    let reviewed = allowlisted
        || has_id("reviewed_allowlist")
        || meta.get("applicability_reviewed").and_then(Value::as_bool) == Some(true);
    let provenance = meta.get("provenance").and_then(Value::as_str).unwrap_or("");
    let provenance_url = meta
        .get("provenance_url")
        .and_then(Value::as_str)
        .unwrap_or("");
    let has_provenance = !provenance.trim().is_empty() || !provenance_url.trim().is_empty();
    let documented_wing = has_provenance && !uses.is_disjoint(&wing_uses);
    let mut reasons = Vec::<String>::new();
    let mut warnings = Vec::<String>::new();
    let mut review = Vec::<String>::new();
    if has_id("deny_ids") {
        reasons.push("user_denylist".into());
    }
    if !matched.is_empty() {
        reasons.push(format!(
            "explicit_forbidden_application:{}",
            matched.join(",")
        ));
    }
    let thickness_raw = supplied_ratio(meta, &["thickness_ratio", "t_c"], "thickness_pct");
    let camber_raw = supplied_ratio(meta, &["camber_ratio", "m_c"], "camber_pct");
    let thickness = thickness_raw.unwrap_or(None);
    let camber = camber_raw.unwrap_or(None);
    for (value, invalid, low, high, label) in [
        (
            thickness,
            thickness_raw.is_err(),
            thickness_min,
            thickness_max,
            "thickness",
        ),
        (
            camber,
            camber_raw.is_err(),
            camber_min,
            camber_max,
            "camber",
        ),
    ] {
        if invalid {
            reasons.push(format!("invalid_{label}_ratio"));
        }
        match value {
            None if low.is_some() || high.is_some() => {
                review.push(format!("missing_{label}_ratio"))
            }
            Some(x) if low.is_some_and(|low| x < low) => {
                reasons.push(format!("{label}_below_minimum"))
            }
            Some(x) if high.is_some_and(|high| x > high) => {
                reasons.push(format!("{label}_above_maximum"))
            }
            _ => (),
        }
    }
    if thickness.is_some_and(|x| x < thin_threshold) {
        if !allow_thin {
            reasons.push("thin_profile_requires_explicit_opt_in".into());
        } else if !(documented_wing && reviewed) {
            review.push("thin_profile_requires_documented_wing_use_and_review".into());
        }
        warnings.push("Thin-section applicability requires aircraft-specific review; thickness alone cannot establish transonic suitability.".into());
    }
    if require_provenance && !has_provenance {
        review.push("missing_documented_provenance".into());
    }
    if !documented_wing && !reviewed {
        review.push("wing_applicability_unverified".into());
    }
    if require_review && !reviewed {
        reasons.push("not_in_reviewed_allowlist".into());
    }
    warnings.extend(review.iter().cloned());
    warnings.push(
        "Eligibility is a configurable screening policy, not proof of transonic wing suitability."
            .into(),
    );
    let (decision, eligible) = if !reasons.is_empty() {
        ("excluded", false)
    } else if !review.is_empty() {
        ("review", allow_uncertain)
    } else {
        ("accepted", true)
    };
    let mut evidence = json!({"thickness_ratio":thickness,"camber_ratio":camber,"intended_uses":uses,
        "forbidden_uses_matched":matched,"provenance":provenance,"provenance_url":provenance_url,
        "application_reviewed":reviewed,"documented_wing_use":documented_wing,"user_allowlisted":allowlisted});
    for key in [
        "application_evidence_level",
        "application_evidence_note",
        "application_evidence_terms",
        "references",
        "aircraft_specific_reviewed",
    ] {
        if let Some(value) = meta.get(key) {
            evidence[key] = value.clone();
        }
    }
    Ok(
        json!({"ok":true,"airfoil_id":identifier,"eligible":eligible,"decision":decision,
        "provisional":decision=="review","reasons":reasons,"warnings":warnings,"evidence":evidence}),
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    fn wing() -> Value {
        json!({"profile":"x","thickness_ratio":0.12,"camber_ratio":0.02,
        "intended_uses":["wing"],"provenance":"documented wing application"})
    }

    #[test]
    fn documented_wing_accepted_and_names_never_classify() {
        let mut meta = wing();
        meta["profile"] = json!("Rotor helicopter propeller-looking-name");
        let result = eligibility(&meta, &json!({}));
        assert_eq!(result["decision"], "accepted");
        assert_eq!(result["eligible"], true);
    }
    #[test]
    fn explicit_applications_excluded_even_when_allowlisted() {
        for application in [
            "rotorcraft",
            "ROTOR BLADE",
            "helicopter",
            "propeller-blade",
            "wind_turbine",
        ] {
            let mut meta = wing();
            meta["intended_uses"] = json!([application]);
            let result = eligibility(&meta, &json!({"allow_ids":["x"]}));
            assert_eq!(result["eligible"], false, "{application}");
        }
    }
    #[test]
    fn unknowns_provisional_or_strict_with_reasons() {
        let meta = json!({"profile":"unknown"});
        let review = eligibility(&meta, &json!({"unknown_policy":"provisional"}));
        assert_eq!(review["decision"], "review");
        assert_eq!(review["eligible"], true);
        let strict = eligibility(&meta, &json!({"unknown_policy":"strict"}));
        assert_eq!(strict["decision"], "review");
        assert_eq!(strict["eligible"], false);
    }
    #[test]
    fn deny_and_geometry_override_allowlists() {
        let result = eligibility(&wing(), &json!({"allow_ids":"X","deny_ids":"x"}));
        assert_eq!(result["eligible"], false);
        let mut meta = wing();
        meta["thickness_ratio"] = json!(0.3);
        assert_eq!(
            eligibility(&meta, &json!({"allow_ids":["x"]}))["eligible"],
            false
        );
    }
    #[test]
    fn invalid_geometry_rejected_instead_of_treated_as_missing() {
        for value in [json!("0.12"), json!(-0.1), json!(12), json!(true)] {
            let mut meta = wing();
            meta["thickness_ratio"] = value;
            let result = eligibility(&meta, &json!({}));
            assert_eq!(result["eligible"], false);
            assert!(result["reasons"]
                .as_array()
                .unwrap()
                .contains(&json!("invalid_thickness_ratio")));
        }
    }
    #[test]
    fn missing_provenance_needs_review_and_reviewed_allowlist_works() {
        let mut meta = wing();
        meta["provenance"] = json!("");
        assert_eq!(
            eligibility(&meta, &json!({"allow_ids":["x"]}))["decision"],
            "review"
        );
        let mut unknown = wing();
        unknown["intended_uses"] = json!([]);
        assert_eq!(
            eligibility(&unknown, &json!({"reviewed_allowlist":["x"]}))["decision"],
            "accepted"
        );
        assert_eq!(
            eligibility(&wing(), &json!({"require_reviewed_allowlist":true}))["eligible"],
            false
        );
    }
    #[test]
    fn thin_profiles_require_opt_in_documentation_and_review() {
        let mut meta = wing();
        meta["thickness_ratio"] = json!(0.07);
        assert_eq!(eligibility(&meta, &json!({}))["eligible"], false);
        assert_eq!(
            eligibility(&meta, &json!({"allow_thin_profiles":true}))["decision"],
            "review"
        );
        assert_eq!(
            eligibility(
                &meta,
                &json!({"allow_thin_profiles":true,"reviewed_allowlist":["x"]})
            )["decision"],
            "accepted"
        );
        meta["thickness_ratio"] = json!(0.04);
        assert_eq!(
            eligibility(
                &meta,
                &json!({"allow_thin_profiles":true,"allow_ids":["x"]})
            )["eligible"],
            false
        );
    }
    #[test]
    fn percent_aliases_and_inclusive_limits() {
        let meta = json!({"id":"x","thickness_pct":18,"camber_pct":8,"intended_uses":["wing"],"provenance_url":"source"});
        assert_eq!(eligibility(&meta, &json!({}))["decision"], "accepted");
        assert_eq!(
            eligibility(&meta, &json!({"max_camber":0.079}))["eligible"],
            false
        );
    }
    #[test]
    fn malformed_config_returns_explanation_without_panicking() {
        for config in [
            json!({"max_thickness":"bad"}),
            json!({"min_thickness":0.3,"max_thickness":0.2}),
            json!({"unknown_policy":"guess"}),
            json!({"allow_thin_profiles":"false"}),
        ] {
            let result = eligibility(&wing(), &config);
            assert_eq!(result["ok"], false);
            assert!(result["error"].is_string());
        }
    }
    #[test]
    fn cached_primary_evidence_excludes_rotors_and_documents_nasa_exact_profiles() {
        let data: Value = serde_json::from_str(include_str!("../data/airfoil_usage.json")).unwrap();
        assert!(data["coverage"]["documented_forbidden"].as_u64().unwrap() >= 141);
        let mut rotor = data["profiles"]["ames01"].clone();
        rotor["thickness_ratio"] = json!(0.12);
        rotor["camber_ratio"] = json!(0.02);
        assert_eq!(eligibility(&rotor, &json!({}))["eligible"], false);
        for identifier in ["sc20410", "sc20610", "sc20714"] {
            let mut meta = data["profiles"][identifier].clone();
            meta["thickness_ratio"] = json!(0.1);
            meta["camber_ratio"] = json!(0.02);
            let result = eligibility(&meta, &json!({}));
            assert_eq!(result["decision"], "accepted");
            assert_eq!(result["evidence"]["aircraft_specific_reviewed"], false);
            assert_eq!(
                result["evidence"]["application_evidence_level"],
                "documented_airfoil_family"
            );
        }
    }
}
