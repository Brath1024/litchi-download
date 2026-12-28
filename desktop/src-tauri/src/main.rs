#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
    litchi_desktop_shell::run(tauri::generate_context!());
}
