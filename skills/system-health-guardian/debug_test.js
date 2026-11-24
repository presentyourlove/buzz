import { CircuitBreaker } from './main.js';

const breaker = new CircuitBreaker(3, 1000);

console.log('Initial state:', breaker.state);
console.log('canExecute():', breaker.canExecute());

breaker.recordFailure();
console.log('After 1 failure:', breaker.state, breaker.failureCount, breaker.lastFailureTime);

breaker.recordFailure();
console.log('After 2 failures:', breaker.state, breaker.failureCount);

breaker.recordFailure();
console.log('After 3 failures:', breaker.state, breaker.failureCount, breaker.lastFailureTime);

console.log('canExecute() immediately:', breaker.canExecute());
console.log('State after canExecute():', breaker.state);

await new Promise(resolve => setTimeout(resolve, 1100));

console.log('\nAfter 1100ms wait:');
console.log('canExecute():', breaker.canExecute());
console.log('State after canExecute():', breaker.state);
console.log('lastFailureTime:', breaker.lastFailureTime);
console.log('Date.now():', Date.now());
console.log('Diff:', Date.now() - breaker.lastFailureTime);
console.log('Timeout:', breaker.timeout);
console.log('Should transition:', Date.now() - breaker.lastFailureTime > breaker.timeout);
