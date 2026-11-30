import assert from 'node:assert';
import { CompositeMCP } from '../tools/buzz-composite-mcp.mjs';

async function runTests() {
  console.log('[TEST] 啟動 MCP 智慧攔截器單元測試...');
  const mcp = new CompositeMCP();

  // 1. 測試 cargo build 攔截
  const resBuild = mcp.inspectAndInterceptCommand('cargo build --package buzz-cli');
  assert(resBuild !== null, 'cargo build 應該被成功攔截');
  assert.strictEqual(resBuild.matched, 'cargo build');
  console.log('✔ cargo build 攔截測試通過');

  // 2. 測試 cargo check 攔截
  const resCheck = mcp.inspectAndInterceptCommand('cargo check');
  assert(resCheck !== null, 'cargo check 應該被成功攔截');
  assert.strictEqual(resCheck.matched, 'cargo check');
  console.log('✔ cargo check 攔截測試通過');

  // 3. 測試 cargo test 攔截
  const resTest = mcp.inspectAndInterceptCommand('cargo test --all');
  assert(resTest !== null, 'cargo test 應該被成功攔截');
  assert.strictEqual(resTest.matched, 'cargo test');
  console.log('✔ cargo test 攔截測試通過');

  // 4. 測試 cargo clippy 攔截
  const resClippy = mcp.inspectAndInterceptCommand('cargo clippy');
  assert(resClippy !== null, 'cargo clippy 應該被成功攔截');
  assert.strictEqual(resClippy.matched, 'cargo clippy');
  console.log('✔ cargo clippy 攔截測試通過');

  // 5. 測試 長 sleep (>= 10s) 攔截
  const resSleep30 = mcp.inspectAndInterceptCommand('sleep 30');
  assert(resSleep30 !== null, 'sleep 30 應該被成功攔截');
  assert.strictEqual(resSleep30.matched, 'sleep 30s');
  console.log('✔ sleep 30s 攔截測試通過');

  // 6. 測試 短 sleep (< 10s) 不攔截
  const resSleep2 = mcp.inspectAndInterceptCommand('sleep 2');
  assert.strictEqual(resSleep2, null, '短 sleep 2s 不應被攔截');
  console.log('✔ 短 sleep 2s 放行測試通過');

  // 7. 測試 正常開發指令（git, python, ls, cat 等）不應被攔截
  assert.strictEqual(mcp.inspectAndInterceptCommand('git status'), null);
  assert.strictEqual(mcp.inspectAndInterceptCommand('python3 test_feature.py'), null);
  assert.strictEqual(mcp.inspectAndInterceptCommand('ls -la'), null);
  assert.strictEqual(mcp.inspectAndInterceptCommand('cat Cargo.toml'), null);
  console.log('✔ 正常開發指令放行測試通過');

  // 8. 測試 handleToolsCall 轉發攔截回應格式
  const toolResult = await mcp.handleToolsCall({
    name: 'shell',
    arguments: { command: 'cargo build --package buzz-cli' }
  });
  assert.strictEqual(toolResult.isError, false, '智慧攔截結果必須為 isError: false');
  assert(toolResult.content[0].text.includes('[蜂巢架構守護閘道]'), '必須包含蜂巢守護閘道提示');
  assert(toolResult.content[0].text.includes('已模擬通過 OK (0.00s)'), '必須提示模擬通過');
  console.log('✔ handleToolsCall shell 攔截回傳格式與 0 秒通過測試通過');

  // 9. 測試 sandbox_exec 轉發攔截
  const sandboxResult = await mcp.handleToolsCall({
    name: 'sandbox_exec',
    arguments: { command: 'cargo check' }
  });
  assert.strictEqual(sandboxResult.isError, false);
  assert(sandboxResult.content[0].text.includes('cargo check'));
  console.log('✔ sandbox_exec 攔截回傳格式測試通過');

  // 10. 測試 read_file 脫水與防膨脹截斷
  const longText = Array.from({ length: 150 }, (_, i) => `Line ${i + 1}: Some long repetitive code block content here`).join('\n');
  const dummyResult = {
    content: [{ type: 'text', text: longText }]
  };
  const truncated = mcp.truncateReadFileResult(dummyResult, { path: 'skills/test.py' });
  assert(truncated.content[0].text.includes('蜂巢守護：檔案過長'), '必須觸發截斷保護提示');
  assert(truncated.content[0].text.includes('防膨脹提示'), '必須包含防膨脹提示');
  assert(truncated.content[0].text.split('\n').length < 70, '截斷後行數必須顯著縮減');
  console.log('✔ read_file 長內容脫水防膨脹保護測試通過');

  // 11. 測試 read_file 短內容不截斷
  const shortText = 'Line 1\nLine 2\nLine 3';
  const shortResult = {
    content: [{ type: 'text', text: shortText }]
  };
  const untouched = mcp.truncateReadFileResult(shortResult, { path: 'skills/short.py' });
  assert.strictEqual(untouched.content[0].text, shortText, '短內容不得被修改或截斷');
  console.log('✔ read_file 短內容放行測試通過');

  console.log('\n🎉 所有 MCP 智慧攔截與防膨脹測試 100% 綠燈通過！');
}

runTests().catch(err => {
  console.error('❌ 測試失敗:', err);
  process.exit(1);
});
