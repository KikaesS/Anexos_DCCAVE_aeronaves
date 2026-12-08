use crate::{catalog::Catalog, config, eligibility, engine, optimization, scoring, studies};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{
    collections::{BTreeMap, VecDeque},
    fs,
    path::{Path, PathBuf},
    sync::{
        atomic::{AtomicBool, Ordering},
        Arc, Mutex,
    },
    thread,
    time::{Instant, SystemTime, UNIX_EPOCH},
};

pub type Shared = Arc<Mutex<App>>;
/// Tiempo medido por punto y proceso (campaña de 14 perfiles, 462 puntos, 3051 s, 4 procesos).
const SECONDS_PER_POINT: f64 = 26.4;

pub struct App {
    pub root: PathBuf,
    pub config: Value,
    pub job: Value,
    pub rows: Vec<Value>,
    pub raw: Vec<Value>,
    pub best: Value,
    pub case_id: Option<String>,
    pub cancel: Arc<AtomicBool>,
    pub token: String,
}
pub fn save(path: &Path, value: &Value) -> Result<(), String> {
    if let Some(p) = path.parent() {
        fs::create_dir_all(p).map_err(|e| e.to_string())?;
    }
    let tmp = path.with_extension("json.tmp");
    fs::write(
        &tmp,
        serde_json::to_vec_pretty(value).map_err(|e| e.to_string())?,
    )
    .map_err(|e| e.to_string())?;
    fs::rename(tmp, path).map_err(|e| e.to_string())
}
pub fn read(path: &Path) -> Result<Value, String> {
    let s = fs::read_to_string(path).map_err(|e| format!("{}: {e}", path.display()))?;
    serde_json::from_str(s.trim_start_matches('\u{feff}')).map_err(|e| e.to_string())
}
fn stamp() -> u128 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis()
}

impl App {
    pub fn new(root: PathBuf) -> Self {
        let mut cfg = config::defaults(&root);
        if let Ok(v) = read(&root.join("config.json")) {
            if let Ok(v) = config::validate(&root, &v) {
                cfg = v;
            }
        }
        let token = format!(
            "{:x}",
            Sha256::digest(
                format!("{}-{}-{:?}", stamp(), std::process::id(), Instant::now()).as_bytes()
            )
        );
        Self {
            root,
            config: cfg,
            job: json!({"state":"idle","progress":0,"completed":0,"failed":0,"total":0}),
            rows: vec![],
            raw: vec![],
            best: json!({}),
            case_id: None,
            cancel: Arc::new(AtomicBool::new(false)),
            token,
        }
    }
    pub fn active(&self) -> bool {
        ["running", "starting", "preparing", "cancelling"]
            .contains(&self.job["state"].as_str().unwrap_or(""))
    }
    pub fn state(&self) -> Value {
        let caps = config::capabilities(&self.config, &self.root);
        let count = Catalog::load(Path::new(
            self.config["catalog_path"].as_str().unwrap_or(""),
        ))
        .map(|c| c.profiles.len())
        .unwrap_or(0);
        let criteria = caps["criteria"].clone();
        let results = self.rows.iter().map(compact_row).collect::<Vec<_>>();
        let mut best = self.best.clone();
        if let Some(sections) = best.as_object_mut() {
            for choices in sections.values_mut() {
                for key in ["accepted", "provisional"] {
                    if choices[key].is_object() {
                        choices[key] = compact_row(&choices[key]);
                    }
                }
            }
        }
        json!({"config":self.config,"capabilities":caps,"scoring_criteria":criteria,"catalog_count":count,"job":self.job,"results":results,"best":best,"cases":cases(&self.root),"csrf_token":self.token})
    }
}

fn compact_row(row: &Value) -> Value {
    let mut row = row.clone();
    if let Some(m) = row.as_object_mut() {
        for key in [
            "studies",
            "polar",
            "geometry",
            "engine_provenance",
            "native_aerodynamics",
            "native_feasibility",
            "airfoil_metadata",
            "sweep_attempts",
        ] {
            m.remove(key);
        }
        if let Some(v) = m.get_mut("validation").and_then(Value::as_object_mut) {
            v.remove("trials");
        }
    }
    row
}

pub fn assess_section(meta: &Value, cfg: &Value, section: &str) -> Value {
    let mut effective = cfg.clone();
    if let Some(limits) = cfg["section_constraints"].get(section) {
        for key in ["min_thickness", "max_thickness", "max_camber"] {
            if let Some(v) = limits.get(key) {
                effective[key] = v.clone();
            }
        }
    }
    assessment(meta, &effective)
}

pub fn assessment(meta: &Value, cfg: &Value) -> Value {
    let mut mapped = cfg.clone();
    mapped["unknown_policy"] = json!(if cfg["unknown_policy"] == "strict" {
        "strict"
    } else {
        "provisional"
    });
    let mut meta = meta.clone();
    meta["airfoil_id"] = meta["name"].clone();
    if cfg["unknown_policy"] == "allow" {
        mapped["allow_ids"] = json!([meta["name"].clone()]);
    }
    let mut result = eligibility::eligibility(&meta, &mapped);
    if meta["geometry_valid"] != true {
        result["eligible"] = json!(false);
        result["decision"] = json!("excluded");
        result["reasons"] = json!([meta["geometry_reason"].clone()]);
    }
    result
}

