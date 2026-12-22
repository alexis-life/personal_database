'use strict';

// ── Pop Cubes rendering ───────────────────────────────────────────────────────
// Owned-only collection: the page lists owned cubes grouped by series, the same
// way Pop Beans only shows owned items rather than a full checklist.

function popCubesOwned() {
  return CUBES.filter(function(c) { return c.owned === 'yes'; });
}

function popCubesForFilter(filter) {
  var data = popCubesOwned();
  if (filter === 'all') return data;
  return data.filter(function(c) { return c.series === filter; });
}

function renderPopCubes() {
  var filter = popCubeSeries;
  var data   = popCubesForFilter(filter);

  var section = document.getElementById('section-popcubes');
  section.classList.toggle('series-filter', filter !== 'all');

  _renderPopCubeStats(data, filter);
  _renderPopCubeCharts(data, filter);
  renderPopCubesTable();
}

function _renderPopCubeStats(data, filter) {
  var grid = document.getElementById('pc-stat-grid');
  if (filter === 'all') {
    var seriesCount = new Set(data.map(function(c) { return c.series; })).size;
    grid.innerHTML =
      statCard(1, 'Owned',  data.length,  'in collection') +
      statCard(2, 'Series', seriesCount,  'unique series');
  } else {
    grid.innerHTML =
      statCard(1, 'Owned', data.length, 'in ' + filter);
  }
}

function _renderPopCubeCharts(data, filter) {
  var grid = document.getElementById('pc-chart-grid');
  destroyCharts(['chart-popcubes-series', 'chart-popcubes-how', 'chart-popcubes-growth']);

  if (filter === 'all') {
    // Full-width series bars so long series names stay readable, matching Dimoo.
    grid.className = '';
    grid.innerHTML =
      '<div class="chart-grid" style="margin-bottom:20px">' +
        chartCard('Owned by Series', 'chart-popcubes-series', 'wide', 'medium') +
      '</div>' +
      '<div class="chart-grid">' +
        chartCard('Acquisition Method', 'chart-popcubes-how',    '', 'medium') +
        chartCard('Collection Growth',  'chart-popcubes-growth', '', 'medium') +
      '</div>';
    _popCubeSeriesChart('chart-popcubes-series', data);
  } else {
    grid.className = 'chart-grid';
    grid.innerHTML =
      chartCard('Acquisition Method', 'chart-popcubes-how',    '', 'medium') +
      chartCard('Collection Growth',  'chart-popcubes-growth', '', 'medium');
  }

  _dimooAcquisitionChart('chart-popcubes-how', data);
  _dimooGrowthChart('chart-popcubes-growth', data);
}

function _popCubeSeriesChart(canvasId, data) {
  var seen = [];
  data.forEach(function(c) {
    var s = c.series || 'unknown';
    if (seen.indexOf(s) === -1) seen.push(s);
  });
  if (!seen.length) {
    var el = document.getElementById(canvasId);
    if (el) el.parentNode.innerHTML = '<p style="color:var(--c7);font-size:0.85rem;padding:8px 0">No series data available.</p>';
    return;
  }
  var counts = seen.map(function(s) {
    return data.filter(function(c) { return (c.series || 'unknown') === s; }).length;
  });
  safeChart(canvasId, {
    type: 'bar',
    data: { labels: seen, datasets: [{ label: 'owned', data: counts, backgroundColor: C.rose }] },
    options: {
      maintainAspectRatio: false,
      indexAxis: 'y',
      scales: {
        x: { ticks: { font: { family: 'Poppins', size: 11 }, color: C.maroon, precision: 0 }, grid: { color: C.pale }, beginAtZero: true },
        y: { ticks: { font: { family: 'Poppins', size: 10 }, color: C.text }, grid: { display: false }, afterFit: function(scale) { scale.width = Math.max(scale.width, 180); } }
      },
      plugins: { legend: { display: false } }
    }
  });
}

// ── Pop Cubes table ───────────────────────────────────────────────────────────
function renderPopCubesTable() {
  var search = document.getElementById('pc-search').value.toLowerCase();
  var filter = popCubeSeries;
  var rows   = popCubesForFilter(filter);

  if (search) rows = rows.filter(function(c) {
    return (c.name   || '').toLowerCase().indexOf(search) !== -1 ||
           (c.series || '').toLowerCase().indexOf(search) !== -1 ||
           (c.who    || '').toLowerCase().indexOf(search) !== -1 ||
           (c.how    || '').toLowerCase().indexOf(search) !== -1;
  });

  var s = popCubeSort;
  if (s.col) {
    var dir = s.dir === 'asc' ? 1 : -1;
    rows.sort(function(a, b) {
      if (s.col === 'name') return dir * (a.name || '').localeCompare(b.name || '');
      if (s.col === 'how')  return dir * (a.how  || '').localeCompare(b.how  || '');
      if (s.col === 'date') {
        var da = parseDate(a.purchase_date) || new Date(0);
        var db = parseDate(b.purchase_date) || new Date(0);
        return dir * (da - db);
      }
      return 0;
    });
  }

  updateSortIndicators('section-popcubes', s);
  document.getElementById('pc-count').textContent = rows.length;

  var tbody = document.getElementById('pc-tbody');
  tbody.innerHTML = '';

  if (!rows.length) {
    tbody.innerHTML = '<tr class="no-data-row"><td colspan="5">No pop cubes match the current filters.</td></tr>';
    return;
  }

  rows.forEach(function(c) {
    var tr = document.createElement('tr');
    var who = _fmtWho(c.who);
    tr.innerHTML =
      '<td>' + esc(c.name) + '</td>' +
      '<td class="col-series">' + esc(c.series || '') + '</td>' +
      '<td>' + esc(c.how || '\u2014') + '</td>' +
      '<td>' + esc(who && who !== 'n/a' ? who : '\u2014') + '</td>' +
      '<td>' + (c.purchase_date && c.purchase_date !== 'n/a' ? esc(c.purchase_date) : '\u2014') + '</td>';
    tbody.appendChild(tr);
  });
}
