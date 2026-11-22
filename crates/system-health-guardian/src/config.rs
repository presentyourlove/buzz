//! Configuration management for System Health Guardian
//! 
//! This module handles configuration loading, validation, and management
//! for the System Health Guardian Phase A implementation.

use std::collections::HashMap;
use serde::{Deserialize, Serialize};

/// System configuration structure
#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct SystemConfig {
    pub monitoring_interval: u64,
    pub failure_threshold: u32,
    pub recovery_timeout: u64,
    pub alert_channels: Vec<String>,
    pub system_thresholds: ThresholdConfig,
    pub nostr_config: NostrConfig,
}

/// System thresholds configuration
#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct ThresholdConfig {
    pub cpu_warning: f64,
    pub cpu_critical: f64,
    pub memory_warning: u64,
    pub memory_critical: u64,
    pub disk_warning: u64,
    pub disk_critical: u64,
}

/// Nostr protocol configuration
#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct NostrConfig {
    pub relay_urls: Vec<String>,
    pub kind: u32,
    pub tags: Vec<String>,
    pub encryption_enabled: bool,
    pub channel_scope: String,
}

impl SystemConfig {
    /// Create default configuration
    pub fn default_config() -> Self {
        Self {
            monitoring_interval: 30, // seconds
            failure_threshold: 3,
            recovery_timeout: 60, // seconds
            alert_channels: vec!["console".to_string(), "nostr".to_string()],
            system_thresholds: ThresholdConfig {
                cpu_warning: 75.0,
                cpu_critical: 90.0,
                memory_warning: 4096, // MB
                memory_critical: 8192, // MB
                disk_warning: 80,
                disk_critical: 95,
            },
            nostr_config: NostrConfig {
                relay_urls: vec![
                    "wss://relay.nostr.info".to_string(),
                    "wss://nostr.diamondpool.io".to_string(),
                ],
                kind: 1, // Kind:1 Text Note
                tags: vec!["e".to_string(), "p".to_string(), "h".to_string(), "t".to_string()],
                encryption_enabled: true,
                channel_scope: "system-health".to_string(),
            },
        }
    }

    /// Validate configuration
    pub fn validate(&self) -> Result<(), String> {
        if self.monitoring_interval == 0 {
            return Err("Monitoring interval must be greater than 0".to_string());
        }
        
        if self.failure_threshold == 0 {
            return Err("Failure threshold must be greater than 0".to_string());
        }
        
        if self.recovery_timeout == 0 {
            return Err("Recovery timeout must be greater than 0".to_string());
        }
        
        if self.system_thresholds.cpu_warning >= self.system_thresholds.cpu_critical {
            return Err("CPU warning threshold must be less than critical threshold".to_string());
        }
        
        if self.system_thresholds.memory_warning >= self.system_thresholds.memory_critical {
            return Err("Memory warning threshold must be less than critical threshold".to_string());
        }
        
        if self.system_thresholds.disk_warning >= self.system_thresholds.disk_critical {
            return Err("Disk warning threshold must be less than critical threshold".to_string());
        }
        
        if self.nostr_config.kind == 0 {
            return Err("Nostr kind must be greater than 0".to_string());
        }
        
        Ok(())
    }

    /// Load configuration from environment or default
    pub fn load() -> Result<Self, String> {
        // In a real implementation, this would load from environment variables,
        // configuration files, or other sources. For Phase A, we use defaults.
        let config = Self::default_config();
        config.validate()?;
        Ok(config)
    }
}

/// Configuration manager
pub struct ConfigManager {
    config: SystemConfig,
}

impl ConfigManager {
    /// Create a new configuration manager
    pub fn new() -> Result<Self, String> {
        let config = SystemConfig::load()?;
        Ok(Self { config })
    }

    /// Get the current configuration
    pub fn get_config(&self) -> &SystemConfig {
        &self.config
    }

    /// Update configuration
    pub fn update_config(&mut self, new_config: SystemConfig) -> Result<(), String> {
        new_config.validate()?;
        self.config = new_config;
        Ok(())
    }

    /// Check if configuration is valid
    pub fn is_valid(&self) -> bool {
        self.config.validate().is_ok()
    }
}

/// Configuration utilities
pub mod utils {
    /// Generate configuration report
    pub fn generate_config_report(config: &SystemConfig) -> String {
        let mut report = String::new();
        report.push_str("📋 System Configuration Report\n");
        report.push_str(&format!("Monitoring Interval: {} seconds\n", config.monitoring_interval));
        report.push_str(&format!("Failure Threshold: {}\n", config.failure_threshold));
        report.push_str(&format!("Recovery Timeout: {} seconds\n", config.recovery_timeout));
        report.push_str(&format!("Alert Channels: {}\n", config.alert_channels.join(", ")));
        
        report.push_str("\n🔧 System Thresholds:\n");
        report.push_str(&format!("  CPU Warning: {}%, Critical: {}%\n", 
                                 config.system_thresholds.cpu_warning, 
                                 config.system_thresholds.cpu_critical));
        report.push_str(&format!("  Memory Warning: {} MB, Critical: {} MB\n",
                                 config.system_thresholds.memory_warning,
                                 config.system_thresholds.memory_critical));
        report.push_str(&format!("  Disk Warning: {}%, Critical: {}%\n",
                                 config.system_thresholds.disk_warning,
                                 config.system_thresholds.disk_critical));
        
        report.push_str("\n🔐 Nostr Configuration:\n");
        report.push_str(&format!("  Relay URLs: {}\n", config.nostr_config.relay_urls.join(", ")));
        report.push_str(&format!("  Kind: {}\n", config.nostr_config.kind));
        report.push_str(&format!("  Tags: {}\n", config.nostr_config.tags.join(", ")));
        report.push_str(&format!("  Encryption: {}\n", if config.nostr_config.encryption_enabled { "Enabled" } else { "Disabled" }));
        report.push_str(&format!("  Channel Scope: {}\n", config.nostr_config.channel_scope));
        
        report
    }
}