/// Tiempo relativo a la malla de 141 nodos, la de la medida de `SECONDS_PER_POINT`.
fn mesh_factor(cfg: &Value) -> f64 {
    cfg["mset_n"]
        .as_f64()
        .or_else(|| cfg["aircraft_overlay"]["mses"]["mset_n"].as_f64())
        .map_or(1., |n| (n / 141.).max(1.))
}

pub fn plan(cfg: &Value) -> Result<(Catalog, Vec<String>, Value), String> {
    let catalog = Catalog::load(Path::new(
        cfg["catalog_path"].as_str().ok_or("Falta catálogo")?,
    ))?;
    let mut candidates = vec![];
    let mut excluded = vec![];
    for (id, meta) in &catalog.profiles {
        let sections: Vec<&str> = if cfg["section"] == "all" {
            vec!["root", "kink", "tip"]
        } else {
            vec![cfg["section"].as_str().unwrap_or("root")]
        };
        let mut eligible = assessment(meta, cfg);
        let section_decisions: Vec<Value> = sections
            .iter()
            .map(|s| assess_section(meta, cfg, s))
            .collect();
        let fit: Vec<&str> = sections
            .iter()
            .zip(&section_decisions)
            .filter(|(_, d)| d["eligible"] == true)
            .map(|(s, _)| *s)
            .collect();
        if !fit.is_empty() {
            eligible["eligible"] = json!(true);
        } else {
            eligible = section_decisions.first().cloned().unwrap_or(eligible);
        }
        let summary = json!({"name":id,"title":meta["title"],"thickness_ratio":meta["thickness_ratio"],"camber_ratio":meta["camber_ratio"],"families":crate::catalog::families(id, meta),"sections":fit,"eligibility":eligible});
        if eligible["eligible"] == true {
            candidates.push(summary);
        } else {
            excluded.push(summary);
        }
    }
    let mut selected: Vec<String> = candidates
        .iter()
        .filter_map(|v| v["name"].as_str().map(str::to_owned))
        .collect();
    if cfg["scan_mode"] == "pilot" {
        let names = config::profile_names(cfg);
        if !names.is_empty() {
            selected.clear();
            for name in names {
                let key = name.to_lowercase();
                let meta = catalog
                    .profiles
                    .get(&key)
                    .ok_or_else(|| format!("Perfil no encontrado: {name}"))?;
                let sections = if cfg["section"] == "all" {
                    vec!["root", "kink", "tip"]
                } else {
                    vec![cfg["section"].as_str().unwrap_or("root")]
                };
                if sections
                    .iter()
                    .any(|s| assess_section(meta, cfg, s)["eligible"] == true)
                    && !selected.contains(&key)
                {
                    selected.push(key);
                }
            }
        }
        selected.truncate(cfg["pilot_limit"].as_u64().unwrap_or(3) as usize);
    }
    let scenarios = studies::conditions(cfg);
    let total_points: usize = scenarios
        .iter()
        .map(|c| {
            c["alpha_points"]
                .as_u64()
                .unwrap_or(cfg["alpha_points"].as_u64().unwrap_or(13)) as usize
                * 3
                * selected.len()
        })
        .sum();
    let preview = json!({"catalog_count":catalog.profiles.len(),"eligible_count":candidates.len(),"excluded_count":excluded.len(),"planned_count":selected.len(),"conditions_count":scenarios.len(),
        "candidates":candidates,"excluded":excluded,"planned_profiles":selected,"sections_count":3,"total_points":total_points,
        "estimated_seconds":total_points as f64*SECONDS_PER_POINT*mesh_factor(cfg)/cfg["workers"].as_f64().unwrap_or(1.).max(1.),"additional_runs":{"adaptive_max_rounds":if cfg["adaptive_sweep"]["enabled"]==true{cfg["adaptive_sweep"]["max_rounds"].clone()}else{json!(0)},"refinement":cfg["refinement"],"combination":cfg["combination"],"shape_optimization":cfg["shape_optimization"],"winglet_optimization":cfg["winglet_optimization"]},
        "warnings":["Estimación orientativa: la convergencia puede alargar mucho el tiempo. El catálogo completo puede requerir horas o días.","ALAS calcula raíz, quiebro y punta en cada ejecución. El selector limita la clasificación.","Los perfiles sin aplicación documentada permanecen provisionales hasta revisión."]});
    Ok((catalog, selected, preview))
}

fn physical_key(cfg: &Value) -> String {
    let mut v = cfg.clone();
    if let Some(m) = v.as_object_mut() {
        for k in [
            "weights",
            "scan_mode",
            "profile_family",
            "pilot_limit",
            "profile_names",
            "resume_case",
            "workers",
            "unknown_policy",
            "reviewed_allowlist",
            "comparison_mode",
            "section_constraints",
            "ranking_constraints",
            "normalization",
            "bounds_mode",
            "bounds",
            "fixed_bounds",
            "robust_quantiles",
            "sensitivity_delta",
            "criteria_order",
            "refinement",
            "combination",
            "shape_optimization",
            "winglet_optimization",
        ] {
            m.remove(k);
        }
        if cfg["adaptive_sweep"]["enabled"] != true {
            m.remove("cl_targets");
            m.remove("target_cl");
        }
    }
    format!(
        "{:x}",
        Sha256::digest(serde_json::to_vec(&v).unwrap_or_default())
    )
}
pub fn safe_case(root: &Path, id: &str) -> Result<PathBuf, String> {
    if id.is_empty()
        || id.len() > 200
        || !id
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || ['_', '-', '.'].contains(&c))
        || id == "."
        || id == ".."
    {
        return Err("Identificador de caso no válido".into());
    }
    Ok(root.join("resultados").join(id))
}
pub fn cases(root: &Path) -> Vec<Value> {
    let mut list = vec![];
    if let Ok(entries) = fs::read_dir(root.join("resultados")) {
        for entry in entries.flatten() {
            if let Ok(doc) = read(&entry.path().join("case.json")) {
                list.push(json!({"id":entry.file_name().to_string_lossy(),"name":doc["name"],"case_dir":entry.path(),"created_at":doc["created_at"],"result_count":read(&entry.path().join("raw_results.json")).ok().and_then(|v|v.as_array().map(Vec::len)).unwrap_or(0)}));
            }
        }
    }
    list.sort_by(|a, b| b["id"].as_str().cmp(&a["id"].as_str()));
    list
}

