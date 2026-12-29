// Load test of the ShopLab chat (LAB-97). Run it with `make load-test`: load-tests/scripts/run-chat-load.sh prepares the
// target, the conversation ids and the output directory, and evaluates the four SLOs afterwards. The only thresholds here
// are the safety breakers (abortOnFail): k6 has no informative thresholds, any failed one ends with exit code 99.
import http from 'k6/http';
import exec from 'k6/execution';
import { sleep } from 'k6';
import { Counter, Rate, Trend } from 'k6/metrics';
import { SharedArray } from 'k6/data';
import { parseSseResponse } from './lib/sse.js';

const PROFILE = __ENV.LOAD_PROFILE || 'baseline';
const BASE_URL = (__ENV.BASE_URL || 'http://localhost:8080').replace(/\/$/, '');
const RUN_ID = __ENV.RUN_ID || 'manual';
const RESULTS_DIR = (__ENV.RESULTS_DIR || '.').replace(/\/$/, '');
const MAX_VUS = Number(__ENV.MAX_VUS || 6);
const BASELINE_VUS = Number(__ENV.BASELINE_VUS || 2);
const BASELINE_DURATION = __ENV.BASELINE_DURATION || '5m';
const STEP_SECONDS = 120;
const REQUEST_TIMEOUT = '65s';
const BUDGET_CODE = 'SLHD_CHAT_00007';

const ttft = new Trend('chat_ttft_ms', true);
const turnDuration = new Trend('chat_turn_duration_ms', true);
const errorRate = new Rate('chat_error_rate');
const midstreamErrors = new Counter('chat_sse_midstream_errors');
const budgetErrors = new Counter('chat_budget_exceeded_errors');
const noContextTurns = new Counter('chat_no_context_turns');
const fragments = new Trend('chat_tokens_fragments');
const turnsCompleted = new Counter('chat_turns_completed');
const conversations = new Counter('chat_conversations');

const prompts = JSON.parse(open('./prompts.json'));

const conversationIds = PROFILE === 'multi-turn'
  ? new SharedArray('conversationIds', () => {
    const file = __ENV.CONVERSATION_IDS_FILE;
    if (!file) {
      throw new Error('multi-turn needs CONVERSATION_IDS_FILE (use make load-test)');
    }
    return open(file).split(/\r?\n/).filter((line) => line.length > 0);
  })
  : [];

// Steps of the ramp: 1, 2, 4, 6 ... up to MAX_VUS.
function rampSteps() {
  const steps = [1, 2, 4, 6].filter((vus) => vus <= MAX_VUS);
  if (steps[steps.length - 1] !== MAX_VUS) {
    steps.push(MAX_VUS);
  }
  return steps;
}

function scenario() {
  // A turn in flight is allowed to finish: the request timeout is 65 s, a conversation is three turns.
  switch (PROFILE) {
    case 'smoke':
      return { executor: 'shared-iterations', vus: 1, iterations: 5, maxDuration: '6m' };
    case 'baseline':
      return { executor: 'constant-vus', vus: BASELINE_VUS, duration: BASELINE_DURATION, gracefulStop: '70s' };
    case 'ramp': {
      const stages = [];
      for (const vus of rampSteps()) {
        stages.push({ duration: '0s', target: vus }, { duration: `${STEP_SECONDS}s`, target: vus });
      }
      return { executor: 'ramping-vus', startVUs: 1, stages, gracefulStop: '70s', gracefulRampDown: '70s' };
    }
    case 'multi-turn':
      return { executor: 'constant-vus', vus: 2, duration: __ENV.MULTI_TURN_DURATION || '5m', gracefulStop: '210s' };
    default:
      throw new Error(`Unknown LOAD_PROFILE '${PROFILE}' (smoke, baseline, ramp, multi-turn)`);
  }
}

const errorBreaker = PROFILE === 'ramp'
  ? { threshold: 'rate<0.50', abortOnFail: true, delayAbortEval: '90s' }
  : { threshold: 'rate<0.25', abortOnFail: true, delayAbortEval: '60s' };

export const options = {
  scenarios: { chat: scenario() },
  thresholds: {
    chat_budget_exceeded_errors: [{ threshold: 'count==0', abortOnFail: true }],
    chat_error_rate: [errorBreaker],
  },
  summaryTrendStats: ['avg', 'min', 'med', 'max', 'p(50)', 'p(95)', 'p(99)'],
};

function currentStep() {
  const steps = rampSteps();
  const index = Math.floor(exec.instance.currentTestRunDuration / 1000 / STEP_SECONDS);
  return String(steps[Math.min(index, steps.length - 1)]);
}

function turn(message, expectSources, conversationId) {
  const tags = PROFILE === 'ramp' ? { step: currentStep() } : {};
  const body = conversationId ? { message, conversationId } : { message };
  const res = http.post(`${BASE_URL}/api/chat`, JSON.stringify(body), {
    headers: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
      'X-Request-Id': `load-${RUN_ID}-${exec.vu.idInTest}-${exec.scenario.iterationInTest}-${Date.now()}`,
    },
    timeout: REQUEST_TIMEOUT,
    tags,
  });
  const parsed = parseSseResponse(res.body);
  const ok = res.status === 200 && parsed.hasDone && !parsed.hasError && parsed.tokenEvents > 0;

  errorRate.add(!ok, tags);
  if (res.status === 429 || parsed.errorCode === BUDGET_CODE) {
    budgetErrors.add(1, tags);
  }
  if (res.status === 200 && parsed.hasError) {
    midstreamErrors.add(1, tags);
  }
  if (!ok) {
    return;
  }
  turnsCompleted.add(1, tags);
  turnDuration.add(res.timings.duration, tags);
  if (parsed.doneFragments !== null) {
    fragments.add(parsed.doneFragments, tags);
  }
  if (parsed.hasSources) {
    // TTFB is the first SSE block: chat-service holds `sources` back until the first token of the model.
    ttft.add(res.timings.waiting, tags);
  } else if (expectSources) {
    noContextTurns.add(1, tags);
  }
}

function pause() {
  switch (PROFILE) {
    case 'smoke':
      sleep(1);
      break;
    case 'baseline':
      sleep(2 + Math.random() * 2);
      break;
    default:
      sleep(2);
  }
}

export default function () {
  const iteration = exec.scenario.iterationInTest;
  if (PROFILE !== 'multi-turn') {
    const prompt = prompts.singleTurn[iteration % prompts.singleTurn.length];
    turn(prompt.message, prompt.expectSources);
    pause();
    return;
  }
  if (iteration >= conversationIds.length) {
    // Never reuse an id: the cleanup and the cost per conversation rely on one conversation per id.
    sleep(5);
    return;
  }
  const conversation = prompts.multiTurn[iteration % prompts.multiTurn.length];
  for (const message of conversation.turns) {
    turn(message, true, conversationIds[iteration]);
    pause();
  }
  conversations.add(1);
  sleep(1);
}

export function handleSummary(data) {
  const count = (name) => (data.metrics[name] ? data.metrics[name].values.count : 0);
  return {
    [`${RESULTS_DIR}/k6-raw-summary.json`]: JSON.stringify(data, null, 2),
    stdout: `\nk6 ${PROFILE}: ${count('chat_turns_completed')} turnos completados de ${count('http_reqs')} peticiones\n`,
  };
}
