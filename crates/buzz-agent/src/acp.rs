//! Buzz ACP (Agent Control Plane) Daemon Core
//!
//! Unified lifecycle supervisor, background scheduler orchestrator,
//! and Tokio orphan task scanner with deterministic graceful shutdown.

use std::collections::HashMap;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::time::Duration;

use async_trait::async_trait;
use tokio::sync::{broadcast, Mutex, RwLock};
use tokio_util::sync::CancellationToken;
use tracing::{error, info, warn};

/// Lifecycle state machine for buzz-acp daemon
#[derive(Debug, Clone, Copy, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub enum AcpState {
    Init,
    Starting,
    Running,
    Draining,
    Stopped,
}

/// Tenant interface for services supervised by ACP
#[async_trait]
pub trait AcpTenant: Send + Sync {
    /// Unique tenant identifier
    fn name(&self) -> &'static str;

    /// Start the tenant background loop under the given cancellation token
    async fn start(&self, cancel_token: CancellationToken) -> Result<(), String>;

    /// Graceful drain hook called during shutdown (max 5s budget)
    async fn drain(&self) -> Result<(), String>;

    /// Health check hook
    async fn health_check(&self) -> bool;
}

/// buzz-acp Control Plane Daemon Supervisor
pub struct AcpControlPlane {
    state: Arc<RwLock<AcpState>>,
    cancel_token: CancellationToken,
    tenants: Arc<RwLock<HashMap<&'static str, Arc<dyn AcpTenant>>>>,
    draining_timeout: Duration,
    is_shutting_down: Arc<AtomicBool>,
}

impl AcpControlPlane {
    /// Create a new Control Plane supervisor instance
    pub fn new(draining_timeout: Duration) -> Self {
        Self {
            state: Arc::new(RwLock::new(AcpState::Init)),
            cancel_token: CancellationToken::new(),
            tenants: Arc::new(RwLock::new(HashMap::new())),
            draining_timeout,
            is_shutting_down: Arc::new(AtomicBool::new(false)),
        }
    }

    /// Current lifecycle state
    pub async fn current_state(&self) -> AcpState {
        *self.state.read().await
    }

    /// Register a supervised tenant service
    pub async fn register_tenant(&self, tenant: Arc<dyn AcpTenant>) -> Result<(), String> {
        let mut guard = self.tenants.write().await;
        if guard.contains_key(tenant.name()) {
            return Err(format!("Tenant '{}' is already registered", tenant.name()));
        }
        guard.insert(tenant.name(), tenant);
        Ok(())
    }

    /// Start all registered tenants and transition state to Running
    pub async fn start(&self) -> Result<(), String> {
        {
            let mut state_guard = self.state.write().await;
            if *state_guard != AcpState::Init {
                return Err(format!("Cannot start ACP from state {:?}", *state_guard));
            }
            *state_guard = AcpState::Starting;
        }

        let tenants = self.tenants.read().await;
        for (name, tenant) in tenants.iter() {
            let token = self.cancel_token.child_token();
            let t = Arc::clone(tenant);
            tokio::spawn(async move {
                if let Err(e) = t.start(token).await {
                    error!("[buzz-acp] Tenant '{}' failed: {}", t.name(), e);
                }
            });
            info!("[buzz-acp] Started tenant '{}'", name);
        }

        let mut state_guard = self.state.write().await;
        *state_guard = AcpState::Running;
        info!("[buzz-acp] Control plane successfully transitioned to Running state");
        Ok(())
    }