pub fn rank_all(raw: &[Value], cfg: &Value) -> (Vec<Value>, Value, Value) {
    let mut grouped: BTreeMap<String, Vec<Value>> = BTreeMap::new();
    for source in raw {
        let mut row = source.clone();
        studies::enrich(&mut row, cfg);
        if row["airfoil_metadata"].is_object() {
            let eligibility = assess_section(
                &row["airfoil_metadata"],
                cfg,
                row["section"].as_str().unwrap_or("root"),
            );
            row["eligible"] = eligibility["eligible"].clone();
            row["eligibility"] = eligibility;
        }
        if row["analysis_scope"] == "main_wing_tip_2d_proxy_not_actual_winglet" {
            row["eligibility"]["decision"] = json!("review");
        }
        if cfg["comparison_mode"] == "target" && row["target_requirement_met"] != true {
            row["eligible"] = json!(false);
            row["eligibility"]["eligible"] = json!(false);
            row["eligibility"]["decision"] = json!("excluded");
            row["eligibility"]["reasons"]=json!(["El Cl objetivo no está encerrado entre puntos convergidos o falta una condición requerida."]);
        }
        grouped
            .entry(row["section"].as_str().unwrap_or("root").into())
            .or_default()
            .push(row);
    }
    let mut rows = vec![];
    let mut best = json!({});
    let mut details = json!({});
    for (section, items) in grouped {
        let result = scoring::rank(&items, cfg);
        if let Some(ranked) = result["rows"].as_array() {
            rows.extend(ranked.iter().cloned());
            let top = ranked
                .iter()
                .find(|v| v["valid"] == true && v["provisional"] == true)
                .cloned();
            best[&section] = json!({"accepted":result["best_accepted"],"provisional":top});
        }
        details[&section] = result;
    }
    (rows, best, details)
}

fn finalist_names(ranked: &[Value], limit: usize) -> Vec<String> {
    let groups: Vec<Vec<&Value>> = ["root", "kink", "tip", "wingtip"]
        .iter()
        .map(|s| {
            ranked
                .iter()
                .filter(|r| r["valid"] == true && r["section"] == *s)
                .collect()
        })
        .collect();
    let mut names = vec![];
    for index in 0..groups.iter().map(Vec::len).max().unwrap_or(0) {
        for group in &groups {
            if let Some(name) = group.get(index).and_then(|r| r["profile"].as_str()) {
                if !names.iter().any(|n| n == name) {
                    names.push(name.to_owned());
                    if names.len() >= limit {
                        return names;
                    }
                }
            }
        }
    }
    names
}

fn persist(app: &App) -> Result<(), String> {
    if let Some(id) = &app.case_id {
        let dir = safe_case(&app.root, id)?;
        save(&dir.join("raw_results.json"), &json!(app.raw))?;
        save(&dir.join("ranking_config.json"), &app.config)?;
        save(
            &dir.join("ranking.json"),
            &json!({"results":app.rows,"best":app.best,"weights":app.config["weights"],"job":app.job}),
        )?;
        let (_, _, details) = rank_all(&app.raw, &app.config);
        save(&dir.join("normalization.json"), &details)?;
    }
    Ok(())
}

/// A finished worker queue is not evidence of a successful aerodynamic campaign.
/// Keep computational failures, partial results and unresolved applicability clear.
fn finish_campaign(app: &mut App, cancelled: bool) {
    let valid = app.rows.iter().filter(|row| row["valid"] == true).count();
    let invalid = app.rows.len().saturating_sub(valid);
    let accepted = app
        .rows
        .iter()
        .filter(|row| row["valid"] == true && row["recommended"] == true)
        .count();
    let provisional = app
        .rows
        .iter()
        .filter(|row| row["valid"] == true && row["provisional"] == true)
        .count();
    let partial = app
        .raw
        .iter()
        .filter(|row| row["status"] == "partial")
        .count();
    let error = app.job["error"]
        .as_str()
        .filter(|text| !text.is_empty())
        .map(str::to_owned);
    let ranking_error = if error.is_none() && valid == 0 {
        let (_, _, details) = rank_all(&app.raw, &app.config);
        details.as_object().and_then(|sections| {
            sections.iter().find_map(|(section, result)| {
                result["error"]
                    .as_str()
                    .map(|message| format!("No se pudo clasificar la sección {section}: {message}"))
            })
        })
    } else {
        None
    };
    let (state, message) = if let Some(error) = error.or(ranking_error) {
        ("failed", error)
    } else if cancelled {
        ("cancelled", format!("Ejecución cancelada: {valid} resultados válidos guardados. Los cálculos pendientes no se completaron."))
    } else if valid == 0 {
        ("failed", "No se obtuvo ningún resultado válido para clasificar. Revisa los estados y diagnósticos guardados; no hay una recomendación aceptada.".to_owned())
    } else {
        let state = if invalid > 0
            || partial > 0
            || app.job["failed"].as_u64().unwrap_or(0) > 0
            || app.job["postprocessing_errors"]
                .as_array()
                .is_some_and(|v| !v.is_empty())
        {
            "partial"
        } else {
            "completed"
        };
        let mut message = if state == "partial" {
            format!("Campaña terminada con resultados parciales: {valid} resultados válidos, {invalid} no clasificables y {partial} evaluaciones con convergencia parcial.")
        } else {
            format!("Campaña terminada: {valid} resultados válidos guardados.")
        };
        if accepted == 0 {
            message.push_str(" Sólo hay resultados provisionales; requieren revisión y no hay una recomendación aceptada.");
        } else if provisional > 0 {
            message.push_str(" Los candidatos provisionales siguen pendientes de revisión.");
        }
        message.push_str(" Puedes cambiar los pesos sin repetir MSES.");
        (state, message)
    };
    app.job["state"] = json!(state);
    app.job["message"] = json!(message);
    app.job["valid_results"] = json!(valid);
    app.job["invalid_results"] = json!(invalid);
    app.job["accepted_results"] = json!(accepted);
    app.job["provisional_results"] = json!(provisional);
    app.job["partial_evaluations"] = json!(partial);
}

