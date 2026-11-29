"""
State Reconciler & Git Notes Concurrency Test
對應：後台架構進化項目 A3

驗收標準：
1. 支援 refs/buzz/state/* 原子讀寫。
2. 模擬 10 次併發寫入零漂移，協調延遲 < 5 秒。
3. 單向編譯看板驗證。
"""

import unittest
import time
import os
import sys
import threading

# 將技能目錄加入路徑
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "skills", "state_reconciler")))
from git_notes_engine import GitNotesStateEngine
from board_generator import BoardGenerator

class TestStateReconciliation(unittest.TestCase):
    def setUp(self):
        self.engine = GitNotesStateEngine()
        self.generator = BoardGenerator(self.engine.repo_root)

    def test_single_task_state_write_and_read(self):
        record = self.engine.set_task_state(
            task_id="test.1",
            status="completed",
            assignee="Antigravity",
            title="測試任務 1",
            evidence="Unit Test Evidence",
            priority="P0"
        )
        self.assertEqual(record["task_id"], "test.1")
        self.assertEqual(record["status"], "completed")

        all_states = self.engine.get_all_states()
        self.assertIn("test.1", all_states)
        self.assertEqual(all_states["test.1"]["assignee"], "Antigravity")

    def test_concurrent_10_writes_zero_drift(self):
        """模擬 10 次併發狀態寫入，驗收延遲 < 5 秒與資料完整性"""
        start_time = time.time()
        threads = []
        errors = []

        def worker(idx):
            try:
                self.engine.set_task_state(
                    task_id=f"concurrent.{idx}",
                    status="completed" if idx % 2 == 0 else "in_progress",
                    assignee=f"Agent-{idx}",
                    title=f"併發測試任務 {idx}",
                    evidence=f"Thread {idx} check",
                    priority="P1"
                )
            except Exception as e:
                errors.append(e)

        for i in range(10):
            t = threading.Thread(target=worker, args=(i,))
            threads.append(t)
            t.start()

        for t in threads:
            t.join()

        elapsed = time.time() - start_time
        self.assertEqual(len(errors), 0, f"Concurrent writes had errors: {errors}")
        self.assertLess(elapsed, 5.0, f"Coordination latency must be < 5s, got {elapsed:.2f}s")

        # 讀取並確認 10 筆皆在
        states = self.engine.get_all_states()
        for i in range(10):
            self.assertIn(f"concurrent.{i}", states)

    def test_board_generator_rendering(self):
        mock_states = {
            "1.1": {"task_id": "1.1", "title": "優先級梳理", "assignee": "Honey", "status": "completed", "priority": "P0", "evidence": "OK"},
            "2.1": {"task_id": "2.1", "title": "RCA 分析", "assignee": "Antigravity", "status": "completed", "priority": "P1", "evidence": "RCA.md"}
        }
        rendered = self.generator.render_todo_list_markdown(mock_states)
        self.assertIn("每日進化待辦看板", rendered)
        self.assertIn("1.1", rendered)
        self.assertIn("2.1", rendered)
        self.assertIn("✅ 完成", rendered)

if __name__ == "__main__":
    unittest.main()