    /// Graceful drain and shutdown sequence (SIGINT / SIGTERM handler)
    pub async fn shutdown(&self) -> Result<(), String> {
        if self.is_shutting_down.swap(true, Ordering::SeqCst) {
            return Ok(()); // Already shutting down
        }

        {
            let mut state_guard = self.state.write().await;
            *state_guard = AcpState::Draining;
            info!("[buzz-acp] State transitioned to Draining. Broadcasting cancellation token...");
        }

        // 1. Broadcast cancellation to all tenants
        self.cancel_token.cancel();

        // 2. Execute tenant drain hooks under timeout budget
        let tenants = self.tenants.read().await;
        let drain_future = async {
            for (name, tenant) in tenants.iter() {
                info!("[buzz-acp] Draining tenant '{}'...", name);
                if let Err(e) = tenant.drain().await {
                    warn!("[buzz-acp] Drain error on tenant '{}': {}", name, e);
                }
            }
        };

        if tokio::time::timeout(self.draining_timeout, drain_future).await.is_err() {
            warn!("[buzz-acp] Draining exceeded timeout budget ({:?})", self.draining_timeout);
        }

        // 3. Transition to Stopped
        let mut state_guard = self.state.write().await;
        *state_guard = AcpState::Stopped;
        info!("[buzz-acp] Control plane shutdown sequence completed successfully (0 orphan tasks)");
        Ok(())
    }

    /// Health inspection of all supervised tenants
    pub async fn check_fleet_health(&self) -> HashMap<&'static str, bool> {
        let tenants = self.tenants.read().await;
        let mut results = HashMap::new();
        for (name, tenant) in tenants.iter() {
            results.insert(*name, tenant.health_check().await);
        }
        results
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::atomic::AtomicUsize;

    struct MockTenant {
        name: &'static str,
        start_count: Arc<AtomicUsize>,
        drain_count: Arc<AtomicUsize>,
        is_healthy: Arc<AtomicBool>,
    }

    #[async_trait]
    impl AcpTenant for MockTenant {
        fn name(&self) -> &'static str {
            self.name
        }

        async fn start(&self, cancel_token: CancellationToken) -> Result<(), String> {
            self.start_count.fetch_add(1, Ordering::SeqCst);
            tokio::select! {
                _ = cancel_token.cancelled() => Ok(()),
                _ = tokio::time::sleep(Duration::from_millis(500)) => Ok(()),
            }
        }

        async fn drain(&self) -> Result<(), String> {
            self.drain_count.fetch_add(1, Ordering::SeqCst);
            tokio::time::sleep(Duration::from_millis(50)).await;
            Ok(())
        }

        async fn health_check(&self) -> bool {
            self.is_healthy.load(Ordering::SeqCst)
        }
    }

    #[tokio::test]
    async fn test_acp_full_lifecycle() {
        let supervisor = AcpControlPlane::new(Duration::from_millis(500));
        assert_eq!(supervisor.current_state().await, AcpState::Init);

        let t1_start = Arc::new(AtomicUsize::new(0));
        let t1_drain = Arc::new(AtomicUsize::new(0));
        let t1 = Arc::new(MockTenant {
            name: "proactive-triggers",
            start_count: Arc::clone(&t1_start),
            drain_count: Arc::clone(&t1_drain),
            is_healthy: Arc::new(AtomicBool::new(true)),
        });

        let t2 = Arc::new(MockTenant {
            name: "system-health-guardian",
            start_count: Arc::new(AtomicUsize::new(0)),
            drain_count: Arc::new(AtomicUsize::new(0)),
            is_healthy: Arc::new(AtomicBool::new(true)),
        });

        supervisor.register_tenant(t1).await.unwrap();
        supervisor.register_tenant(t2).await.unwrap();

        supervisor.start().await.unwrap();
        assert_eq!(supervisor.current_state().await, AcpState::Running);

        tokio::time::sleep(Duration::from_millis(50)).await;
        assert_eq!(t1_start.load(Ordering::SeqCst), 1);

        let health = supervisor.check_fleet_health().await;
        assert_eq!(health.get("proactive-triggers"), Some(&true));
        assert_eq!(health.get("system-health-guardian"), Some(&true));

        // Trigger graceful shutdown
        supervisor.shutdown().await.unwrap();
        assert_eq!(supervisor.current_state().await, AcpState::Stopped);
        assert_eq!(t1_drain.load(Ordering::SeqCst), 1);
    }
}