pub fn start(shared: &Shared, input: &Value) -> Result<Value, String> {
    let (root, cfg) = {
        let app = shared.lock().map_err(|_| "Estado bloqueado")?;
        if app.active() {
            return Err("Ya hay una ejecución activa".into());
        }
        (app.root.clone(), config::validate(&app.root, input)?)
    };
    if config::capabilities(&cfg, &root)["engine_available"] != true {
        return Err(
            "Falta ALAS, MSES, el catálogo o osmapDP. Ejecuta doctor y revisa las rutas.".into(),
        );
    }
    let (catalog, selected, preview) = plan(&cfg)?;
    if selected.is_empty() {
        return Err("Ningún perfil supera los filtros seleccionados".into());
    }
    let resume = cfg["resume_case"].as_str().unwrap_or("");
    let id = if resume.is_empty() {
        format!(
            "Resultados_{}_M_{:.3}_{}",
            engine::safe_name(
                cfg["case_label"]
                    .as_str()
                    .or_else(|| cfg["preset"].as_str())
                    .unwrap_or("avion")
            ),
            cfg["mach"].as_f64().unwrap_or(0.),
            stamp()
        )
    } else {
        resume.into()
    };
    let dir = safe_case(&root, &id)?;
    let mut existing = vec![];
    if !resume.is_empty() {
        let previous = read(&dir.join("case.json"))?;
        if physical_key(&config::validate(&root, &previous["config"])?) != physical_key(&cfg)
            || previous["catalog_sha256"] != catalog.sha256
        {
            return Err("La condición física o el catálogo difieren del caso. Conserva sus condiciones para reanudar; los pesos sí pueden cambiar.".into());
        }
        existing = read(&dir.join("raw_results.json"))
            .ok()
            .and_then(|v| v.as_array().cloned())
            .unwrap_or_default();
    }
    fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    if resume.is_empty() {
        save(
            &dir.join("case.json"),
            &json!({"name":id,"created_at":stamp(),"config":cfg,"physical_key":physical_key(&cfg),"catalog_sha256":catalog.sha256,"version":env!("CARGO_PKG_VERSION")}),
        )?;
        save(&dir.join("selection.json"), &preview)?;
    }
    // A successful profile can be reused. Failed/partial sections are retried.
    let mut pending = vec![];
    let mut reused = 0;
    for profile in selected.clone() {
        let old: Vec<_> = existing
            .iter()
            .filter(|r| r["profile"] == profile)
            .collect();
        if !old.is_empty()
            && old
                .iter()
                .all(|r| r["success"] == true && r["status"] == "ok")
        {
            reused += 1;
        } else {
            existing.retain(|r| r["profile"] != profile);
            pending.push(profile);
        }
    }
    for row in &mut existing {
        if row["airfoil_metadata"].is_object() {
            let mut reassessment = assessment(&row["airfoil_metadata"], &cfg);
            if row["section"] == "wingtip" {
                reassessment["decision"] = json!("review");
            }
            row["eligibility"] = reassessment.clone();
            row["eligible"] = reassessment["eligible"].clone();
        }
    }
    let cancel = Arc::new(AtomicBool::new(false));
    {
        let mut app = shared.lock().map_err(|_| "Estado bloqueado")?;
        app.config = cfg.clone();
        app.case_id = Some(id.clone());
        app.raw = existing;
        app.cancel = cancel.clone();
        for row in &mut app.raw {
            studies::enrich(row, &cfg);
        }
        let (rows, best, _) = rank_all(&app.raw, &cfg);
        app.rows = rows;
        app.best = best;
        app.job = json!({"state":"running","total":selected.len(),"completed":reused,"failed":0,"progress":reused as f64/selected.len() as f64,"case_dir":dir,"message":"MSES ejecutado por ALAS","current_profile":"","logs":[]});
        save(&root.join("config.json"), &cfg)?;
        persist(&app)?;
    }
    let queue = Arc::new(Mutex::new(VecDeque::from(pending)));
    let shared = shared.clone();
    let catalog = Arc::new(catalog);
    thread::spawn(move || {
        let clock = Instant::now();
        let mut handles = vec![];
        for _ in 0..cfg["workers"].as_u64().unwrap_or(1) {
            let app = shared.clone();
            let queue = queue.clone();
            let cfg = cfg.clone();
            let dir = dir.clone();
            let cancel = cancel.clone();
            let catalog = catalog.clone();
            handles.push(thread::spawn(move||loop{
                if cancel.load(Ordering::Relaxed){break;}
                let name=queue.lock().ok().and_then(|mut q|q.pop_front());let Some(name)=name else{break;};
                if let Ok(mut app)=app.lock(){app.job["current_profile"]=json!(name);app.job["message"]=json!(format!("ALAS + MSES: {name}"));}
                let mut run_cfg=cfg.clone();let proxy=cfg["section"]=="wingtip";if proxy{run_cfg["section"]=json!("tip");}
                let result=studies::run(&run_cfg,&name,&dir,&cancel);
                let mut records=result.unwrap_or_else(|error|["root","kink","tip"].iter().map(|section|json!({"profile":name,"section":section,"status":"failed","success":false,"error":error,"metrics":{}})).collect());
                let chosen=cfg["section"].as_str().unwrap_or("all");records.retain(|r|chosen=="all" || r["section"]==if proxy{"tip"}else{chosen});
                let meta=catalog.profiles.get(&name).cloned().unwrap_or_else(||json!({}));
                for record in &mut records{let section_eligibility=assess_section(&meta,&cfg,record["section"].as_str().unwrap_or("root"));record["eligibility"]=section_eligibility.clone();record["eligible"]=section_eligibility["eligible"].clone();record["airfoil_metadata"]=meta.clone();if let Some(m)=record["airfoil_metadata"].as_object_mut(){m.remove("coordinates");}
                    record["condition_id"]=json!(format!("{}-{}",physical_key(&cfg),record["section"].as_str().unwrap_or("root")));
                    if proxy{record["section"]=json!("wingtip");record["provisional"]=json!(true);record["analysis_scope"]=json!("main_wing_tip_2d_proxy_not_actual_winglet");record["eligibility"]["decision"]=json!("review");}
                }
                let failed=records.iter().any(|r|r["success"]!=true);
                if let Ok(mut state)=app.lock(){state.raw.extend(records);state.job["completed"]=json!(state.job["completed"].as_u64().unwrap_or(0)+1);if failed{state.job["failed"]=json!(state.job["failed"].as_u64().unwrap_or(0)+1);}
                    state.job["progress"]=json!(state.job["completed"].as_f64().unwrap_or(0.)/state.job["total"].as_f64().unwrap_or(1.));state.job["elapsed_seconds"]=json!(clock.elapsed().as_secs_f64());
                    let (rows,best,_)=rank_all(&state.raw,&state.config);state.rows=rows;state.best=best;if let Err(e)=persist(&state){state.job["message"]=json!(e);state.job["error"]=json!(e);cancel.store(true,Ordering::Relaxed);}
                }
            }));
        }
        for handle in handles {
            if handle.join().is_err() {
                cancel.store(true, Ordering::Relaxed);
                if let Ok(mut app) = shared.lock() {
                    app.job["error"] = json!(
                        "Un trabajador terminó inesperadamente; revisa las salidas guardadas."
                    );
                }
            }
        }
        if !cancel.load(Ordering::Relaxed) {
            let snapshot = shared.lock().ok().map(|s| (s.raw.clone(), s.rows.clone()));
            if let Some((raw, ranked)) = snapshot {
                let mut post_errors = vec![];
                if cfg["refinement"]["enabled"] == true {
                    let names = finalist_names(
                        &ranked,
                        cfg["refinement"]["top_n"].as_u64().unwrap_or(3) as usize,
                    );
                    for name in names {
                        if cancel.load(Ordering::Relaxed) {
                            break;
                        }
                        if let Ok(mut app) = shared.lock() {
                            app.job["message"] =
                                json!(format!("Validación numérica del finalista {name}"));
                            app.job["current_profile"] = json!(name);
                        }
                        let baseline: Vec<Value> = raw
                            .iter()
                            .filter(|r| r["profile"] == name)
                            .cloned()
                            .collect();
                        match studies::validate_finalist(&cfg, &name, &dir, &cancel, &baseline) {
                            Ok(validated) => {
                                if validated
                                    .iter()
                                    .any(|r| r["validation"]["complete"] != true)
                                {
                                    post_errors.push(format!("Refinado incompleto de {name}; consulta su evidencia de validación."));
                                }
                                if let Ok(mut app) = shared.lock() {
                                    app.raw.retain(|r| r["profile"] != name);
                                    app.raw.extend(validated);
                                    let (rows, best, _) = rank_all(&app.raw, &cfg);
                                    app.rows = rows;
                                    app.best = best;
                                    if let Err(e) = persist(&app) {
                                        post_errors.push(e);
                                    }
                                }
                            }
                            Err(e) => post_errors.push(format!("Refinado {name}: {e}")),
                        }
                    }
                }
                if !cancel.load(Ordering::Relaxed) {
                    if let Ok(mut app) = shared.lock() {
                        app.job["message"] =
                            json!("Evaluando combinaciones y optimizaciones habilitadas");
                    }
                    match optimization::run(&cfg, &raw, &dir, &cancel) {
                        Ok(report) => {
                            for key in ["combination", "shape_optimization", "winglet_optimization"]
                            {
                                if cfg[key]["enabled"] == true
                                    && report[key]["state"] != "completed"
                                {
                                    post_errors.push(format!(
                                        "{key}: {} ({})",
                                        report[key]["state"],
                                        report[key]["reason"]
                                            .as_str()
                                            .unwrap_or("Consulta el informe de la búsqueda")
                                    ));
                                }
                            }
                            if let Err(e) = save(&dir.join("optimizaciones.json"), &report) {
                                post_errors.push(e);
                            }
                        }
                        Err(e) => post_errors.push(e),
                    }
                }
                if !post_errors.is_empty() {
                    if let Ok(mut app) = shared.lock() {
                        app.job["postprocessing_errors"] = json!(post_errors);
                    }
                }
            }
        }
        if let Ok(mut app) = shared.lock() {
            app.job["current_profile"] = json!("");
            app.job["elapsed_seconds"] = json!(clock.elapsed().as_secs_f64());
            finish_campaign(&mut app, cancel.load(Ordering::Relaxed));
            if let Err(error) = export_recommendation(&app) {
                app.job["error"] =
                    json!(format!("No se pudo actualizar la recomendación: {error}"));
                finish_campaign(&mut app, cancel.load(Ordering::Relaxed));
            }
            if let Err(error) = persist(&app) {
                app.job["error"] = json!(format!(
                    "No se pudieron guardar los resultados finales: {error}"
                ));
                finish_campaign(&mut app, cancel.load(Ordering::Relaxed));
            }
        }
    });
    Ok(
        json!({"ok":true,"case_id":id,"case_dir":safe_case(&root,&id)?,"planned_count":selected.len()}),
    )
}

