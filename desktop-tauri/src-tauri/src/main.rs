//! BridgeAI 桌面版主进程
//!
//! 职责：
//! 1. 启动时拉起 Python 后端子进程（sidecar），等待其 /health 就绪
//! 2. 后端托管的单页应用直接在 WebView 中加载（单端口，无 Vite dev server）
//! 3. 应用退出时可靠终止后端子进程，避免残留
//! 4. 启动后异步检查更新（原生对话框交互）
//!
//! 端口选择 8118，避开开发模式下常用的 8000。

use std::net::TcpStream;
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use tauri::{Manager, RunEvent, WebviewUrl, WebviewWindowBuilder};
use tauri_plugin_dialog::{DialogExt, MessageDialogButtons, MessageDialogKind};
use tauri_plugin_updater::UpdaterExt;

const BACKEND_HOST: &str = "127.0.0.1";
const BACKEND_PORT: u16 = 8118;
const HEALTH_ADDR: &str = "127.0.0.1:8118";

/// 全局持有后端子进程句柄，供退出时清理
struct BackendState(Mutex<Option<Child>>);

/// 定位后端可执行文件
///
/// 打包后：<资源目录>/backend/bridge-backend.exe
/// 开发期：回退到 python -m uvicorn
fn resolve_backend() -> Option<(PathBuf, Vec<String>, PathBuf)> {
    // ── 打包模式 ──────────────────────────────────────────
    // Tauri 用 extraResources 把 backend 复制到资源目录
    if let Ok(exe_dir) = std::env::current_exe() {
        if let Some(prog_dir) = exe_dir.parent() {
            let packaged = prog_dir.join("backend").join(if cfg!(windows) {
                "bridge-backend.exe"
            } else {
                "bridge-backend"
            });
            if packaged.is_file() {
                let cwd = packaged.parent().unwrap().to_path_buf();
                return Some((packaged, vec![], cwd));
            }
        }
    }

    // ── 开发模式 ──────────────────────────────────────────
    // CARGO_MANIFEST_DIR 指向 src-tauri，其上级上上级是项目根
    let manifest = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let backend_dir = manifest.parent()?.parent()?.join("backend");
    if backend_dir.join("app").join("main.py").is_file() {
        let py = if cfg!(windows) { "python" } else { "python3" };
        return Some((
            PathBuf::from(py),
            vec![
                "-m".into(),
                "uvicorn".into(),
                "app.main:app".into(),
                "--host".into(),
                BACKEND_HOST.into(),
                "--port".into(),
                BACKEND_PORT.to_string(),
            ],
            backend_dir,
        ));
    }

    None
}

/// 定位前端静态产物目录（供后端托管）
fn resolve_frontend_dist() -> Option<PathBuf> {
    // 1. 打包模式：<资源目录>/frontend_dist
    if let Ok(exe_dir) = std::env::current_exe() {
        if let Some(prog_dir) = exe_dir.parent() {
            let p = prog_dir.join("frontend_dist");
            if p.join("index.html").is_file() {
                return Some(p);
            }
        }
    }
    // 2. 开发模式：../frontend/dist
    let manifest = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let p = manifest.parent()?.parent()?.join("frontend").join("dist");
    if p.join("index.html").is_file() {
        return Some(p);
    }
    None
}

/// 探测后端是否就绪（TCP 连接 + HTTP 请求判断）
fn check_health() -> bool {
    use std::io::{Read, Write};

    let addr = HEALTH_ADDR.parse().ok();
    let addr: std::net::SocketAddr = match addr {
        Some(a) => a,
        None => return false,
    };

    let mut stream = match TcpStream::connect_timeout(&addr, Duration::from_millis(600)) {
        Ok(s) => s,
        Err(_) => return false,
    };

    let _ = stream.set_read_timeout(Some(Duration::from_millis(900)));
    let _ = stream.set_write_timeout(Some(Duration::from_millis(900)));

    let req = format!(
        "GET /health HTTP/1.1\r\nHost: {}\r\nConnection: close\r\n\r\n",
        BACKEND_HOST
    );
    if stream.write_all(req.as_bytes()).is_err() {
        return false;
    }

    let mut buf = String::new();
    if stream.read_to_string(&mut buf).is_err() {
        return false;
    }
    buf.starts_with("HTTP/1.1 200") || buf.starts_with("HTTP/1.0 200")
}

fn wait_for_backend(timeout: Duration) -> bool {
    let start = Instant::now();
    while start.elapsed() < timeout {
        if check_health() {
            return true;
        }
        std::thread::sleep(Duration::from_millis(300));
    }
    false
}

/// 简易异步 sleep（避免额外引入 tokio 依赖）
async fn tokio_sleep(d: Duration) {
    tauri::async_runtime::spawn_blocking(move || std::thread::sleep(d))
        .await
        .ok();
}

