from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "glogger").resolve()


def replace_once(rel: str, old: str, new: str) -> None:
    path = ROOT / rel
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"{rel}: expected exactly 1 match, found {count}\n--- needle ---\n{old[:500]}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    print(f"patched {rel}")


def replace_count(rel: str, old: str, new: str, expected: int) -> None:
    path = ROOT / rel
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != expected:
        raise RuntimeError(f"{rel}: expected {expected} matches, found {count}\n--- needle ---\n{old[:500]}")
    path.write_text(text.replace(old, new), encoding="utf-8")
    print(f"patched {rel} ({count} replacements)")


# ---------------------------------------------------------------------------
# Rust dependencies: native filesystem notifications (polling remains fallback)
# ---------------------------------------------------------------------------
replace_once(
    "src-tauri/Cargo.toml",
    'once_cell = "1"\nzip = "8"',
    'once_cell = "1"\nnotify = "8"\nzip = "8"',
)

# ---------------------------------------------------------------------------
# Log watchers
# - keep file handles open instead of File::open on every cycle
# - remove Vec clone for every Player.log line
# - parse chat + session markers in a single pass
# ---------------------------------------------------------------------------
replace_once(
    "src-tauri/src/log_watchers.rs",
    "use crate::chat_parser::{parse_chat_lines, parse_chat_login_line, ChatMessage};",
    "use crate::chat_parser::{\n    extract_item_links, is_timestamped_line, parse_chat_line, parse_chat_lines,\n    parse_chat_login_line, ChatMessage,\n};",
)

replace_once(
    "src-tauri/src/log_watchers.rs",
    "pub struct PlayerLogWatcher {\n    file_path: PathBuf,\n    current_position: u64,",
    "pub struct PlayerLogWatcher {\n    file_path: PathBuf,\n    /// Persistent handle. Reused between polls to avoid repeated open/close syscalls.\n    file: Option<File>,\n    current_position: u64,",
)
replace_once(
    "src-tauri/src/log_watchers.rs",
    "pub struct ChatLogWatcher {\n    file_path: PathBuf,\n    current_position: u64,",
    "pub struct ChatLogWatcher {\n    file_path: PathBuf,\n    /// Persistent handle. A new watcher is created when the daily chat file changes.\n    file: Option<File>,\n    current_position: u64,",
)

# Four constructors: Player new/from_position + Chat new/from_position.
replace_count(
    "src-tauri/src/log_watchers.rs",
    "            file_path,\n            current_position:",
    "            file_path,\n            file: None,\n            current_position:",
    4,
)

replace_once(
    "src-tauri/src/log_watchers.rs",
    """    fn parse_line(&mut self, line: &str) -> Option<LogEvent> {
        let matchers = self.pattern_matchers.clone();

        for matcher in matchers {
            if let Some(event) = matcher(line, self) {
                return Some(event);
            }
        }

        None
    }
""",
    """    fn parse_line(&mut self, line: &str) -> Option<LogEvent> {
        // PatternMatcher is a function pointer (Copy). Indexing copies one pointer
        // at a time and avoids cloning/allocating the whole Vec for every log line.
        for idx in 0..self.pattern_matchers.len() {
            let matcher = self.pattern_matchers[idx];
            if let Some(event) = matcher(line, self) {
                return Some(event);
            }
        }

        None
    }
""",
)

replace_once(
    "src-tauri/src/log_watchers.rs",
    """        self.active = true;
        Ok(())
    }

    fn stop(&mut self) {
        self.active = false;
    }

    fn poll(&mut self) -> Result<Vec<LogEvent>, String> {
        use std::io::Read;

        if !self.active {
            return Ok(Vec::new());
        }

        let mut file =
            File::open(&self.file_path).map_err(|e| format!("Failed to open Player.log: {}", e))?;

        let file_size = file
            .metadata()
            .map_err(|e| format!("Failed to get Player.log metadata: {}", e))?
            .len();
""",
    """        self.file = Some(
            File::open(&self.file_path)
                .map_err(|e| format!("Failed to open Player.log: {}", e))?,
        );
        self.active = true;
        Ok(())
    }

    fn stop(&mut self) {
        self.active = false;
        self.file = None;
    }

    fn poll(&mut self) -> Result<Vec<LogEvent>, String> {
        use std::io::Read;

        if !self.active {
            return Ok(Vec::new());
        }

        // Query the path rather than re-opening the file. This preserves rotation
        // detection while keeping the normal live-tail handle open across polls.
        let file_size = std::fs::metadata(&self.file_path)
            .map_err(|e| format!("Failed to get Player.log metadata: {}", e))?
            .len();
""",
)

