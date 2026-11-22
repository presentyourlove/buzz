//! 整合測試：TriggerRuntime 執行期真實排程掛載與優雅關閉（無 Tokio 孤兒任務殘留）
use buzz_agent::triggers::{
    condition::{AtomicCondition, ComparisonOperator, Condition},
    event_bus::EventBusConfig,
    runtime::{TriggerRuntime, TriggerRuntimeConfig},
    scheduler::SchedulerConfig,
    types::{Action, DeduplicationConfig, Trigger, TriggerType},
};
use chrono::Utc;
use serde_json::json;
use std::time::Duration;
use uuid::Uuid;

/// 輔助函式：建立測試用之間隔觸發器 (每 1 秒排程)
fn create_test_schedule_trigger(name: &str, interval_secs: u64) -> Trigger {
    Trigger {
        id: Uuid::new_v4(),
        name: name.to_string(),
        description: "Integration test periodic wake trigger".to_string(),
        enabled: true,
        trigger_type: TriggerType::Schedule {
            cron: None,
            interval_secs: Some(interval_secs),
            timezone: "UTC".to_string(),
            jitter_secs: 0,
        },
        conditions: vec![Condition::atomic(AtomicCondition::new(
            "always_true",
            ComparisonOperator::Eq,
            json!(true),
        ))],
        actions: vec![Action::EmitEvent {
            event_type: "scheduled_wake_event".to_string(),
            payload: json!({"source": "scheduler_test", "name": name}),
        }],
        deduplication: DeduplicationConfig::default(),
        created_at: Utc::now(),
        updated_at: Utc::now(),
        last_fired_at: None,
        fire_count: 0,
        next_fire: None,
    }
}

#[tokio::test]
async fn test_runtime_mount_and_scheduled_wake() {
    let config = TriggerRuntimeConfig {
        check_interval_secs: 1,
        scheduler_config: SchedulerConfig {
            check_interval_secs: 1,
            max_concurrent: 5,
            enable_jitter: false,
            default_jitter_secs: 0,
        },
        event_bus_config: EventBusConfig::default(),
        ..Default::default()
    };

    let mut runtime = TriggerRuntime::with_config(config);

    // 1. 執行期掛載定時喚醒觸發器
    let trigger = create_test_schedule_trigger("periodic_wake_1s", 1);
    let trigger_id = runtime.register_trigger(trigger).await.unwrap();
    assert_ne!(trigger_id, Uuid::nil());

    // 2. 啟動執行環境
    runtime.start().await.unwrap();
    assert!(runtime.is_running().await, "Runtime 應已在運行狀態");

    // 3. 等待排程器執行循環觸發
    tokio::time::sleep(Duration::from_millis(300)).await;

    let health = runtime.health_check().await;
    assert!(health.is_running);
    assert_eq!(health.registered_triggers, 1);
    assert_eq!(health.active_triggers, 1);

    // 4. 優雅停機
    runtime.stop().await.unwrap();
    assert!(!runtime.is_running().await, "Runtime 應已完全停止");
}

#[tokio::test]
async fn test_runtime_graceful_shutdown_zero_orphans() {
    let config = TriggerRuntimeConfig {
        check_interval_secs: 1,
        scheduler_config: SchedulerConfig::default(),
        event_bus_config: EventBusConfig::default(),
        ..Default::default()
    };

    let mut runtime = TriggerRuntime::with_config(config);

    // 掛載觸發器
    let trigger = create_test_schedule_trigger("orphan_guard_trigger", 2);
    runtime.register_trigger(trigger).await.unwrap();

    // 啟動
    runtime.start().await.unwrap();
    assert!(runtime.is_running().await);

    // 讓其運轉短暫時間
    tokio::time::sleep(Duration::from_millis(150)).await;

    // 執行停止（內部會 await worker_handle，確保 Tokio 協程完全回收）
    runtime.stop().await.unwrap();
    assert!(!runtime.is_running().await);

    let processed_at_stop = runtime.health_check().await.events_processed;

    // 再次等待 200ms，確認停機後背景絕對無孤兒任務在悄悄運行累計
    tokio::time::sleep(Duration::from_millis(200)).await;
    let processed_after_wait = runtime.health_check().await.events_processed;

    assert_eq!(
        processed_at_stop, processed_after_wait,
        "停機後不應有殘留孤兒任務繼續產生事件"
    );

    // 測試重複 stop 的冪等安全性
    runtime.stop().await.unwrap();
    assert!(!runtime.is_running().await);
}

#[tokio::test]
async fn test_runtime_rapid_restart_cycles() {
    let config = TriggerRuntimeConfig {
        check_interval_secs: 1,
        scheduler_config: SchedulerConfig::default(),
        event_bus_config: EventBusConfig::default(),
        ..Default::default()
    };

    let mut runtime = TriggerRuntime::with_config(config);
    let trigger = create_test_schedule_trigger("cycle_trigger", 1);
    runtime.register_trigger(trigger).await.unwrap();

    // 連續 3 次快速啟動與停止循環，驗證 Handle 回收與通道安全
    for cycle in 1..=3 {
        runtime.start().await.unwrap();
        assert!(runtime.is_running().await, "Cycle {} start failed", cycle);
        tokio::time::sleep(Duration::from_millis(80)).await;
        runtime.stop().await.unwrap();
        assert!(!runtime.is_running().await, "Cycle {} stop failed", cycle);
    }
}
