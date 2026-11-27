#!/usr/bin/env bash
set -e

exec > /tmp/buzz_build_agent.log 2>&1

echo "=== Build started at $(date) ==="
export RUSTUP_TOOLCHAIN=stable
export CARGO_BUILD_JOBS=1
export CARGO_INCREMENTAL=0
export PATH="/opt/buzz/bin:/home/ubuntu/.cargo/bin:/usr/local/bin:/usr/bin:/bin"

cd /opt/buzz
echo "=== Running cargo build --release -p buzz-agent ==="
cargo build --release -p buzz-agent

echo "=== Testing compiled binary ==="
/opt/buzz/target/release/buzz-agent --help | head -n 5

echo "=== Atomic replacing /usr/local/bin/buzz-agent ==="
sudo cp /opt/buzz/target/release/buzz-agent /usr/local/bin/buzz-agent.new
sudo chmod +x /usr/local/bin/buzz-agent.new
sudo mv /usr/local/bin/buzz-agent.new /usr/local/bin/buzz-agent

echo "=== Verifying /usr/local/bin/buzz-agent ==="
ls -lh /usr/local/bin/buzz-agent
/usr/local/bin/buzz-agent --help | head -n 5
echo "=== Build and replacement successful at $(date) ==="
