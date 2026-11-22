#!/usr/bin/env bash
set -e

# Define expected counts
declare -A expected_redflags=(
  ["skills/quant-methods/alpha-research/SKILL.md"]=6
  ["skills/quant-methods/var-models/SKILL.md"]=7
  ["skills/strategies/trend-following/SKILL.md"]=7
)

declare -A expected_dod=(
  ["skills/quant-methods/alpha-research/SKILL.md"]=6
  ["skills/quant-methods/var-models/SKILL.md"]=7
  ["skills/strategies/trend-following/SKILL.md"]=7
)

fail=0

for skill_path in "${!expected_redflags[@]}"; do
  expected_red=${expected_redflags[$skill_path]}
  expected_dod=${expected_dod[$skill_path]}

  if [[ ! -f "$skill_path" ]]; then
    echo "❌ $skill_path: file not found"
    ((fail++))
    continue
  fi

  red_count=$(grep -c "紅旗" "$skill_path")
  dod_count=$(grep -c "DoD" "$skill_path")

  if [[ $red_count -ne $expected_red ]]; then
    echo "❌ $skill_path: 紅旗 count $red_count (expected $expected_red)"
    ((fail++))
  else
    echo "✅ $skill_path: 紅旗 count $red_count"
  fi

  if [[ $dod_count -ne $expected_dod ]]; then
    echo "❌ $skill_path: DoD count $dod_count (expected $expected_dod)"
    ((fail++))
  else
    echo "✅ $skill_path: DoD count $dod_count"
  fi
done

if [[ $fail -eq 0 ]]; then
  echo "🎉 All skills passed audit."
else
  echo "🚨 Audit failed with $fail issues."
fi