replace_once(
    "src-tauri/src/log_watchers.rs",
    """            self.current_position = 0;
            self.player_event_parser = PlayerEventParser::new();
        }

        if self.current_position >= file_size {
            return Ok(Vec::new());
        }

        file.seek(SeekFrom::Start(self.current_position))
""",
    """            self.current_position = 0;
            self.player_event_parser = PlayerEventParser::new();
            // Re-open after truncation/rotation so the handle follows the new file.
            self.file = Some(
                File::open(&self.file_path)
                    .map_err(|e| format!("Failed to reopen Player.log: {}", e))?,
            );
        }

        if self.current_position >= file_size {
            return Ok(Vec::new());
        }

        if self.file.is_none() {
            self.file = Some(
                File::open(&self.file_path)
                    .map_err(|e| format!("Failed to open Player.log: {}", e))?,
            );
        }
        let file = self.file.as_mut().expect("Player.log handle must be open");

        file.seek(SeekFrom::Start(self.current_position))
""",
)

replace_once(
    "src-tauri/src/log_watchers.rs",
    """        self.active = true;
        Ok(())
    }

    fn stop(&mut self) {
        self.active = false;
    }

    fn poll(&mut self) -> Result<Vec<LogEvent>, String> {
        use std::io::Read;

        if !self.active {
            return Ok(Vec::new());
        }

        let mut file =
            File::open(&self.file_path).map_err(|e| format!("Failed to open chat log: {}", e))?;

        let file_size = file
            .metadata()
            .map_err(|e| format!("Failed to get file metadata: {}", e))?
            .len();
""",
    """        self.file = Some(
            File::open(&self.file_path)
                .map_err(|e| format!("Failed to open chat log: {}", e))?,
        );
        self.active = true;
        Ok(())
    }

    fn stop(&mut self) {
        self.active = false;
        self.file = None;
    }

    fn poll(&mut self) -> Result<Vec<LogEvent>, String> {
        use std::io::Read;

        if !self.active {
            return Ok(Vec::new());
        }

        let file_size = std::fs::metadata(&self.file_path)
            .map_err(|e| format!("Failed to get file metadata: {}", e))?
            .len();
""",
)

replace_once(
    "src-tauri/src/log_watchers.rs",
    """        // Handle file shrink (game recreated file)
        if self.current_position > file_size {
            self.current_position = 0;
        }

        if self.current_position >= file_size {
            return Ok(Vec::new());
        }

        file.seek(SeekFrom::Start(self.current_position))
""",
    """        // Handle file shrink (game recreated file)
        if self.current_position > file_size {
            self.current_position = 0;
            self.file = Some(
                File::open(&self.file_path)
                    .map_err(|e| format!("Failed to reopen chat log: {}", e))?,
            );
        }

        if self.current_position >= file_size {
            return Ok(Vec::new());
        }

        if self.file.is_none() {
            self.file = Some(
                File::open(&self.file_path)
                    .map_err(|e| format!("Failed to open chat log: {}", e))?,
            );
        }
        let file = self.file.as_mut().expect("chat log handle must be open");

        file.seek(SeekFrom::Start(self.current_position))
""",
)

