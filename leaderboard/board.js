'use strict';

const $ = selector => document.querySelector(selector);
const colors = {
  'OpenAI': '#4eb7aa', 'Anthropic': '#e37658', 'Meta': '#64c2eb', 'Google': '#548bdb',
  'Moonshot AI': '#a87ab0', 'NVIDIA': '#83b72e', 'Qwen': '#df75af',
  'DeepSeek': '#e19eab', 'Thinking Machines': '#97bd42', 'Z.ai': '#d3b740'
};

// Decorative, deterministic point field, independent of the results.
function drawHelix() {
  const canvas = $('#helix');
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  let state = 123;
  const random = () => (state = state * 16807 % 2147483647) / 2147483647;
  const noise = () => random() + random() + random() - 1.5;
  ctx.scale(2, 2);
  for (let i = 0; i < 7800; i++) {
    const t = random(), x = 550 * t;
    const a = t * 3.6 * Math.PI - 1.55;
    const y = 93 + 10 * Math.cos(t * 6) + 45 * Math.sin(a);
    const z = Math.cos(a);
    const spread = 8 + 16 * (1 - z) + (i % 6 === 0 ? 50 : 0);
    const position = i % 2 ? y : 182 - y;
    const fade = Math.min(1, t * 6, (1 - t) * 6);
    ctx.globalAlpha = fade * (0.27 + random() * 0.7);
    ctx.fillStyle = i % 2 ? '#152b29' : '#28b6a4';
    ctx.beginPath();
    ctx.arc(x + noise() * spread, position + noise() * spread, .48 + random() * .98, 0, 2 * Math.PI);
    ctx.fill();
  }
}

function start(data) {
  const {models, trials, coverageFloor} = data;
  const date = new Date(data.date + 'T00:00:00Z').toLocaleDateString('en-US',
    {month:'short', day:'numeric', year:'numeric', timeZone:'UTC'});
  const groups = document.querySelectorAll('[data-scope]');
  const sorts = document.querySelectorAll('[data-sort]');
  let scope = 'overall', sortBy = 'score', ascending = false;
  for (const time of document.querySelectorAll('time')) {
    time.dateTime = data.date;
    time.textContent = date;
  }

  function makeRow({model, stats, rank}) {
    const row = $('#row').content.cloneNode(true);
    const set = (name, text) => { row.querySelector('.' + name).textContent = text; };
    const place = row.querySelector('.place');
    if (rank <= 3 && stats.solved > 0) {
      place.classList.add('medal');
      place.dataset.rank = rank;
    }
    set('place', rank);
    set('model', model.name);
    if (stats.eligible) {
      const badge = document.createElement('span');
      badge.className = 'eligible';
      badge.title = 'Meets the ' + coverageFloor + '% validity requirement in every direction';
      badge.textContent = '✓';
      row.querySelector('.model').append(badge);
    }
    set('valid', stats.valid + '/' + stats.outputs);
    set('solved', stats.solved + '/' + stats.pairs);
    set('score', stats.score.toFixed(2) + '%');
    const bar = row.querySelector('.bar span');
    bar.style.width = stats.score + '%';
    bar.style.backgroundColor = colors[model.provider] || '#747c82';
    const validity = stats.eligible ? 'Rank eligible' : 'Unranked';
    const summary = row.querySelector('summary');
    summary.setAttribute('aria-label', [model.name, stats.score.toFixed(2) + '% pass rate',
      stats.valid + ' of ' + stats.outputs + ' valid outputs', stats.solved + ' of ' +
      stats.pairs + ' pairs solved', validity].join(', '));
    const more = row.querySelector('.more');
    const facts = [
      model.provider + ' · ' + (model.route === 'native' ? 'Native API' : 'Modal'),
      stats.valid + '/' + stats.outputs + ' valid outputs',
      stats.complete + '/' + stats.pairs + ' complete pairs',
      stats.solved + '/' + stats.pairs + ' solved',
      stats.minimum.toFixed(1) + '% lowest direction validity',
      validity
    ];
    for (const fact of facts) {
      const span = document.createElement('span');
      span.textContent = fact;
      more.append(span);
    }
    return row;
  }

  function render() {
    const route = $('#route').value;
    const rows = models.map(model => ({model, stats: scope === 'overall' ? model.overall : model.arms[scope]}))
      .filter(({model, stats}) => route === 'all' || route === model.route || (route === 'eligible' && stats.eligible))
      .sort((a,b) => b.stats.score - a.stats.score);
    const pairs = scope === 'overall' ? models[0].overall.pairs : models[0].arms[scope].pairs;
    $('#counts').textContent = [rows.length + (rows.length === 1 ? ' model' : ' models'), pairs + ' pairs',
      trials + (trials === 1 ? ' trial' : ' trials')].join('  ·  ');
    rows.forEach((row, i) => {
      row.rank = i && row.stats.score === rows[i-1].stats.score ? rows[i-1].rank : i + 1;
    });
    const byName = (a,b) => a.model.name.localeCompare(b.model.name, 'en');
    rows.sort((a,b) => {
      const delta = sortBy === 'name' ? byName(a,b) : a.stats[sortBy] - b.stats[sortBy];
      return (ascending ? delta : -delta) || a.rank - b.rank || byName(a,b);
    });
    for (const button of groups) button.setAttribute('aria-pressed', button.dataset.scope === scope);
    for (const button of sorts) {
      const active = button.dataset.sort === sortBy;
      button.dataset.order = !active ? '' : ascending ? 'asc' : 'desc';
      button.setAttribute('aria-label', 'Sort by ' + button.textContent +
        (active ? ascending ? ', currently ascending' : ', currently descending' : ''));
    }
    $('#results').replaceChildren(...rows.map(makeRow));
    const eligible = rows.filter(row => row.stats.eligible);
    $('#coverage').textContent = 'Pilot positions reflect observed pass rates. ✓ ' +
      eligible.length + ' of ' + rows.length + ' eligible for ranking (≥' + coverageFloor + '% valid outputs in every direction).';
  }

  for (const button of groups) button.addEventListener('click', () => {
    scope = button.dataset.scope;
    render();
  });
  for (const button of sorts) button.addEventListener('click', () => {
    const next = button.dataset.sort;
    ascending = next === sortBy ? !ascending : next === 'name';
    sortBy = next;
    render();
  });
  $('#route').addEventListener('change', render);
  render();
  $('#panel').hidden = false;
}

drawHelix();
fetch('results.json', {cache: 'no-cache'})
  .then(response => {
    if (!response.ok) throw new Error('No results');
    return response.json();
  })
  .then(start)
  .catch(() => { $('#error').hidden = false; });
