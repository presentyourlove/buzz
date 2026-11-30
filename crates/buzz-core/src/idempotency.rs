//! 冪等去重層 (Idempotent Deduplication Engine)
//! 針對 CEH 與 Event ID 實作高效能、低記憶體開銷之冪等過濾器
#![allow(missing_docs)]

use std::collections::HashSet;

/// 環形容量限定的去重快取 (Ring Buffer Set)
#[derive(Debug, Clone)]
pub struct IdempotencyFilter {
    capacity: usize,
    entries: Vec<String>,
    lookup: HashSet<String>,
    cursor: usize,
    total_checked: u64,
    duplicates_dropped: u64,
}

impl IdempotencyFilter {
    pub fn new(capacity: usize) -> Self {
        let cap = capacity.max(1);
        Self {
            capacity: cap,
            entries: Vec::with_capacity(cap),
            lookup: HashSet::with_capacity(cap),
            cursor: 0,
            total_checked: 0,
            duplicates_dropped: 0,
        }
    }

    /// 檢查給定指紋 (CEH) 是否已存在；若不存在則自動記錄並回傳 `true` (允許處理)
    /// 若已存在則回傳 `false` (重複，應予丟棄)
    pub fn check_and_record(&mut self, ceh: &str) -> bool {
        self.total_checked += 1;

        if self.lookup.contains(ceh) {
            self.duplicates_dropped += 1;
            return false;
        }

        // 插入新元素
        if self.entries.len() < self.capacity {
            self.entries.push(ceh.to_string());
            self.lookup.insert(ceh.to_string());
        } else {
            // 環形覆蓋最舊元素
            let old_key = &self.entries[self.cursor];
            self.lookup.remove(old_key);

            let new_key = ceh.to_string();
            self.lookup.insert(new_key.clone());
            self.entries[self.cursor] = new_key;

            self.cursor = (self.cursor + 1) % self.capacity;
        }

        true
    }

    pub fn total_checked(&self) -> u64 {
        self.total_checked
    }

    pub fn duplicates_dropped(&self) -> u64 {
        self.duplicates_dropped
    }

    pub fn current_size(&self) -> usize {
        self.lookup.len()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_idempotency_filter_dedup() {
        let mut filter = IdempotencyFilter::new(4);

        assert!(filter.check_and_record("hash_1"));
        assert!(filter.check_and_record("hash_2"));
        // 重複 hash_1
        assert!(!filter.check_and_record("hash_1"));
        assert_eq!(filter.duplicates_dropped(), 1);

        assert!(filter.check_and_record("hash_3"));
        assert!(filter.check_and_record("hash_4"));
        assert_eq!(filter.current_size(), 4);

        // 第 5 個元素應環形替換最舊的 hash_1
        assert!(filter.check_and_record("hash_5"));
        assert_eq!(filter.current_size(), 4);
    }
}