replace_once(
    "src-tauri/src/log_watchers.rs",
    """        // Buffer raw lines for debug capture if enabled
        if self.capture_raw_lines {
            for line in content_str.lines() {
                self.raw_lines_buffer.push(line.to_string());
            }
        }

        let mut events = Vec::new();

        // Check each line for session markers, but only keep the LAST login
        // marker found in the batch. When reading from position 0 the chat log
        // contains every historical login — we only care about the most recent.
        let mut last_login_events: Option<Vec<LogEvent>> = None;
        let mut non_login_marker_events: Vec<LogEvent> = Vec::new();

        for line in content_str.lines() {
            let marker_events = self.check_session_marker(line);
            if !marker_events.is_empty() {
                // Check if this batch contains a login (ServerDetected + CharacterLogin)
                let has_login = marker_events
                    .iter()
                    .any(|e| matches!(e, LogEvent::CharacterLogin { .. }));
                if has_login {
                    // Replace any previous login — we only want the last one
                    last_login_events = Some(marker_events);
                } else {
                    non_login_marker_events.extend(marker_events);
                }
            }
        }

        // Emit the last login events first, then any non-login markers (logouts)
        if let Some(login_events) = last_login_events {
            events.extend(login_events);
        }
        events.extend(non_login_marker_events);

        // Parse all chat messages using the multiline-aware parser
        let messages = parse_chat_lines(&content_str);
        for msg in messages {
            events.push(LogEvent::ChatMessage(msg));
        }
""",
    """        let mut events = Vec::new();
        let mut messages: Vec<ChatMessage> = Vec::new();

        // Session detection and chat parsing share one pass over the new text.
        // This used to scan content_str twice on every chat batch.
        let mut last_login_events: Option<Vec<LogEvent>> = None;
        let mut non_login_marker_events: Vec<LogEvent> = Vec::new();

        for line in content_str.lines() {
            if self.capture_raw_lines {
                self.raw_lines_buffer.push(line.to_string());
            }

            let marker_events = self.check_session_marker(line);
            if !marker_events.is_empty() {
                let has_login = marker_events
                    .iter()
                    .any(|e| matches!(e, LogEvent::CharacterLogin { .. }));
                if has_login {
                    last_login_events = Some(marker_events);
                } else {
                    non_login_marker_events.extend(marker_events);
                }
            }

            if line.trim().is_empty() {
                continue;
            }
            if is_timestamped_line(line) {
                if let Some(msg) = parse_chat_line(line) {
                    messages.push(msg);
                }
            } else if let Some(last_msg) = messages.last_mut() {
                last_msg.message.push('\n');
                last_msg.message.push_str(line.trim());
                last_msg.item_links = extract_item_links(&last_msg.message);
            }
        }

        // Preserve the previous event ordering: latest login marker first,
        // then non-login markers, then parsed chat messages.
        if let Some(login_events) = last_login_events {
            events.extend(login_events);
        }
        events.extend(non_login_marker_events);
        events.extend(messages.into_iter().map(LogEvent::ChatMessage));
""",
)

# ---------------------------------------------------------------------------
# Chat parser hot path: avoid temporary Vec allocations for fixed-format data.
# ---------------------------------------------------------------------------
replace_once(
    "src-tauri/src/chat_parser.rs",
    """    // Split on tab
    let parts: Vec<&str> = line.splitn(2, '\t').collect();
    if parts.len() != 2 {
        return None;
    }

    let timestamp_str = parts[0];
    let content = parts[1];
""",
    """    // Split once without allocating a temporary Vec.
    let (timestamp_str, content) = line.split_once('\t')?;
""",
)

