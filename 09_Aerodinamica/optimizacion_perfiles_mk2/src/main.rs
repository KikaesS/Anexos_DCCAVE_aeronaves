#![recursion_limit = "512"]
mod aero_metrics;
mod catalog;
mod config;
mod eligibility;
mod engine;
mod optimization;
mod scoring;
mod service;
mod studies;

use serde_json::{json, Value};
use std::{
    env, fs,
    io::Read,
    path::{Path, PathBuf},
    sync::{
        atomic::{AtomicBool, Ordering},
        Arc, Mutex,
    },
    thread,
    time::Duration,
};
use tiny_http::{Header, Method, Response, Server, StatusCode};

fn arg(args: &[String], key: &str) -> Option<String> {
    args.windows(2).find(|a| a[0] == key).map(|a| a[1].clone())
}
fn json_file(path: &str) -> Result<Value, String> {
    service::read(Path::new(path))
}
fn best_summary(best: &Value) -> Value {
    let mut summary = serde_json::Map::new();
    if let Some(sections) = best.as_object() {
        for (section, options) in sections {
            let mut winners = serde_json::Map::new();
            for kind in ["accepted", "provisional"] {
                let winner = &options[kind];
                winners.insert(kind.into(), if winner.is_object() {
                    json!({"profile":winner["profile"],"score":winner["score"],"metrics":winner["metrics"],"status":winner["status"]})
                } else { Value::Null });
            }
            summary.insert(section.clone(), Value::Object(winners));
        }
    }
    Value::Object(summary)
}
fn decode(text: &str) -> String {
    let mut bytes = vec![];
    let data = text.as_bytes();
    let mut i = 0;
    while i < data.len() {
        if data[i] == b'%' && i + 2 < data.len() {
            if let Ok(hex) = std::str::from_utf8(&data[i + 1..i + 3]) {
                if let Ok(v) = u8::from_str_radix(hex, 16) {
                    bytes.push(v);
                    i += 3;
                    continue;
                }
            }
        }
        bytes.push(if data[i] == b'+' { b' ' } else { data[i] });
        i += 1;
    }
    String::from_utf8_lossy(&bytes).into_owned()
}
fn query(url: &str, key: &str) -> Option<String> {
    url.split_once('?').and_then(|(_, q)| {
        q.split('&').find_map(|part| {
            let (k, v) = part.split_once('=')?;
            if k == key {
                Some(decode(v))
            } else {
                None
            }
        })
    })
}
fn response(body: Vec<u8>, mime: &str, status: u16) -> Response<std::io::Cursor<Vec<u8>>> {
    let mut out = Response::from_data(body).with_status_code(StatusCode(status));
    for (k,v) in [("Content-Type",mime),("X-Content-Type-Options","nosniff"),("Cache-Control","no-store"),("Content-Security-Policy","default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'")] {
        if let Ok(header)=Header::from_bytes(k,v){out.add_header(header);}
    }
    out
}

/// Página base con la capa de uso (estilos y pasos) incrustada.
fn page() -> String {
    include_str!("../web/index.html")
        .replacen(
            "</head>",
            concat!("<style>", include_str!("../web/ux.css"), "</style></head>"),
            1,
        )
        .replacen(
            "</body>",
            concat!("<script>", include_str!("../web/ux.js"), "</script></body>"),
            1,
        )
}