pub fn rescore(app: &mut App, input: &Value) -> Result<Value, String> {
    if let Some(id) = input["case_id"].as_str().filter(|s| !s.is_empty()) {
        if app.active() {
            return Err("Espera o cancela antes de cargar otro caso".into());
        }
        let dir = safe_case(&app.root, id)?;
        let doc = read(&dir.join("case.json"))?;
        app.config = config::validate(
            &app.root,
            &read(&dir.join("ranking_config.json")).unwrap_or_else(|_| doc["config"].clone()),
        )?;
        app.raw = read(&dir.join("raw_results.json"))?
            .as_array()
            .cloned()
            .ok_or("Resultados no válidos")?;
        app.case_id = Some(id.into());
        app.job = read(&dir.join("ranking.json"))
            .ok()
            .and_then(|j| j.get("job").cloned())
            .filter(Value::is_object)
            .unwrap_or_else(|| json!({"state":"completed","total":0,"completed":0}));
        app.job["case_dir"] = json!(dir);
        app.job["message"] = json!("Caso guardado cargado: no se repitió el solver");
    }
    let mut patch = app.config.clone();
    for key in [
        "weights",
        "reviewed_allowlist",
        "unknown_policy",
        "cl_targets",
        "target_cl",
        "comparison_mode",
        "ranking_constraints",
        "section_constraints",
        "normalization",
        "fixed_bounds",
        "robust_quantiles",
        "sensitivity_delta",
        "criteria_order",
    ] {
        if input.get(key).is_some() {
            patch[key] = input[key].clone();
        }
    }
    app.config = config::validate(&app.root, &patch)?;
    // Review choices may change after the runs; apply them to the saved evidence.
    for row in &mut app.raw {
        studies::enrich(row, &app.config);
        if row["airfoil_metadata"].is_object() {
            let mut result = assessment(&row["airfoil_metadata"], &app.config);
            if row["section"] == "wingtip" {
                result["decision"] = json!("review");
            }
            row["eligibility"] = result.clone();
            row["eligible"] = result["eligible"].clone();
        }
    }
    let (rows, best, details) = rank_all(&app.raw, &app.config);
    app.rows = rows;
    app.best = best;
    if !app.active() {
        let cancelled = app.job["state"] == "cancelled";
        finish_campaign(app, cancelled);
    }
    persist(app)?;
    if let Some(id) = &app.case_id {
        save(
            &safe_case(&app.root, id)?.join("normalization.json"),
            &details,
        )?;
    }
    export_recommendation(app)?;
    Ok(json!({"ok":true,"results":app.rows,"best":app.best}))
}

