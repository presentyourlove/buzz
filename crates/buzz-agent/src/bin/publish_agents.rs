use std::fs;
use futures_util::{SinkExt, StreamExt};
use nostr::{EventBuilder, JsonUtil, Keys, Kind, Tag};
use serde_json::Value;
use tokio_tungstenite::connect_async;
use tokio_tungstenite::tungstenite::Message;

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    println!("=== Buzz Relay Agent Synchronizer (9 Agents: kind:30175 + kind:30177) ===");

    // 1. Owner Keys (read from BUZZ_PRIVATE_KEY env var or key.txt)
    let nsec = std::env::var("BUZZ_PRIVATE_KEY")
        .ok()
        .filter(|s| !s.trim().is_empty())
        .or_else(|| {
            fs::read_to_string(r"C:\私人\ai agent\key.txt")
                .ok()
                .and_then(|s| s.lines().next().map(|l| l.trim().to_string()))
        })
        .ok_or("Missing BUZZ_PRIVATE_KEY env var or key.txt")?;
    let keys = Keys::parse(nsec.trim())?;
    let owner_pubkey = keys.public_key().to_hex();
    println!("Owner Pubkey: {}", owner_pubkey);

    // 2. Read managed-agents.json
    let app_data = std::env::var("APPDATA")?;
    let path = format!("{}\\xyz.block.buzz.app\\agents\\managed-agents.json", app_data);
    let content = fs::read_to_string(&path)?;
    let agents: Vec<Value> = serde_json::from_str(&content)?;

    // 3. Connect to Relay WebSocket
    let relay_ws = "wss://presentyourlove.communities.buzz.xyz";
    println!("Connecting to relay WebSocket: {}", relay_ws);
    let (ws_stream, _) = connect_async(relay_ws).await?;
    let (mut write, mut read) = ws_stream.split();
    println!("WebSocket connected successfully! Waiting for initial messages...");

    // 4. Authenticate via NIP-42 if challenged
    let mut authenticated = false;

    while let Some(msg_result) = read.next().await {
        match msg_result {
            Ok(Message::Text(text)) => {
                println!("Relay initial message: {}", text);
                let parsed: Value = serde_json::from_str(&text).unwrap_or(Value::Null);
                if let Some(arr) = parsed.as_array() {
                    if arr.get(0).and_then(|v| v.as_str()) == Some("AUTH") {
                        if let Some(challenge) = arr.get(1).and_then(|v| v.as_str()) {
                            println!("Received AUTH challenge: {}", challenge);
                            let auth_event = EventBuilder::new(Kind::Custom(22242), "")
                                .tag(Tag::parse(["relay", relay_ws])?)
                                .tag(Tag::parse(["challenge", challenge])?)
                                .sign_with_keys(&keys)?;
                            let auth_msg = format!("[\"AUTH\",{}]", auth_event.as_json());
                            println!("Sending signed NIP-42 AUTH response...");
                            write.send(Message::Text(auth_msg.into())).await?;
                        }
                    } else if arr.get(0).and_then(|v| v.as_str()) == Some("OK") {
                        let ok_status = arr.get(2).and_then(|v| v.as_bool()).unwrap_or(false);
                        let reason = arr.get(3).and_then(|v| v.as_str()).unwrap_or("");
                        println!("AUTH OK: {} ({})", ok_status, reason);
                        if ok_status {
                            authenticated = true;
                            break;
                        }
                    }
                }
            }
            Ok(_) => {}
            Err(e) => {
                eprintln!("Read error: {}", e);
                break;
            }
        }
    }

    if !authenticated {
        println!("Note: Continuing to event publication...");
    }

    let mut published_personas = 0;
    let mut published_agents = 0;

    // 5a. Publish kind:30175 Persona Definitions for custom (non-builtin) personas
    for a in &agents {
        let pk = a.get("pubkey").and_then(|v| v.as_str()).unwrap_or("").trim();
        if !pk.is_empty() {
            continue;
        }
        let slug = a.get("slug").and_then(|v| v.as_str()).unwrap_or("").trim();
        let is_builtin = a.get("is_builtin").and_then(|v| v.as_bool()).unwrap_or(false);
        if slug.is_empty() || is_builtin || slug.starts_with("builtin:") {
            continue;
        }

        let display_name = a
            .get("display_name")
            .and_then(|v| v.as_str())
            .or_else(|| a.get("name").and_then(|v| v.as_str()))
            .unwrap_or("Agent");

        let mut content_map = serde_json::Map::new();
        content_map.insert("display_name".into(), Value::String(display_name.into()));
        let prompt = a.get("system_prompt").and_then(|v| v.as_str()).unwrap_or("");
        content_map.insert("system_prompt".into(), Value::String(prompt.into()));
        if let Some(acp) = a.get("acp_command").and_then(|v| v.as_str()) {
            if acp != "buzz-acp" && !acp.is_empty() {
                content_map.insert("acp_command".into(), Value::String(acp.into()));
            }
        }
        if let Some(av) = a.get("avatar_url").and_then(|v| v.as_str()) {
            content_map.insert("avatar_url".into(), Value::String(av.into()));
        }
        if let Some(rt) = a.get("runtime").and_then(|v| v.as_str()) {
            content_map.insert("runtime".into(), Value::String(rt.into()));
        }
        if let Some(m) = a.get("model").and_then(|v| v.as_str()) {
            content_map.insert("model".into(), Value::String(m.into()));
        }
        if let Some(p) = a.get("provider").and_then(|v| v.as_str()) {
            content_map.insert("provider".into(), Value::String(p.into()));
        }
        if let Some(np) = a.get("name_pool").and_then(|v| v.as_array()) {
            if !np.is_empty() {
                content_map.insert("name_pool".into(), Value::Array(np.clone()));
            }
        }
        if let Some(rt) = a.get("definition_respond_to").and_then(|v| v.as_str()) {
            content_map.insert("respond_to".into(), Value::String(rt.into()));
        }
        if let Some(par) = a.get("parallelism") {
            content_map.insert("parallelism".into(), par.clone());
        }
        if let Some(sp) = a.get("session_policy").and_then(|v| v.as_str()) {
            if sp == "thread" {
                content_map.insert("session_policy".into(), Value::String("thread".into()));
            }
        }

        let content_str = Value::Object(content_map).to_string();
        let tags = vec![Tag::parse(["d", slug])?];
        let event = EventBuilder::new(Kind::Custom(30175), content_str)
            .tags(tags)
            .sign_with_keys(&keys)?;
        let msg = format!("[\"EVENT\",{}]", event.as_json());

        println!("Sending kind:30175 persona for {} (d={})...", display_name, slug);
        write.send(Message::Text(msg.into())).await?;

        while let Some(msg_result) = read.next().await {
            match msg_result {
                Ok(Message::Text(text)) => {
                    println!("  Relay reply: {}", text);
                    if text.starts_with("[\"OK\"") || text.starts_with("[\"NOTICE\"") {
                        break;
                    }
                }
                Ok(_) => {}
                Err(e) => {
                    eprintln!("  Read error: {}", e);
                    break;
                }
            }
        }
        published_personas += 1;
    }

    // 5b. Publish kind:30177 Managed Agent records for all active instances
    for a in &agents {
        let pubkey = match a.get("pubkey").and_then(|v| v.as_str()) {
            Some(p) if !p.is_empty() => p,
            _ => continue,
        };
        let name = a.get("name").and_then(|v| v.as_str()).unwrap_or("Agent");
        let runtime = "buzz/buzz-agent";

        let mut content_map = serde_json::Map::new();
        content_map.insert("name".into(), Value::String(name.into()));
        if let Some(pid) = a.get("persona_id").and_then(|v| v.as_str()) {
            content_map.insert("persona_id".into(), Value::String(pid.into()));
        }
        if let Some(m) = a.get("model") { content_map.insert("model".into(), m.clone()); }
        if let Some(p) = a.get("provider") { content_map.insert("provider".into(), p.clone()); }
        content_map.insert("parallelism".into(), serde_json::json!(10));
        content_map.insert("respond_to".into(), serde_json::json!("anyone"));
        content_map.insert("respond_to_allowlist".into(), serde_json::json!([]));
        let content_str = Value::Object(content_map).to_string();

        let tags = vec![
            Tag::parse(["d", pubkey])?,
            Tag::parse(["runtime", runtime])?,
        ];

        let event = EventBuilder::new(Kind::Custom(30177), content_str)
            .tags(tags)
            .sign_with_keys(&keys)?;

        let event_json = event.as_json();
        let msg = format!("[\"EVENT\",{}]", event_json);

        println!("Sending kind:30177 for {} (pubkey: {})...", name, &pubkey[..8]);
        write.send(Message::Text(msg.into())).await?;

        // Wait for OK response
        while let Some(msg_result) = read.next().await {
            match msg_result {
                Ok(Message::Text(text)) => {
                    println!("  Relay reply: {}", text);
                    if text.starts_with("[\"OK\"") || text.starts_with("[\"NOTICE\"") {
                        break;
                    }
                }
                Ok(_) => {}
                Err(e) => {
                    eprintln!("  Read error: {}", e);
                    break;
                }
            }
        }
        published_agents += 1;
    }

    println!(
        "\nSuccessfully published {} persona definitions (kind:30175) and {} agents (kind:30177) with runtime tags to Relay!",
        published_personas, published_agents
    );
    Ok(())
}