replace_once(
    "src-tauri/src/chat_parser.rs",
    """/// Parse timestamp in format YY-MM-DD HH:MM:SS
fn parse_timestamp(s: &str) -> Option<NaiveDateTime> {
    let parts: Vec<&str> = s.split(' ').collect();
    if parts.len() != 2 {
        return None;
    }

    let date_parts: Vec<&str> = parts[0].split('-').collect();
    if date_parts.len() != 3 {
        return None;
    }

    let year = format!("20{}", date_parts[0]).parse::<i32>().ok()?;
    let month = date_parts[1].parse::<u32>().ok()?;
    let day = date_parts[2].parse::<u32>().ok()?;

    let time_parts: Vec<&str> = parts[1].split(':').collect();
    if time_parts.len() != 3 {
        return None;
    }

    let hour = time_parts[0].parse::<u32>().ok()?;
    let minute = time_parts[1].parse::<u32>().ok()?;
    let second = time_parts[2].parse::<u32>().ok()?;

    let date = NaiveDate::from_ymd_opt(year, month, day)?;
    let time = NaiveTime::from_hms_opt(hour, minute, second)?;

    Some(NaiveDateTime::new(date, time))
}
""",
    """/// Parse timestamp in fixed format YY-MM-DD HH:MM:SS.
/// This is a live-log hot path, so parse the known byte positions directly
/// instead of allocating several temporary Vecs/Strings.
fn parse_timestamp(s: &str) -> Option<NaiveDateTime> {
    let b = s.as_bytes();
    if b.len() != 17
        || b[2] != b'-'
        || b[5] != b'-'
        || b[8] != b' '
        || b[11] != b':'
        || b[14] != b':'
    {
        return None;
    }

    const DIGIT_POSITIONS: [usize; 12] = [0, 1, 3, 4, 6, 7, 9, 10, 12, 13, 15, 16];
    if DIGIT_POSITIONS.iter().any(|&i| !b[i].is_ascii_digit()) {
        return None;
    }

    let two = |i: usize| -> u32 { ((b[i] - b'0') as u32) * 10 + (b[i + 1] - b'0') as u32 };
    let year = 2000 + two(0) as i32;
    let month = two(3);
    let day = two(6);
    let hour = two(9);
    let minute = two(12);
    let second = two(15);

    let date = NaiveDate::from_ymd_opt(year, month, day)?;
    let time = NaiveTime::from_hms_opt(hour, minute, second)?;
    Some(NaiveDateTime::new(date, time))
}
""",
)

# ---------------------------------------------------------------------------
# Coordinator
# - mark offsets dirty only when bytes advance
# - SQLite offset checkpoint at most every 10 seconds instead of every 500 ms
# - native filesystem notifications with adaptive polling as fallback
# ---------------------------------------------------------------------------
replace_once(
    "src-tauri/src/coordinator.rs",
    "use std::time::{Duration, Instant};\nuse tauri::{AppHandle, Emitter, Manager};",
    "use std::time::{Duration, Instant};\nuse notify::{RecursiveMode, Watcher};\nuse tauri::{AppHandle, Emitter, Manager};",
)

replace_once(
    "src-tauri/src/coordinator.rs",
    """    /// Casino arena narration tracker — resolves Kuzavek's `[NPC Chatter]`
    /// intro/result lines into completed matches for the Arena widget.
    arena_tracker: crate::arena_parser::ArenaTracker,
}
""",
    """    /// Casino arena narration tracker — resolves Kuzavek's `[NPC Chatter]`
    /// intro/result lines into completed matches for the Arena widget.
    arena_tracker: crate::arena_parser::ArenaTracker,
    /// Watcher byte offsets changed since the last SQLite checkpoint.
    positions_dirty: bool,
    /// Offset checkpoints are intentionally throttled to reduce WAL/lock churn.
    last_position_flush: Instant,
}
""",
)

replace_once(
    "src-tauri/src/coordinator.rs",
    """            recent_kills: std::collections::HashMap::new(),
            arena_tracker: crate::arena_parser::ArenaTracker::new(),
        })
""",
    """            recent_kills: std::collections::HashMap::new(),
            arena_tracker: crate::arena_parser::ArenaTracker::new(),
            positions_dirty: false,
            last_position_flush: Instant::now(),
        })
""",
)