/// Con `idle_exit`, el servicio termina tras ese tiempo sin peticiones ni cálculos.
fn serve(
    app: service::Shared,
    port: u16,
    no_browser: bool,
    idle_exit: Option<Duration>,
) -> Result<(), String> {
    let server = Server::http(("127.0.0.1", port)).map_err(|e| e.to_string())?;
    let address = server.server_addr().to_ip().ok_or("No hay dirección TCP")?;
    let url = format!("http://127.0.0.1:{}/", address.port());
    println!("Optimizador de perfiles MK2 — Rust + ALAS/MSES\n{url}\nCierra con Ctrl+C. Los resultados se guardan automáticamente.");
    if !no_browser {
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            let _ = std::process::Command::new("rundll32.exe")
                .args(["url.dll,FileProtocolHandler", &url])
                .creation_flags(0x0800_0000)
                .spawn();
        }
    }
    let stop = Arc::new(AtomicBool::new(false));
    let signal = stop.clone();
    let app_signal = app.clone();
    let _ = ctrlc::set_handler(move || {
        signal.store(true, Ordering::Relaxed);
        if let Ok(state) = app_signal.lock() {
            state.cancel.store(true, Ordering::Relaxed);
        }
    });
    let mut last = std::time::Instant::now();
    while !stop.load(Ordering::Relaxed) {
        let mut request = match server.recv_timeout(Duration::from_millis(250)) {
            Ok(Some(r)) => r,
            Ok(None) => {
                if app.lock().map(|s| s.active()).unwrap_or(false) {
                    last = std::time::Instant::now();
                } else if idle_exit.is_some_and(|limit| last.elapsed() > limit) {
                    break;
                }
                continue;
            }
            Err(e) => return Err(e.to_string()),
        };
        last = std::time::Instant::now();
        let path = request.url().split('?').next().unwrap_or("/").to_owned();
        let req_url = request.url().to_owned();
        let method = request.method().clone();
        let host = request
            .headers()
            .iter()
            .find(|h| h.field.equiv("Host"))
            .map(|h| h.value.as_str())
            .unwrap_or("");
        if host != format!("127.0.0.1:{}", address.port())
            && host != format!("localhost:{}", address.port())
        {
            let _ = request.respond(response(
                b"Host no admitido".to_vec(),
                "text/plain; charset=utf-8",
                403,
            ));
            continue;
        }
        if method == Method::Post {
            let token = request
                .headers()
                .iter()
                .find(|h| h.field.equiv("X-CSRF-Token"))
                .map(|h| h.value.as_str())
                .unwrap_or("");
            let expected = app.lock().map_err(|_| "Estado bloqueado")?.token.clone();
            let origin = request
                .headers()
                .iter()
                .find(|h| h.field.equiv("Origin"))
                .map(|h| h.value.as_str())
                .unwrap_or("");
            let valid_origin = origin.is_empty()
                || origin == url.trim_end_matches('/')
                || origin == format!("http://localhost:{}", address.port());
            if token != expected || !valid_origin {
                let _ = request.respond(response(
                    serde_json::to_vec(
                        &json!({"error":"Solicitud local no autorizada; recarga la página"}),
                    )
                    .unwrap_or_default(),
                    "application/json",
                    403,
                ));
                continue;
            }
        }
        let mut body = String::new();
        let mut limited = request.as_reader().take(2_100_000);
        let _ = limited.read_to_string(&mut body);
        if body.len() > 2_000_000 {
            let _ = request.respond(response(
                b"Peticion demasiado grande".to_vec(),
                "text/plain",
                413,
            ));
            continue;
        }
        let input: Value = if body.is_empty() {
            json!({})
        } else {
            match serde_json::from_str(&body) {
                Ok(v) => v,
                Err(e) => {
                    let _ = request.respond(response(
                        serde_json::to_vec(&json!({"error":e.to_string()})).unwrap_or_default(),
                        "application/json",
                        400,
                    ));
                    continue;
                }
            }
        };
        if method == Method::Get && path == "/" {
            let _ = request.respond(response(
                page().into_bytes(),
                "text/html; charset=utf-8",
                200,
            ));
            continue;
        }
        let result: Result<(Value, Option<String>), String> = (|| match (method, path.as_str()) {
            (Method::Get, "/api/state") => {
                Ok((app.lock().map_err(|_| "Estado bloqueado")?.state(), None))
            }
            (Method::Get, "/api/criteria") => Ok((scoring::criteria(), None)),
            (Method::Get, "/api/quality") => Ok((
                service::quality(&*app.lock().map_err(|_| "Estado bloqueado")?),
                None,
            )),
            (Method::Get, "/api/sensitivity") => {
                let section = query(&req_url, "section").unwrap_or_else(|| "root".into());
                if !["root", "kink", "tip", "wingtip"].contains(&section.as_str()) {
                    return Err("Sección no admitida".into());
                }
                Ok((
                    service::sensitivity(&*app.lock().map_err(|_| "Estado bloqueado")?, &section),
                    None,
                ))
            }
            (Method::Get, "/api/optimizations") => Ok((
                service::optimizations(&*app.lock().map_err(|_| "Estado bloqueado")?),
                None,
            )),
            (Method::Post, "/api/preview") => {
                let root = app.lock().map_err(|_| "Estado bloqueado")?.root.clone();
                let cfg = config::validate(&root, &input)?;
                let (_, _, preview) = service::plan(&cfg)?;
                Ok((preview, None))
            }
            (Method::Post, "/api/run") => Ok((service::start(&app, &input)?, None)),
            (Method::Post, "/api/cancel") => {
                let mut state = app.lock().map_err(|_| "Estado bloqueado")?;
                state.cancel.store(true, Ordering::Relaxed);
                if state.active() {
                    state.job["state"] = json!("cancelling");
                }
                Ok((json!({"ok":true}), None))
            }
            (Method::Post, "/api/rescore") => Ok((
                service::rescore(&mut *app.lock().map_err(|_| "Estado bloqueado")?, &input)?,
                None,
            )),
            (Method::Post, "/api/shutdown") => {
                let state = app.lock().map_err(|_| "Estado bloqueado")?;
                state.cancel.store(true, Ordering::Relaxed);
                stop.store(true, Ordering::Relaxed);
                Ok((json!({"ok":true}), None))
            }
            (Method::Get, "/api/profile") => {
                let state = app.lock().map_err(|_| "Estado bloqueado")?;
                let library = catalog::load(Path::new(
                    state.config["catalog_path"]
                        .as_str()
                        .ok_or("Falta catálogo")?,
                ))?;
                let name = query(&req_url, "name").unwrap_or_default().to_lowercase();
                Ok((
                    library
                        .profiles
                        .get(&name)
                        .cloned()
                        .ok_or("Perfil no encontrado")?,
                    None,
                ))
            }
            (Method::Get, "/api/polar") => {
                let state = app.lock().map_err(|_| "Estado bloqueado")?;
                let name = query(&req_url, "profile").unwrap_or_default();
                let section = query(&req_url, "section").unwrap_or_else(|| "root".into());
                let row = state
                    .raw
                    .iter()
                    .find(|r| r["profile"] == name && r["section"] == section)
                    .ok_or("Polar no encontrada")?;
                let mut document = row.clone();
                document["cases"]=json!(row["studies"].as_array().unwrap_or(&vec![]).iter().map(|r|json!({"id":r["study"]["id"],"label":r["study"]["label"],"kind":r["study"]["kind"],"condition":r["condition"],"polar":r["polar"],"metrics":r["metrics"],"quality":r["quality"]})).collect::<Vec<_>>());
                Ok((document, None))
            }
            (Method::Get, "/api/results.json") | (Method::Get, "/api/results.csv") => {
                let state = app.lock().map_err(|_| "Estado bloqueado")?;
                let mut rows = state.rows.clone();
                let mut data = json!({"results":rows,"best":state.best,"config":state.config});
                if let Some(id) = query(&req_url, "case_id").filter(|s| !s.is_empty()) {
                    let case_dir = service::safe_case(&state.root, &id)?;
                    data = service::read(&case_dir.join("ranking.json"))?;
                    rows = data["results"].as_array().cloned().unwrap_or_default();
                }
                if path.ends_with(".csv") {
                    Ok((Value::Null, Some(service::csv(&rows))))
                } else {
                    Ok((data, None))
                }
            }
            (Method::Get, "/api/recommendation") => {
                let state = app.lock().map_err(|_| "Estado bloqueado")?;
                let id = query(&req_url, "case_id")
                    .or_else(|| state.case_id.clone())
                    .ok_or("No hay caso")?;
                let case_dir = service::safe_case(&state.root, &id)?;
                Ok((
                    service::read(&case_dir.join("Recomendacion_raiz_punta_ALAS.json"))?,
                    None,
                ))
            }
            _ => Err("Ruta no encontrada".into()),
        })();
        let output = match result {
            Ok((_, Some(csv))) => response(csv.into_bytes(), "text/csv; charset=utf-8", 200),
            Ok((value, None)) => response(
                serde_json::to_vec(&value).unwrap_or_default(),
                "application/json; charset=utf-8",
                200,
            ),
            Err(error) => response(
                serde_json::to_vec(&json!({"error":error})).unwrap_or_default(),
                "application/json; charset=utf-8",
                400,
            ),
        };
        let _ = request.respond(output);
    }
    for _ in 0..80 {
        if !app.lock().map_err(|_| "Estado bloqueado")?.active() {
            break;
        }
        thread::sleep(Duration::from_millis(100));
    }
    Ok(())
}

