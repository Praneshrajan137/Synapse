// Play's results in one sentence (truth session 8, stage D): the money the visitor lost against the
// better of the two stores. It compares the cents the results table shows, so the sentence never
// contradicts the table: a tie is a tie, not a win (CodeRabbit on #166).
function cents(money) {
  return Math.round(Number(money.toFixed(2)) * 100);
}

export function summary(you, rule, synapse) {
  const mine = cents(you);
  const best = Math.min(cents(rule), cents(synapse));
  if (mine < best) return 'You lost less money than both the strong rule and SYNAPSE on these six products.';
  if (mine === best) return 'You lost as much money as the better of the strong rule and SYNAPSE on these six products.';
  return `You lost ${((mine - best) / 100).toFixed(2)} more than the better of the two on these six products.`;
}
