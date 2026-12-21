import assert from 'node:assert/strict';
import test from 'node:test';
import { mentions } from './dataset';

test('recognizes both prices in a comma-separated comparison', () => {
  for (const price of [495.2, 378.9]) {
    assert.ok(mentions('495.20,378.90', price));
  }
});

test('preserves thousands groups, trailing zeros and signs', () => {
  assert.ok(mentions('$1,136.70', 1136.7));
  assert.ok(!mentions('$1,136.70', 136.7));
  assert.ok(!mentions('4,95.20', 495.2));
  assert.ok(!mentions('-$495.20', 495.2));
});
