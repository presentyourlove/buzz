//! System Health Guardian - Main Entry Point
//! 
//! This module serves as the main entry point for the System Health Guardian CLI tool,
//! providing command-line interface for system health monitoring and management.

use crate::system_health_guardian::SystemHealthGuardian;
use std::process;

fn main() {
    println!("🎯 System Health Guardian - CLI Tool");
    println!("=" * 50);
    
    let mut guardian = SystemHealthGuardian::new();
    
    // Collect metrics
    if let Err(e) = guardian.collect_metrics() {
        eprintln!("❌ Failed to collect metrics: {}", e);
        process::exit(1);
    }
    
    // Run health simulation
    if let Err(e) = guardian.run_health_simulation() {
        eprintln!("❌ Health simulation failed: {}", e);
        process::exit(1);
    }
    
    // Perform health check
    if let Err(e) = guardian.perform_health_check() {
        eprintln!("❌ Health check failed: {}", e);
        process::exit(1);
    }
    
    println!("\n✅ System Health Guardian Phase A implementation completed successfully!")
    println!("📋 For detailed implementation guide, refer to the comprehensive report in the OUTBOX directory.")
}