pub fn quality(app: &App) -> Value {
    json!({"results":app.raw.iter().map(|r|json!({"profile":r["profile"],"section":r["section"],"status":r["status"],"quality":r["quality"],"metrics":r["metrics"],"condition":r["condition"],"studies":r["studies"],"validation":r["validation"]})).collect::<Vec<_>>(),"warnings":["La convergencia numérica no sustituye una validación experimental.","Cl objetivo es local y debe proceder del caso de diseño; los valores iniciales son ejemplos.","Un pico numérico encerrado no certifica la pérdida física del ala."]})
}
pub fn sensitivity(app: &App, section: &str) -> Value {
    let records: Vec<Value> = app
        .raw
        .iter()
        .filter(|r| r["section"] == section)
        .cloned()
        .collect();
    let (prepared, _, _) = rank_all(&records, &app.config);
    json!({"section":section,"analysis":scoring::sensitivity(&prepared,&app.config)})
}
pub fn optimizations(app: &App) -> Value {
    app.case_id
        .as_ref()
        .and_then(|id| safe_case(&app.root, id).ok())
        .and_then(|d| read(&d.join("optimizaciones.json")).ok())
        .unwrap_or_else(|| json!({"message":"Aún no se han ejecutado optimizaciones adicionales."}))
}

fn export_recommendation(app: &App) -> Result<(), String> {
    let Some(id) = &app.case_id else {
        return Ok(());
    };
    let dir = safe_case(&app.root, id)?;
    let accepted_profile = |section: &str| {
        let candidate = &app.best[section]["accepted"];
        if candidate["valid"] == true
            && candidate["recommended"] == true
            && candidate["provisional"] != true
            && candidate["eligibility"]["decision"] == "accepted"
        {
            candidate["profile"].as_str()
        } else {
            None
        }
    };
    let root = accepted_profile("root");
    let tip = accepted_profile("tip");
    let overlay_path = dir.join("Recomendacion_raiz_punta_ALAS.json");
    let summary = json!({"by_section":app.best,"root_tip_config":if root.is_some()&&tip.is_some(){json!("Recomendacion_raiz_punta_ALAS.json")}else{Value::Null},"warning":"Selección seccional; la combinación necesita validación 3D y estructural. Los provisionales no se exportan como recomendación aceptada."});
    if let (Some(root), Some(tip)) = (root, tip) {
        let mut overlay = engine::alas_overlay(&app.config, root)?;
        overlay["geometry"]["wing"]["root_airfoil"] = json!(root);
        overlay["geometry"]["wing"]["tip_airfoil"] = json!(tip);
        save(&overlay_path, &overlay)?;
    } else {
        // A later review can invalidate a prior export. Do not leave a stale
        // accepted overlay beside the updated no-recommendation summary.
        save(&dir.join("recomendaciones.json"), &summary)?;
        match fs::remove_file(&overlay_path) {
            Ok(()) => (),
            Err(error) if error.kind() == std::io::ErrorKind::NotFound => (),
            Err(error) => return Err(error.to_string()),
        }
    }
    save(&dir.join("recomendaciones.json"), &summary)
}

