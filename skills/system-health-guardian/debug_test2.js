import { CircuitBreaker } from './main.js';

const breaker = new CircuitBreaker(3, 1000);

breaker.recordFailure();
breaker.recordFailure();
breaker.recordFailure(); // OPEN

await new Promise(resolve => setTimeout(resolve, 1100));

console.log('Before canExecute():', breaker.state);
const canExec = breaker.canExecute();
console.log('canExecute() returned:', canExec);
console.log('After canExecute():', breaker.state);
