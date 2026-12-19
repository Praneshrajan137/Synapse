// Play (truth session 8, stage D): the page side. The game runs in the engine's worker
// (synapse_web/play.py); this file only shows it. After the engine reports ready, nothing here or
// in the worker makes a network request: "Save my game" writes a file on this computer.
import { startEngine } from '../engine/client.mjs';
import { summary } from './summary.mjs';

const $ = (id) => document.getElementById(id);
const body = document.body;
const sections = ['intro', 'coin', 'decision', 'results'];
let game = null;
// The decision on screen. An order carries its number, so that the worker can tell a resent order
// from a new one: a retry after a failure never records an order twice (CodeRabbit on #166).
let shown = 0;
// The order sent and not yet followed by the next decision or the results. Once sent it stands as
// sent, as the worker holds it: its inputs are locked, and a retry resends this copy, never what the
// inputs say (CodeRabbit on #166). The next decision's fresh inputs, or the results, end it.
let pending = null;

function showOnly(...ids) {
  for (const id of sections) $(id).hidden = !ids.includes(id);
}

function cell(text, tag = 'td') {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}

function clockTime(hour) {
  return `${String(hour).padStart(2, '0')}:00`;
}

const engine = startEngine({
  group: 'play',
  onProgress: (text) => {
    $('engine-status').textContent = text;
  },
  // What the engine checked these files against: a visitor can look the commit up on GitHub or
  // Software Heritage, which this page cannot vouch for itself (truth session 8, F-72, P7).
  onProvenance: (p) => {
    body.dataset.commit = p.commit;
    const line = $('provenance-line');
    line.textContent = `The simulator's files were checked against commit ${p.commit}` +
      (p.kernel_tree ? `; its folder synapse_kernel is ${p.kernel_tree}` : '') +
      '. Look them up on GitHub or Software Heritage: this page cannot vouch for itself.';
    line.hidden = false;
  },
});

try {
  await engine.boot();
  $('engine-status').textContent = 'Ready. The simulator was checked against the published files.';
  $('start').disabled = false;
  body.dataset.state = 'ready';
} catch (error) {
  body.dataset.state = error.refusal ? 'refused' : 'error';
  body.dataset.error = error.message;
  $('engine-status').textContent = `The simulator could not start: ${error.message}`;
}

function coinFlip() {
  const draw = crypto.getRandomValues(new Uint32Array(3));
  const advice = (draw[0] & 1) === 1;
  const seed = ((BigInt(draw[1]) << 32n) | BigInt(draw[2])) >> 1n;
  return { draw: `0x${draw[0].toString(16).padStart(8, '0')}`, advice, seed: seed.toString() };
}

function renderDecision(state) {
  const when = state.eve
    ? `the evening before your first day, ${clockTime(state.hour)}`
    : `day ${state.day}, ${clockTime(state.hour)}`;
  $('decision-title').textContent = `Order ${state.number} of ${state.of}: ${when}`;
  $('decision-context').textContent =
    `You are ordering from ${state.supplier}. This order arrives on day ${state.lands_day} at ${clockTime(state.lands_hour)}.`;
  const rows = $('order-rows');
  rows.replaceChildren();
  for (const product of state.products) {
    const tr = document.createElement('tr');
    tr.append(cell(product.label, 'th'));
    tr.firstChild.scope = 'row';
    tr.append(cell(String(product.on_hand)), cell(String(product.expiring_before_delivery)), cell(String(product.on_order)), cell(String(product.sold_since_last_order)));
    const advice = cell(product.advice === null ? '' : String(product.advice));
    advice.className = 'advice-column';
    tr.append(advice);
    const td = document.createElement('td');
    const input = document.createElement('input');
    input.type = 'number';
    input.min = '0';
    input.max = '10000';
    input.step = '1';
    input.required = true;
    input.inputMode = 'numeric';
    input.dataset.item = String(product.item);
    input.setAttribute('aria-label', `Your order for ${product.label}`);
    td.append(input);
    tr.append(td);
    rows.append(tr);
  }
  for (const node of document.querySelectorAll('.advice-column')) node.hidden = !game.advice;
  showOnly('coin', 'decision');
  shown = state.number;
  pending = null;
  body.dataset.state = 'playing';
  body.dataset.decision = String(state.number);
  delete body.dataset.error;
  rows.querySelector('input')?.focus();
}

function percent(x) {
  return `${(100 * x).toFixed(1)}%`;
}