pub fn csv(rows: &[Value]) -> String {
    let mut fields = vec![
        "profile",
        "section",
        "status",
        "score",
        "efficiency",
        "cd_min",
        "cl_max_sampled",
        "converged_points",
        "total_points",
        "provisional",
        "valid",
        "recommended",
        "eligibility_decision",
        "evaluation_status",
        "cl_max_label",
    ];
    let criteria = scoring::criteria();
    if let Some(registered) = criteria.as_array() {
        for criterion in registered {
            if let Some(key) = criterion["key"].as_str() {
                if !fields.contains(&key) {
                    fields.push(key);
                }
            }
        }
    }
    for key in [
        "cl_target",
        "alpha_at_target_deg",
        "target_status",
        "design_cl",
        "design_cd",
        "design_ld",
        "mission_complete",
        "numerical_lift_peak_bracketed",
        "low_speed_case_verified",
        "validation_complete",
        "validation_max_relative_cd_change",
    ] {
        fields.push(key);
    }
    let mut out = fields.join(",") + "\r\n";
    for row in rows {
        let cells: Vec<_> = fields
            .iter()
            .map(|key| {
                let v = match *key {
                    "eligibility_decision" => &row["eligibility"]["decision"],
                    "cl_max_label" => &row["metrics"]["cl_max_label"],
                    "validation_complete" => &row["validation"]["complete"],
                    "validation_max_relative_cd_change" => {
                        &row["validation"]["max_relative_cd_change"]
                    }
                    _ => row.get(*key).unwrap_or(&row["metrics"][*key]),
                };
                let text = if v.is_null() {
                    String::new()
                } else if let Some(s) = v.as_str() {
                    s.to_owned()
                } else {
                    v.to_string()
                };
                format!("\"{}\"", text.replace('"', "\"\""))
            })
            .collect();
        out.push_str(&(cells.join(",") + "\r\n"));
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn case_paths_cannot_escape() {
        assert!(safe_case(Path::new("."), "../outside").is_err());
        assert!(safe_case(Path::new("."), "..\\outside").is_err());
    }
    #[test]
    fn rank_groups_sections() {
        let row = |sec: &str| json!({"profile":"test","section":sec,"success":true,"eligible":true,"eligibility":{"decision":"accepted","eligible":true},"metrics":{"efficiency":50.,"cd_min":0.01,"cl_max_sampled":1.1,"valid_points":3}});
        let (rows, best, _) = rank_all(&[row("root"), row("tip")], &json!({}));
        assert_eq!(rows.len(), 2);
        assert!(best["root"]["accepted"].is_object(), "{}", json!(rows));
    }
    #[test]
    fn scoring_changes_are_not_physics_changes() {
        let a = json!({"mach":0.78,"weights":{"efficiency":50}});
        let b = json!({"mach":0.78,"weights":{"efficiency":10}});
        assert_eq!(physical_key(&a), physical_key(&b));
    }
    #[test]
    fn finalists_cover_section_leaders_before_runners_up() {
        let row = |s: &str, p: &str| json!({"section":s,"profile":p,"valid":true});
        let rows = vec![
            row("kink", "k"),
            row("kink", "k2"),
            row("kink", "k3"),
            row("root", "r"),
            row("tip", "t"),
        ];
        assert_eq!(finalist_names(&rows, 3), vec!["r", "k", "t"]);
    }
    fn ranked_app(raw: Vec<Value>) -> App {
        let mut app = App::new(PathBuf::from("."));
        let (rows, best, _) = rank_all(&raw, &json!({}));
        app.raw = raw;
        app.rows = rows;
        app.best = best;
        app.job = json!({"state":"running","failed":0});
        app
    }
    fn valid_row(profile: &str, provisional: bool) -> Value {
        json!({"profile":profile,"section":"root","status":"ok","success":true,"eligible":true,
            "eligibility":{"eligible":true,"decision":if provisional {"review"} else {"accepted"}},
            "metrics":{"efficiency":50.,"cd_min":0.01,"cl_max_sampled":1.1,"valid_points":3,"attempted_points":3}})
    }
    #[test]
    fn all_timed_out_campaign_is_failed_with_no_winner() {
        let mut app = ranked_app(vec![
            json!({"profile":"timed_out","section":"root","status":"timeout","success":false,"metrics":{}}),
        ]);
        finish_campaign(&mut app, false);
        assert_eq!(app.job["state"], "failed");
        assert_eq!(app.job["valid_results"], 0);
        assert!(app.job["message"]
            .as_str()
            .unwrap()
            .contains("ningún resultado válido"));
        assert!(app.best["root"]["accepted"].is_null());
        assert!(app.rows[0]["score"].is_null());
    }
    #[test]
    fn mixed_success_and_failure_are_partial_not_full_success() {
        let mut app = ranked_app(vec![
            valid_row("valid", false),
            json!({"profile":"failed","section":"root","status":"timeout","success":false,"metrics":{}}),
        ]);
        finish_campaign(&mut app, false);
        assert_eq!(app.job["state"], "partial");
        assert_eq!(app.job["valid_results"], 1);
        assert_eq!(app.job["invalid_results"], 1);
        let mut partial = valid_row("partial", false);
        partial["status"] = json!("partial");
        partial["metrics"]["attempted_points"] = json!(5);
        let mut app = ranked_app(vec![partial]);
        finish_campaign(&mut app, false);
        assert_eq!(app.job["state"], "partial");
        assert_eq!(app.job["partial_evaluations"], 1);
    }
    #[test]
    fn successful_but_provisional_campaign_does_not_claim_accepted_winner() {
        let mut app = ranked_app(vec![valid_row("unknown", true)]);
        finish_campaign(&mut app, false);
        assert_eq!(app.job["state"], "completed");
        assert_eq!(app.job["accepted_results"], 0);
        assert!(app.job["message"]
            .as_str()
            .unwrap()
            .contains("no hay una recomendación aceptada"));
        assert!(app.best["root"]["accepted"].is_null());
        assert_eq!(app.best["root"]["provisional"]["profile"], "unknown");
    }
    #[test]
    fn cancellation_and_infrastructure_error_are_preserved() {
        let mut app = ranked_app(vec![]);
        finish_campaign(&mut app, true);
        assert_eq!(app.job["state"], "cancelled");
        app.job["error"] = json!("No se pudieron guardar los resultados");
        finish_campaign(&mut app, true);
        assert_eq!(app.job["state"], "failed");
        assert_eq!(app.job["message"], app.job["error"]);
    }
    #[test]
    fn csv_preserves_failure_and_provisional_status_without_numeric_winner() {
        let app = ranked_app(vec![
            json!({"profile":"timeout","section":"root","status":"timeout","success":false,"metrics":{}}),
            valid_row("unknown", true),
        ]);
        let csv = csv(&app.rows);
        assert!(csv
            .lines()
            .next()
            .unwrap()
            .contains("eligibility_decision,evaluation_status,cl_max_label"));
        let failure = csv
            .lines()
            .find(|line| line.starts_with("\"timeout\""))
            .unwrap();
        assert!(failure.contains("\"failed\",\"\",\"\""));
        assert!(failure.contains("\"timeout\""));
        let provisional = csv
            .lines()
            .find(|line| line.starts_with("\"unknown\""))
            .unwrap();
        assert!(provisional.contains("\"review\""));
        assert!(provisional.contains("\"false\",\"review\""));
    }
    #[test]
    fn finer_mesh_lengthens_the_estimate() {
        assert_eq!(mesh_factor(&json!({})), 1.);
        assert_eq!(mesh_factor(&json!({"mset_n":282})), 2.);
        assert_eq!(mesh_factor(&json!({"mset_n":101})), 1.);
        assert_eq!(
            mesh_factor(&json!({"aircraft_overlay":{"mses":{"mset_n":282}}})),
            2.
        );
    }
    #[test]
    fn losing_accepted_status_removes_stale_overlay() {
        let root = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
            .join("target")
            .join(format!(
                "airfoil_export_test_{}_{}",
                std::process::id(),
                stamp()
            ));
        let mut app = App::new(root.clone());
        app.case_id = Some("case".into());
        let dir = root.join("resultados").join("case");
        fs::create_dir_all(&dir).unwrap();
        let overlay = dir.join("Recomendacion_raiz_punta_ALAS.json");
        fs::write(&overlay, "previous accepted recommendation").unwrap();
        app.best = json!({"root":{"accepted":{"profile":"unverified","valid":true,"recommended":false,"provisional":true,"eligibility":{"decision":"review"}}}});
        export_recommendation(&app).unwrap();
        assert!(!overlay.exists());
        let summary = read(&dir.join("recomendaciones.json")).unwrap();
        assert!(summary["root_tip_config"].is_null());
        fs::remove_file(dir.join("recomendaciones.json")).unwrap();
        fs::remove_dir(&dir).unwrap();
        fs::remove_dir(root.join("resultados")).unwrap();
        fs::remove_dir(root).unwrap();
    }
}