/// 检查并安装更新
///
/// 页面加载的是外部 URL（http://127.0.0.1:8118），拿不到 Tauri IPC，
/// 因此更新交互全部走原生对话框。
async fn check_for_updates(app: tauri::AppHandle) {
    let updater = match app.updater() {
        Ok(u) => u,
        Err(e) => {
            eprintln!("[BridgeAI] 更新器初始化失败: {e}");
            return;
        }
    };

    let update = match updater.check().await {
        Ok(Some(u)) => u,
        Ok(None) => {
            println!("[BridgeAI] 已是最新版本");
            return;
        }
        Err(e) => {
            // 网络不通是常见情况（离线使用），只记录不打扰用户
            eprintln!("[BridgeAI] 检查更新失败: {e}");
            return;
        }
    };

    let version = update.version.clone();
    let notes = update
        .body
        .clone()
        .unwrap_or_else(|| "本次更新包含功能改进与问题修复。".to_string());

    let accepted = app
        .dialog()
        .message(format!("新版本 v{version} 已发布"))
        .title("发现更新")
        .kind(MessageDialogKind::Info)
        .buttons(MessageDialogButtons::OkCancelCustom(
            "立即更新".into(),
            "稍后".into(),
        ))
        .blocking_show();

    if !accepted {
        println!("[BridgeAI] 用户跳过更新");
        return;
    }

    println!("[BridgeAI] 开始下载更新 v{version}");
    println!("[BridgeAI] 更新说明: {notes}");

    match update.download_and_install(|_chunk, _total| {}, || {}).await {
        Ok(_) => {
            println!("[BridgeAI] 更新安装完成，准备重启");
            app.dialog()
                .message("更新已安装，应用将自动重启。")
                .title("更新完成")
                .kind(MessageDialogKind::Info)
                .blocking_show();
            app.restart();
        }
        Err(e) => {
            eprintln!("[BridgeAI] 更新安装失败: {e}");
            app.dialog()
                .message(format!("更新安装失败：\n{e}\n\n请稍后重试或手动下载安装包。"))
                .title("更新失败")
                .kind(MessageDialogKind::Error)
                .blocking_show();
        }
    }
}

fn main() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .manage(BackendState(Mutex::new(None)))
        .setup(|app| {
            // ── 启动后端 ───────────────────────────────────
            let (cmd, args, cwd) = match resolve_backend() {
                Some(v) => v,
                None => {
                    eprintln!("[BridgeAI] 未找到后端程序");
                    return Err("未找到后端程序：请确认 backend 目录或已打包 sidecar".into());
                }
            };

            let frontend_dist = resolve_frontend_dist();
            println!("[BridgeAI] 后端: {:?} {:?}", cmd, args);
            println!("[BridgeAI] 前端产物: {:?}", frontend_dist);

            let mut command = Command::new(&cmd);
            command
                .args(&args)
                .current_dir(&cwd)
                .env("BRIDGE_DESKTOP", "1")
                .env("BRIDGE_PORT", BACKEND_PORT.to_string())
                .env("BRIDGE_HOST", BACKEND_HOST)
                .env("PYTHONIOENCODING", "utf-8")
                .env("PYTHONUNBUFFERED", "1")
                .stdin(Stdio::null())
                .stdout(Stdio::piped())
                .stderr(Stdio::piped());

            if let Some(dist) = &frontend_dist {
                command.env("BRIDGE_FRONTEND_DIST", dist);
            }

            // Windows 下隐藏控制台窗口
            #[cfg(windows)]
            {
                use std::os::windows::process::CommandExt;
                const CREATE_NO_WINDOW: u32 = 0x0800_0000;
                command.creation_flags(CREATE_NO_WINDOW);
            }

            match command.spawn() {
                Ok(child) => {
                    println!("[BridgeAI] 后端已启动 PID={}", child.id());
                    if let Some(state) = app.try_state::<BackendState>() {
                        if let Ok(mut guard) = state.0.lock() {
                            *guard = Some(child);
                        }
                    }
                }
                Err(e) => {
                    eprintln!("[BridgeAI] 后端启动失败: {e}");
                    return Err(format!("后端启动失败: {e}").into());
                }
            }

            // ── 等待就绪 ───────────────────────────────────
            let ready = wait_for_backend(Duration::from_secs(60));
            if !ready {
                eprintln!("[BridgeAI] 后端 60 秒内未就绪");
                return Err("计算服务启动超时".into());
            }
            println!("[BridgeAI] 后端就绪");

            // ── 创建窗口，直接加载后端托管的应用 ────────────
            let url = format!("http://{BACKEND_HOST}:{BACKEND_PORT}/");
            let parsed: tauri::Url = url.parse()?;

            WebviewWindowBuilder::new(app, "main", WebviewUrl::External(parsed))
                .title("BridgeAI · 桥梁智能设计")
                .inner_size(1440.0, 900.0)
                .min_inner_size(1100.0, 720.0)
                .resizable(true)
                .fullscreen(false)
                .build()?;

            // ── 异步检查更新（不阻塞启动） ──────────────────
            let handle = app.handle().clone();
            tauri::async_runtime::spawn(async move {
                // 等界面加载完再提示，避免抢焦点
                tokio_sleep(Duration::from_secs(4)).await;
                check_for_updates(handle).await;
            });

            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("Tauri 应用初始化失败");

    app.run(|app_handle, event| {
        // ── 退出时清理后端进程 ──────────────────────────
        if let RunEvent::ExitRequested { .. } | RunEvent::Exit = event {
            if let Some(state) = app_handle.try_state::<BackendState>() {
                if let Ok(mut guard) = state.0.lock() {
                    if let Some(mut child) = guard.take() {
                        println!("[BridgeAI] 正在停止后端 PID={}", child.id());

                        // Windows：杀进程树，防止 uvicorn 派生进程残留
                        #[cfg(windows)]
                        {
                            let _ = Command::new("taskkill")
                                .args(["/pid", &child.id().to_string(), "/f", "/t"])
                                .stdout(Stdio::null())
                                .stderr(Stdio::null())
                                .status();
                        }

                        let _ = child.kill();
                        let _ = child.wait();
                        println!("[BridgeAI] 后端已停止");
                    }
                }
            }
        }
    });
}