fn run() -> Result<(), String> {
    let args: Vec<String> = env::args().skip(1).collect();
    let command = args.first().map(String::as_str).unwrap_or("gui");
    let root = arg(&args, "--project")
        .map(PathBuf::from)
        .unwrap_or_else(config::project_root);
    fs::create_dir_all(&root).map_err(|e| e.to_string())?;
    let shared = Arc::new(Mutex::new(service::App::new(root.clone())));
    let mut cfg = shared
        .lock()
        .map_err(|_| "Estado bloqueado")?
        .config
        .clone();
    if let Some(path) = arg(&args, "--config") {
        cfg = config::validate(&root, &json_file(&path)?)?;
    }
    if let Some(names) = arg(&args, "--profiles") {
        cfg["profile_names"] = json!(names);
        cfg["scan_mode"] = json!("pilot");
    }
    if let Some(id) = arg(&args, "--resume") {
        cfg["resume_case"] = json!(id);
    }
    if args.iter().any(|s| s == "--all") {
        cfg["scan_mode"] = json!("full");
    }
    match command {
        "gui" => {
            shared.lock().map_err(|_| "Estado bloqueado")?.config = cfg;
            serve(
                shared,
                arg(&args, "--port")
                    .and_then(|v| v.parse().ok())
                    .unwrap_or(8766),
                args.iter().any(|s| s == "--no-browser"),
                arg(&args, "--idle-exit")
                    .and_then(|v| v.parse().ok())
                    .map(Duration::from_secs),
            )
        }
        "doctor" => {
            let caps = config::capabilities(&cfg, &root);
            println!(
                "{}",
                serde_json::to_string_pretty(&caps).unwrap_or_default()
            );
            if caps["engine_available"] == true {
                Ok(())
            } else {
                Err("Faltan dependencias de ALAS/MSES".into())
            }
        }
        "catalog" | "preview" => {
            let (_, _, preview) = service::plan(&cfg)?;
            if let Some(path) = arg(&args, "--output") {
                service::save(Path::new(&path), &preview)?;
            } else {
                let mut small = preview;
                small.as_object_mut().map(|m| {
                    m.remove("candidates");
                    m.remove("excluded");
                });
                println!(
                    "{}",
                    serde_json::to_string_pretty(&small).unwrap_or_default()
                );
            }
            Ok(())
        }
        "run" => {
            let app_signal = shared.clone();
            let _ = ctrlc::set_handler(move || {
                if let Ok(app) = app_signal.lock() {
                    app.cancel.store(true, Ordering::Relaxed);
                }
            });
            println!("{}", service::start(&shared, &cfg)?);
            let mut last = String::new();
            loop {
                let app = shared.lock().map_err(|_| "Estado bloqueado")?;
                let status = format!(
                    "{}/{} | {} | {}",
                    app.job["completed"],
                    app.job["total"],
                    app.job["state"],
                    app.job["current_profile"]
                );
                if status != last {
                    println!("{status}");
                    last = status;
                }
                if !app.active() {
                    println!(
                        "{}",
                        serde_json::to_string_pretty(&best_summary(&app.best)).unwrap_or_default()
                    );
                    if app.job["state"] == "failed"
                        || app.job["state"] == "cancelled"
                        || !app.rows.iter().any(|r| r["valid"] == true)
                    {
                        return Err("El estudio terminó sin completar resultados válidos o fue cancelado; las salidas se conservan.".into());
                    }
                    return Ok(());
                }
                drop(app);
                thread::sleep(Duration::from_millis(400));
            }
        }
        "rerank" => {
            let id = arg(&args, "--case")
                .ok_or("Usa rerank --case IDENTIFICADOR [--weights 50,25,25]")?;
            let weights = if let Some(w) = arg(&args, "--weights") {
                if w.contains('=') {
                    let mut map = serde_json::Map::new();
                    for part in w.split(',') {
                        let (key, value) = part
                            .split_once('=')
                            .ok_or("Usa criterio=peso separados por comas")?;
                        let n: f64 = value.trim().parse().map_err(|_| "Peso no válido")?;
                        if map.insert(key.trim().into(), json!(n)).is_some() {
                            return Err("Criterio repetido".into());
                        }
                    }
                    Value::Object(map)
                } else {
                    let values: Vec<f64> = w
                        .split(',')
                        .map(str::parse)
                        .collect::<Result<_, _>>()
                        .map_err(|_| "Pesos no válidos")?;
                    if values.len() != 3 {
                        return Err(
                            "Se necesitan tres pesos: eficiencia,Cdmin,Clmax_muestreado".into()
                        );
                    }
                    json!({"efficiency":values[0],"cd_min":values[1],"cl_max_sampled":values[2]})
                }
            } else {
                cfg["weights"].clone()
            };
            let result = service::rescore(
                &mut *shared.lock().map_err(|_| "Estado bloqueado")?,
                &json!({"case_id":id,"weights":weights}),
            )?;
            println!(
                "{}",
                serde_json::to_string_pretty(&best_summary(&result["best"])).unwrap_or_default()
            );
            Ok(())
        }
        "criteria" => {
            println!(
                "{}",
                serde_json::to_string_pretty(&scoring::criteria()).unwrap_or_default()
            );
            Ok(())
        }
        "help" | "--help" | "-h" => {
            println!("Optimizador de perfiles — Rust + ALAS/MSES\n\n  gui [--port 8765] [--no-browser]\n  doctor [--config estudio.json]\n  preview [--config estudio.json] [--output seleccion.json]\n  run --config estudio.json [--profiles sc20610,sc20410] [--all] [--resume CASO]\n  rerank --case CASO --weights 50,25,25\n\nTodos los comandos aceptan --project CARPETA. ALAS permanece intacto.");
            Ok(())
        }
        other => Err(format!("Comando desconocido: {other}. Usa --help")),
    }
}
fn main() {
    if let Err(e) = run() {
        eprintln!("Error: {e}");
        std::process::exit(1);
    }
}