replace_once(
    "src-tauri/src/coordinator.rs",
    """    /// Poll all active watchers and process events
    pub fn poll(&mut self) -> Result<(), String> {
        // Poll player log watcher
        if let Some(watcher) = &mut self.player_watcher {
            let events = watcher.poll()?;
            self.process_player_events(events)?;
        }

        // After the first poll cycle, switch game state to live mode so future
        // logins will properly clear transient state. During the initial catch-up
        // replay we skip clearing to preserve data built for each character.
        if !self.game_state.is_live() {
            startup_log!("Player.log catch-up complete — switching to live tailing mode");
            self.game_state.set_live_mode();
        }

        // Poll chat log watcher
        if let Some(watcher) = &mut self.chat_watcher {
            let events = watcher.poll()?;
            self.process_chat_events(events)?;
        }

        // Drain raw lines from watchers into the debug capture temp file
        if self.debug_capture.is_active() {
            self.drain_capture_lines();
        }

        // Persist watcher positions every poll cycle so a crash doesn't
        // lose all progress and cause a full re-parse on next launch.
        self.save_watcher_positions();

        Ok(())
    }

    /// Persist current watcher byte offsets to the database.
    /// Called every poll cycle so a crash only loses ~1 polling interval of progress.
""",
    """    /// Poll all active watchers and process events.
    ///
    /// Byte offsets are checkpointed only after they actually advance, and no
    /// more than once every 10 seconds. Stop/switch paths still persist offsets
    /// immediately, so normal shutdown remains lossless while crash recovery
    /// replays at most a small tail of the log.
    pub fn poll(&mut self) -> Result<(), String> {
        let mut positions_changed = false;

        // Poll player log watcher
        if let Some(watcher) = &mut self.player_watcher {
            let before = watcher.get_position();
            let events = watcher.poll()?;
            positions_changed |= watcher.get_position() != before;
            self.process_player_events(events)?;
        }

        // After the first poll cycle, switch game state to live mode so future
        // logins will properly clear transient state. During the initial catch-up
        // replay we skip clearing to preserve data built for each character.
        if !self.game_state.is_live() {
            startup_log!("Player.log catch-up complete — switching to live tailing mode");
            self.game_state.set_live_mode();
        }

        // Poll chat log watcher
        if let Some(watcher) = &mut self.chat_watcher {
            let before = watcher.get_position();
            let events = watcher.poll()?;
            positions_changed |= watcher.get_position() != before;
            self.process_chat_events(events)?;
        }

        if positions_changed {
            self.positions_dirty = true;
        }

        // Drain raw lines from watchers into the debug capture temp file
        if self.debug_capture.is_active() {
            self.drain_capture_lines();
        }

        if self.positions_dirty && self.last_position_flush.elapsed() >= Duration::from_secs(10) {
            self.save_watcher_positions();
            self.positions_dirty = false;
            self.last_position_flush = Instant::now();
        }

        Ok(())
    }

    /// Persist current watcher byte offsets to the database.
    /// Live polling throttles this to avoid continuous SQLite writes.
""",
)