function renderResults(results) {
  const stores = ['you', 'rule', 'synapse'];
  const measures = [
    ['Customers served (fill)', (s) => percent(s.fill)],
    ['Units sold', (s) => String(s.sold)],
    ['Units customers wanted but could not buy', (s) => String(s.lost)],
    ['Units that spoiled', (s) => String(s.wasted)],
    ['Money lost (missed margin, spoiled stock, holding)', (s) => s.money.toFixed(2)],
  ];
  const tbody = $('results-table').querySelector('tbody');
  tbody.replaceChildren();
  for (const [label, show] of measures) {
    const tr = document.createElement('tr');
    tr.append(cell(label, 'th'));
    tr.firstChild.scope = 'row';
    for (const name of stores) tr.append(cell(show(results.stores[name])));
    tbody.append(tr);
  }
  const items = $('items-table').querySelector('tbody');
  items.replaceChildren();
  for (const { item, label } of results.featured) {
    const tr = document.createElement('tr');
    tr.append(cell(label, 'th'));
    tr.firstChild.scope = 'row';
    for (const name of stores) tr.append(cell(results.stores[name].items[String(item)].money.toFixed(2)));
    items.append(tr);
  }
  $('results-summary').textContent = summary(
    results.stores.you.money,
    results.stores.rule.money,
    results.stores.synapse.money,
  );
  $('arm-disclosure').textContent = game.advice
    ? `The coin (draw ${game.draw}) chose to show you SYNAPSE's suggestions.`
    : `The coin (draw ${game.draw}) chose not to show you SYNAPSE's suggestions.`;
  game.results = results;
  pending = null;
  showOnly('results');
  delete body.dataset.error;
  body.dataset.state = 'done';
  $('results-heading').focus();
}

// No answer is waited for in silence (CodeRabbit on #166, F-96). A worker that stalls, or dies
// without an error, never answers, and the page cannot tell it from a slow one. So after
// PATIENCE_MS the page says so and names the next step, and it keeps waiting: a late answer still
// counts, and nothing is sent twice. Starting a new engine in the page would fetch its files again
// after Play is ready, which Play never does. Whether a game should outlive its engine is the
// operator's choice (truth session 8, F-96).
const PATIENCE_MS = 20_000;

async function act(action, payload) {
  $('busy').textContent = 'Preparing the next decision.';
  $('place').disabled = true;
  const patience = setTimeout(() => {
    body.dataset.waiting = 'long';
    $('busy').textContent =
      `No answer yet after ${PATIENCE_MS / 1000} seconds. On a slow device the simulator may still be ` +
      'working, so you can keep waiting. If nothing changes, reloading the page starts a new game.';
  }, PATIENCE_MS);
  try {
    const answer = await engine.play(action, payload);
    return answer.result;
  } finally {
    clearTimeout(patience);
    delete body.dataset.waiting;
    $('busy').textContent = '';
    $('place').disabled = false;
  }
}

$('start-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  if ($('start').disabled) return;
  $('start').disabled = true;
  const days = Number(new FormData($('start-form')).get('days'));
  const flip = coinFlip();
  game = { ...flip, days, started: new Date().toISOString() };
  body.dataset.advice = flip.advice ? 'shown' : 'hidden';
  body.dataset.coin = flip.draw;
  $('coin-text').textContent = flip.advice
    ? `The coin (draw ${flip.draw}): you will see SYNAPSE's suggested order at every decision.`
    : `The coin (draw ${flip.draw}): you will not see SYNAPSE's suggestions in this game.`;
  showOnly('coin');
  await startGame();
});

$('retry-start').addEventListener('click', startGame);

// Every failure names the next step, and the step after it: the page cannot tell an answer that was
// lost from a worker whose game is gone, which fails every retry (F-96).
function failed(error, retry = '') {
  body.dataset.state = 'error';
  body.dataset.error = error.message;
  const next = retry
    ? `${retry} If that keeps failing, reload the page to start a new game.`
    : 'Reload the page to start a new game.';
  $('busy').textContent = `Something went wrong: ${error.message} ${next}`;
}

// Starts the game the coin drew. A failed start leaves "Try again", which resends the same start:
// the coin stands as drawn, and the worker, which installs a game all or nothing, begins the same
// game (CodeRabbit on #166).
async function startGame() {
  $('retry-start').hidden = true;
  try {
    renderDecision(await act('new', { seed: game.seed, days: game.days, advice: game.advice }));
  } catch (error) {
    failed(error, 'The coin stands as drawn: press "Try again" to start this game.');
    $('retry-start').hidden = false;
    $('retry-start').focus();
  }
}

$('order-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  if (pending === null) {
    const inputs = $('order-rows').querySelectorAll('input');
    const quantities = {};
    for (const input of inputs) {
      const value = Number(input.value);
      if (!Number.isInteger(value) || value < 0 || value > 10000) {
        input.setCustomValidity('A whole number from 0 to 10,000');
        input.reportValidity();
        return;
      }
      input.setCustomValidity('');
      quantities[input.dataset.item] = value;
    }
    pending = { quantities, number: shown };
    for (const input of inputs) input.readOnly = true;
  }
  // A retry resends the same order under the same number. The worker answers a resent order
  // without recording it again; after the last order it answers with the end again, and the
  // results are asked for once more.
  try {
    const state = await act('submit', pending);
    if (state.done) renderResults(await act('results', {}));
    else renderDecision(state);
  } catch (error) {
    failed(error, pending ? 'Your order stands as you sent it: press "Place these orders" to send it again.' : '');
  }
});

$('save').addEventListener('click', () => {
  const record = JSON.stringify({ ...game, saved: new Date().toISOString() }, null, 1);
  const url = URL.createObjectURL(new Blob([record], { type: 'application/json' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = 'synapse-play-game.json';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 0);
});

$('again').addEventListener('click', () => {
  game = null;
  showOnly('intro');
  $('start').disabled = false;
  body.dataset.state = 'ready';
  $('start').focus();
});
