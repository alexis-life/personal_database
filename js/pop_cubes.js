'use strict';

// ── Pop Cubes rendering ───────────────────────────────────────────────────────
// Owned-only collection (like Pop Beans): every row is an owned figure,
// grouped by series. No missing/checklist items.

function popCubesForFilter(filter) {
  if (filter === 'all') return POPCUBES.slice();
  return POPCUBES.filter(function(c) { return c.series === filter; });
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
      statCard(1, 'Owned',  data.length, 'in collection') +
      statCard(2, 'Series', seriesCount, 'unique series');
  } else {
    grid.innerHTML =
      statCard(1, 'Owned', data.length, 'in ' + filter);
  }
}

function _renderPopCubeCharts(data, filter) {
  var grid = document.getElementById('pc-chart-grid');
  destroyCharts(['chart-popcube-series', 'chart-popcube-how', 'chart-popcube-growth']);

  grid.className = 'chart-grid';

  if (filter === 'all') {
    grid.innerHTML =
      chartCard('By Series',          'chart-popcube-series', '', 'medium') +
      chartCard('Acquisition Method', 'chart-popcube-how',    '', 'medium') +
      chartCard('Collection Growth',  'chart-popcube-growth', '', 'medium');
    _popCubeSeriesChart('chart-popcube-series', data);
    _popCubeAcquisitionChart('chart-popcube-how', data);
  } else {
    grid.innerHTML =
      chartCard('Acquisition Method', 'chart-popcube-how',    '', 'medium') +
      chartCard('Collection Growth',  'chart-popcube-growth', '', 'medium');
    _popCubeAcquisitionChart('chart-popcube-how', data);
  }
  _popCubeGrowthChart('chart-popcube-growth', data);
}

function _popCubeSeriesChart(canvasId, data) {
  var map = {};
  data.forEach(function(c) {
    var s = c.series || 'unknown';
    map[s] = (map[s] || 0) + 1;
  });
  var keys = Object.keys(map);
  if (!keys.length) {
    var el = document.getElementById(canvasId);
    if (el) el.parentNode.innerHTML = '<p style="color:var(--c7);font-size:0.85rem;padding:8px 0">No series data available.</p>';
    return;
  }
  safeChart(canvasId, {
    type: 'doughnut',
    data: { labels: keys, datasets: [{ data: keys.map(function(k) { return map[k]; }), backgroundColor: PALETTE }] },
    options: {
      maintainAspectRatio: false,
      plugins: {
        legend: { position: 'bottom', labels: { font: { family: 'Poppins', size: 11 }, color: '#522e38', boxWidth: 14 } }
      }
    }
  });
}

function _popCubeAcquisitionChart(canvasId, data) {
  var howMap = {};
  data.forEach(function(d) {
    var raw = ((d.how || 'unknown')).toLowerCase().trim();
    var k;
    if      (raw.indexOf('blind') !== -1)                                  k = 'blind box';
    else if (raw.indexOf('gift')  !== -1)                                  k = 'gift';
    else if (raw.indexOf('self')  !== -1 || raw === 'bought')              k = 'self bought';
    else if (raw.indexOf('trade') !== -1)                                  k = 'trade';
    else if (raw.indexOf('pre') !== -1 || raw.indexOf('second') !== -1)    k = 'pre-owned';
    else if (raw === 'n/a' || raw === '')                                  k = 'unknown';
    else k = raw;
    howMap[k] = (howMap[k] || 0) + 1;
  });

  var keys = Object.keys(howMap);
  if (!keys.length) {
    var el = document.getElementById(canvasId);
    if (el) el.parentNode.innerHTML = '<p style="color:var(--c7);font-size:0.85rem;padding:8px 0">No owned pop cubes in this filter.</p>';
    return;
  }

  safeChart(canvasId, {
    type: 'doughnut',
    data: { labels: keys, datasets: [{ data: keys.map(function(k) { return howMap[k]; }), backgroundColor: PALETTE }] },
    options: { maintainAspectRatio: false, plugins: { legend: legendRight() } }
  });
}

function _popCubeGrowthChart(canvasId, data) {
  var monthCounts = {};
  data.filter(function(c) { return c.purchase_date && c.purchase_date !== 'n/a'; })
      .forEach(function(c) {
        var dt = parseDate(c.purchase_date);
        if (!dt || isNaN(dt)) return;
        var key = dt.getFullYear() + '-' + String(dt.getMonth() + 1).padStart(2, '0');
        monthCounts[key] = (monthCounts[key] || 0) + 1;
      });

  var months = Object.keys(monthCounts).sort();
  if (!months.length) {
    var el = document.getElementById(canvasId);
    if (el) el.parentNode.innerHTML = '<p style="color:var(--c7);font-size:0.85rem;padding:8px 0">No purchase dates available.</p>';
    return;
  }

  var cum = 0;
  var cumData = months.map(function(m) { cum += monthCounts[m]; return cum; });

  safeChart(canvasId, {
    type: 'line',
    data: { labels: months, datasets: [{
      label: 'owned',
      data: cumData,
      borderColor: C.rose,
      backgroundColor: 'rgba(185,55,94,0.12)', // C.rose (#b9375e) at low alpha
      fill: true, tension: 0.3, pointRadius: 3, pointBackgroundColor: C.rose
    }]},
    options: {
      maintainAspectRatio: false,
      scales: {
        x: { ticks: { font: { family: 'Poppins', size: 10 }, color: C.maroon, maxRotation: 45 }, grid: { color: C.pale } },
        y: scaleY()
      },
      plugins: { legend: { display: false } }
    }
  });
}

// ── Pop Cubes table ───────────────────────────────────────────────────────────
function renderPopCubesTable() {
  var search = document.getElementById('pc-search').value.toLowerCase();
  var filter = popCubeSeries;

  var rows = popCubesForFilter(filter);

  if (search) rows = rows.filter(function(c) {
    return (c.name   || '').toLowerCase().indexOf(search) !== -1 ||
           (c.series || '').toLowerCase().indexOf(search) !== -1 ||
           (c.who    || '').toLowerCase().indexOf(search) !== -1;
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
    tr.innerHTML =
      '<td>' + esc(c.name) + '</td>' +
      '<td class="col-series">' + esc(c.series || '') + '</td>' +
      '<td>' + esc(c.how || '') + '</td>' +
      '<td>' + esc(_fmtWho(c.who)) + '</td>' +
      '<td>' + (c.purchase_date && c.purchase_date !== 'n/a' ? esc(c.purchase_date) : '\u2014') + '</td>';
    tbody.appendChild(tr);
  });
}