replace_once(
    "src-tauri/src/coordinator.rs",
    """pub fn spawn_polling_thread(
    coordinator: Arc<Mutex<DataIngestCoordinator>>,
    interval: Duration,
) -> PollingHandle {
    let active = Arc::new(AtomicBool::new(false));
    let flag = active.clone();
    let alive = Arc::new(AtomicBool::new(true));
    let alive_clone = alive.clone();

    let handle = std::thread::Builder::new()
        .name("poll-watchers".into())
        .spawn(move || {
            while alive_clone.load(Ordering::Relaxed) {
                if active.load(Ordering::Relaxed) {
                    let mut coord = coordinator.lock().unwrap();
                    if let Err(e) = coord.poll() {
                        eprintln!("[poll-thread] poll error: {e}");
                    }
                    drop(coord); // release lock before sleeping
                }
                std::thread::sleep(interval);
            }
        })
        .expect("failed to spawn poll-watchers thread");

    PollingHandle {
        flag,
        alive,
        join_handle: Some(handle),
    }
}
""",
    """pub fn spawn_polling_thread(
    coordinator: Arc<Mutex<DataIngestCoordinator>>,
    interval: Duration,
) -> PollingHandle {
    let active = Arc::new(AtomicBool::new(false));
    let flag = active.clone();
    let alive = Arc::new(AtomicBool::new(true));
    let alive_clone = alive.clone();

    // Player.log and ChatLogs live below the same Project Gorgon data root in
    // normal installations. Watch that root recursively when available. The
    // timeout loop below remains a full fallback if notify cannot be created.
    let watch_root = coordinator
        .lock()
        .ok()
        .and_then(|coord| coord.settings.get_player_log_path())
        .and_then(|path| path.parent().map(|p| p.to_path_buf()));

    let handle = std::thread::Builder::new()
        .name("poll-watchers".into())
        .spawn(move || {
            // Capacity one deliberately coalesces bursts of filesystem events.
            let (fs_tx, fs_rx) = std::sync::mpsc::sync_channel::<()>(1);
            let mut fs_watcher = notify::recommended_watcher(
                move |result: notify::Result<notify::Event>| {
                    let Ok(event) = result else { return; };
                    let interesting = event.paths.iter().any(|path| {
                        let Some(name) = path.file_name().and_then(|n| n.to_str()) else {
                            return false;
                        };
                        name.eq_ignore_ascii_case("Player.log")
                            || (name.starts_with("Chat-") && name.ends_with(".log"))
                    });
                    if interesting {
                        let _ = fs_tx.try_send(());
                    }
                },
            )
            .ok();

            if let (Some(watcher), Some(root)) = (fs_watcher.as_mut(), watch_root.as_ref()) {
                match watcher.watch(root, RecursiveMode::Recursive) {
                    Ok(()) => eprintln!(
                        "[poll-thread] filesystem notifications active for {:?}",
                        root
                    ),
                    Err(e) => eprintln!(
                        "[poll-thread] filesystem notifications unavailable ({e}); using adaptive polling"
                    ),
                }
            }

            let mut idle_cycles: u32 = 0;

            while alive_clone.load(Ordering::Relaxed) {
                if !active.load(Ordering::Relaxed) {
                    // Polling is paused. Sleep instead of waking every 500 ms and
                    // discard any stale notification accumulated while paused.
                    std::thread::sleep(Duration::from_millis(500));
                    while fs_rx.try_recv().is_ok() {}
                    continue;
                }

                // Filesystem notifications wake this immediately. The timeout is
                // a safety net and backs off while idle: 500 ms -> 1 s -> 2 s.
                let fallback_interval = if idle_cycles < 10 {
                    interval
                } else if idle_cycles < 60 {
                    Duration::from_secs(1)
                } else {
                    Duration::from_secs(2)
                };
                let _ = fs_rx.recv_timeout(fallback_interval);

                if !alive_clone.load(Ordering::Relaxed)
                    || !active.load(Ordering::Relaxed)
                {
                    continue;
                }

                let mut coord = coordinator.lock().unwrap();
                let before = (
                    coord.player_watcher.as_ref().map(|w| w.get_position()),
                    coord.chat_watcher.as_ref().map(|w| w.get_position()),
                );

                let poll_ok = match coord.poll() {
                    Ok(()) => true,
                    Err(e) => {
                        eprintln!("[poll-thread] poll error: {e}");
                        false
                    }
                };

                let after = (
                    coord.player_watcher.as_ref().map(|w| w.get_position()),
                    coord.chat_watcher.as_ref().map(|w| w.get_position()),
                );
                drop(coord);

                if poll_ok && before != after {
                    idle_cycles = 0;
                } else {
                    idle_cycles = idle_cycles.saturating_add(1);
                }
            }

            // Keep the native watcher alive for the full lifetime of this thread.
            drop(fs_watcher);
        })
        .expect("failed to spawn poll-watchers thread");

    PollingHandle {
        flag,
        alive,
        join_handle: Some(handle),
    }
}
""",
)

# ---------------------------------------------------------------------------
# Vue app lifecycle: only the active heavy view stays mounted.
# Pinia remains the durable state layer, but hidden DOM/watchers/charts are freed.
# ---------------------------------------------------------------------------
replace_once(
    "src/App.vue",
    'import { ref, reactive, computed, onMounted, onBeforeUnmount } from "vue";',
    'import { ref, computed, onMounted, onBeforeUnmount } from "vue";',
)
for view in ["dashboard", "character", "inventory", "crafting", "economics", "chat", "search", "settings"]:
    replace_once(
        "src/App.vue",
        f'v-if="visited.has(\'{view}\')" v-show="currentView === \'{view}\'"',
        f'v-if="currentView === \'{view}\'"',
    )
replace_once(
    "src/App.vue",
    "const visited = reactive(new Set<AppView>([currentView.value]));\n",
    "",
)
replace_count(
    "src/App.vue",
    "  visited.add(view);\n",
    "",
    2,
)

# ---------------------------------------------------------------------------
# Frontend refresh coalescing + cheaper UI clock tick.
# ---------------------------------------------------------------------------
replace_once(
    "src/stores/gameStateStore.ts",
    "      _clockInterval = setInterval(_tickClocks, 1000)",
    "      _clockInterval = setInterval(_tickClocks, 5000)",
)

replace_once(
    "src/stores/gameStateStore.ts",
    """  listen<string[]>('game-state-updated', (event) => {
    const unique = [...new Set(event.payload)]
    for (const domain of unique) {
      // Arena history is global (not character-scoped), so it bypasses
      // refreshDomain's active-character guard.
      if (domain === 'arena') {
        void fetchArenaStats()
        continue
      }
      refreshDomain(domain)
    }
  })
""",
    """  // Coalesce backend update bursts. A combat/inventory burst can emit the
  // same domain repeatedly within a few milliseconds; querying SQLite/Tauri
  // once per domain per 100 ms preserves live behavior without IPC churn.
  const pendingRefreshDomains = new Set<string>()
  let domainRefreshTimer: ReturnType<typeof setTimeout> | null = null

  function scheduleDomainRefresh(domain: string) {
    // weather/combat/mount/area all query the same world row; coalesce them.
    const normalized = ['weather', 'combat', 'mount', 'area'].includes(domain) ? 'area' : domain
    pendingRefreshDomains.add(normalized)
    if (domainRefreshTimer === null) {
      domainRefreshTimer = setTimeout(() => {
        domainRefreshTimer = null
        const domains = [...pendingRefreshDomains]
        pendingRefreshDomains.clear()
        for (const queued of domains) {
          if (queued === 'arena') void fetchArenaStats()
          else void refreshDomain(queued)
        }
      }, 100)
    }
  }

  listen<string[]>('game-state-updated', (event) => {
    for (const domain of new Set(event.payload)) {
      scheduleDomainRefresh(domain)
    }
  })
""",
)

# ---------------------------------------------------------------------------
# Custom build marker / unsigned updater artifacts disabled for local Lite build.
# The app identity stays glogger.Release so the existing settings/database remain.
# ---------------------------------------------------------------------------
replace_once(
    "src-tauri/tauri.release.conf.json",
    """{
  "identifier": "glogger.Release",
  "app": {
    "windows": [
      {
        "title": "glogger v0.9.2 (oddio fork)"
      }
    ]
  }
}
""",
    """{
  "identifier": "glogger.Release",
  "app": {
    "windows": [
      {
        "title": "glogger Lite v0.12.18"
      }
    ]
  },
  "bundle": {
    "createUpdaterArtifacts": false
  }
}
""",
)

(ROOT / "GLOGGER_LITE.md").write_text(
    """# Glogger Lite 0.12.18\n\n"
    "Performance-focused build based on crisp-oddio/glogger-oddio commit "
    "b1951394925b13a3aabc9cc434afddb97ffccf49.\n\n"
    "Changes:\n"
    "- Native filesystem notifications with adaptive polling fallback (500 ms / 1 s / 2 s).\n"
    "- Watcher byte offsets checkpointed to SQLite only after changes and at most every 10 s.\n"
    "- Player.log and Chat.log file handles remain open between polls.\n"
    "- Removed per-line PatternMatcher Vec cloning.\n"
    "- Chat marker detection and chat parsing share one pass.\n"
    "- Fixed-format chat timestamps avoid temporary split Vec allocations.\n"
    "- Frontend game-state refreshes are coalesced per domain for 100 ms.\n"
    "- Hidden major views are unmounted instead of retained with v-show.\n"
    "- UI clock tick reduced from 1 s to 5 s.\n"
    "- Updater artifact signing disabled only for this custom build.\n\n"
    "The application identifier remains glogger.Release so it uses the same local Glogger data.\n"
    "Back up the Glogger data directory before testing a custom build.\n",
    encoding="utf-8",
)

print("Glogger Lite optimization patch complete")
