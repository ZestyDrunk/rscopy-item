/* RSCopy item data viewer (static, no external dependencies) */
(function () {
  'use strict';

  var META = window.RS_META || {};
  var RAW_ITEMS = window.RS_ITEMS || [];
  var RAW_PREFIXES = window.RS_PREFIXES || [];

  function $(id) { return document.getElementById(id); }

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function typeName(t) {
    var m = META.types || {};
    return m[String(t)] || ('種別 ' + t);
  }

  function dropLabel(v) {
    // Show the raw DropLv value as stored (including 9999); never substitute '-'.
    return (v == null) ? '-' : String(v);
  }

  // ---------------- game text colours (RSCopy 2.4 palette) ----------------
  // LLT templates may embed <c:NAME>...</c> style tags (closed by <n>).
  // Named tags are mapped to CSS classes .gc-<name> in style.css.
  var GAME_TAG_RE = /<c:([^>]+)>|<n>/g;
  var NUM_RE = /[+-]?\d[\d,]*(?:\.\d+)?(?:[~～]\d[\d,]*(?:\.\d+)?)?[%％]?/g;

  function gameColorSpan(text, colorName) {
    var rgb = /^\s*\d+\s*,\s*\d+\s*,\s*\d+\s*$/.test(colorName);
    if (rgb) {
      return '<span style="color:rgb(' + colorName.replace(/\s+/g, '') + ')">' + esc(text) + '</span>';
    }
    var key = String(colorName || '').trim().toLowerCase().replace(/[^a-z0-9_]/g, '');
    return key ? '<span class="gc-' + key + '">' + esc(text) + '</span>' : esc(text);
  }

  function yellowNumbers(text) {
    var out = '', pos = 0, m;
    NUM_RE.lastIndex = 0;
    while ((m = NUM_RE.exec(text))) {
      if (m.index > pos) out += esc(text.slice(pos, m.index));
      out += '<span class="tc-yellow">' + esc(m[0]) + '</span>';
      pos = NUM_RE.lastIndex;
      if (!m[0].length) NUM_RE.lastIndex++;
    }
    if (pos < text.length) out += esc(text.slice(pos));
    return out;
  }

  function yellowSpan(text) {
    return text ? '<span class="tc-yellow">' + esc(text) + '</span>' : '';
  }

  function basicValueHtml(val) {
    // Values outside parentheses are yellow; inside "(攻撃速度 1.30 秒)" only numbers are yellow.
    var out = '', pos = 0, m, re = /\(([^)]*)\)/g;
    while ((m = re.exec(val))) {
      if (m.index > pos) out += yellowSpan(val.slice(pos, m.index));
      out += esc('(') + yellowNumbers(m[1]) + esc(')');
      pos = re.lastIndex;
    }
    if (pos < val.length) out += yellowSpan(val.slice(pos));
    return out;
  }

  function basicInfoLineHtml(text) {
    var idx = text.indexOf(':');
    if (idx >= 0) {
      return esc(text.slice(0, idx + 1)) + basicValueHtml(text.slice(idx + 1));
    }
    return yellowNumbers(text);
  }

  function tagTextToHtml(raw) {
    var out = '', pos = 0, color = null, m;
    GAME_TAG_RE.lastIndex = 0;
    while ((m = GAME_TAG_RE.exec(raw))) {
      var chunk = raw.slice(pos, m.index);
      if (chunk) {
        if (!color || color.toUpperCase() === 'WHITE') out += yellowNumbers(chunk);
        else out += gameColorSpan(chunk, color);
      }
      color = (m[0] === '<n>') ? null : m[1];
      pos = GAME_TAG_RE.lastIndex;
    }
    var tail = raw.slice(pos);
    if (tail) {
      if (!color || color.toUpperCase() === 'WHITE') out += yellowNumbers(tail);
      else out += gameColorSpan(tail, color);
    }
    return out;
  }

  function richTextHtml(rawOrText, sectionTitle, hasTags) {
    var text = String(rawOrText == null ? '' : rawOrText);
    var html;
    if (hasTags || /<c:[^>]+>|<n>/.test(text)) {
      html = tagTextToHtml(text);
    } else if (sectionTitle === '基本情報') {
      html = basicInfoLineHtml(text);
    } else if (sectionTitle === '要求能力値' || sectionTitle === '着用・使用可能な職業') {
      var m = /^([^:]+:)([\s\S]*)$/.exec(text);
      html = m ? (esc(m[1]) + yellowSpan(m[2])) : yellowNumbers(text);
    } else {
      html = yellowNumbers(text);
    }
    return html.replace(/\n/g, '<br>');
  }

  function nameTagHtml(raw) {
    var out = '', pos = 0, color = null, m;
    GAME_TAG_RE.lastIndex = 0;
    while ((m = GAME_TAG_RE.exec(raw))) {
      var chunk = raw.slice(pos, m.index);
      if (chunk) out += color ? gameColorSpan(chunk, color) : esc(chunk);
      color = (m[0] === '<n>') ? null : m[1];
      pos = GAME_TAG_RE.lastIndex;
    }
    var tail = raw.slice(pos);
    if (tail) out += color ? gameColorSpan(tail, color) : esc(tail);
    return out;
  }

  function nameColorClass(it) {
    return 'name-' + (it.nameColor || 'normal');
  }

  function nameHtml(it) {
    return it.coloredName ? nameTagHtml(it.coloredName) : esc(it.name);
  }

  // ---------------- gender ----------------
  // 性別は「男性専用」「女性専用」と明示されている場合だけ表示する。
  // 共用 (0x30) / 指定なし (0) は制限なしなのでバッジも行も出さない
  // （剣士専用の剣のように職業マスクだけで実質男性専用になるケースがあるため）。
  var GENDER_LABELS = {};
  var GENDER_CLASS = { male: 'g-male', female: 'g-female' };
  (META.genders || []).forEach(function (g) {
    if (g[0] === 'male' || g[0] === 'female') GENDER_LABELS[g[0]] = g[1];
  });

  function genderRestriction(g) {
    return (g === 'male' || g === 'female') ? g : '';
  }

  function genderLabel(g) {
    return GENDER_LABELS[g] || '';
  }

  function genderBadge(g) {
    var r = genderRestriction(g);
    if (!r) return '';
    return '<span class="gbadge ' + GENDER_CLASS[r] + '" title="性別: ' + esc(genderLabel(r)) + '">' + esc(genderLabel(r)) + '</span>';
  }

  function nxBadge(it) {
    return it.isNx ? '<span class="nxbadge" title="Nx版アイテム（ベースとは別レコード）">Nx</span>' : '';
  }

  function relicBadge(it) {
    return it.relic ? '<span class="relicbadge" title="BFU 遺物（要求Lv800）">遺物</span>' : '';
  }

  function nonstandardBadge(it) {
    return it.nonstandard ? '<span class="mintbadge" title="非規格装備（要求Lv1250/1500 のレベル帯とは別枠）">非規格</span>' : '';
  }

  function badgesHtml(it) {
    return relicBadge(it) + nonstandardBadge(it) + nxBadge(it);
  }

  // ---------------- base-record restriction badges (bottom of card / row / detail) ----------------
  var LIMIT_BADGE_META = {
    trade: { t: '取引不可', d: '他のプレイヤーと取引できないアイテム' },
    bank: { t: '銀行不可', d: '銀行に預けられないアイテム' },
    seiren: { t: '製錬不可', d: '製錬できないアイテム' },
    rensei: { t: '錬成不可', d: '錬成できないアイテム' },
    bunkai: { t: '分解不可', d: '分解できないアイテム' },
    expiry: { t: '有効期限有', d: '有効期限のあるアイテム' },
    bf: { t: 'BF強化不可', d: 'ブラックファイヤー装備強化ができないアイテム' },
    op: { t: 'OP強化不可', d: 'オプション強化ができないアイテム' },
    cosmo: { t: '保管箱不可', d: 'コスチューム保管ボックスに入れられないアイテム' },
    quest: { t: 'クエスト', d: 'クエスト関連物品' },
    nostack: { t: 'スタック不可', d: '消耗品のうち、重ねて所持できないアイテム（1個まで）。装備品などには表示しません' }
  };
  var LIMIT_BADGE_ORDER = ['trade', 'bank', 'seiren', 'rensei', 'bunkai', 'expiry', 'bf', 'op', 'cosmo', 'quest', 'nostack'];
  function limitBadgeHtml(k) {
    var m = LIMIT_BADGE_META[k];
    if (!m) return '';
    return '<span class="lbadge lb-' + k + '" data-limit="' + k + '">' + esc(m.t) + '</span>';
  }
  function limitBadgesHtml(it) {
    var arr = (it && it.limits) || [];
    if (!arr.length) return '';
    return arr.map(limitBadgeHtml).join('');
  }
  function limitBadgesBar(it) {
    var h = limitBadgesHtml(it);
    return h ? '<div class="limit-badges">' + h + '</div>' : '';
  }
  // Legend at the bottom of the filter card: hover shows the meaning, click filters by that badge.
  function buildLimitLegend() {
    var box = $('limitLegendItems');
    if (!box) return;
    box.innerHTML = LIMIT_BADGE_ORDER.map(function (k) {
      var m = LIMIT_BADGE_META[k];
      if (!m) return '';
      return '<button type="button" class="lbadge lb-' + k + ' legend-btn" data-limit="' + k + '" data-legend-limit="' + k + '" aria-pressed="false">' + esc(m.t) + '</button>';
    }).join('');
  }
  function syncLegendButtons() {
    Array.prototype.forEach.call(document.querySelectorAll('#limitLegendItems button[data-legend-limit]'), function (b) {
      var on = b.getAttribute('data-legend-limit') === state.limit;
      b.classList.toggle('active', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }
  function setLimitFilter(k) {
    state.limit = (state.limit === k) ? '' : k;
    syncLegendButtons();
    runFilter();
  }

  // ---------------- icon overlay badges (itemType.sad, 23 animations) ----------------
  // The badge sheet is 23 rows (RSCopy itemType.sad animation index) x 21 frames.
  // Each cell is 15x11; CSS steps(21) at 12fps plays the 21 frames (1.75s loop).
  // 0 RARE, 1 UNIQUE, 2 SUPER, 3 QUEST, 4 DX, 5..14 EXTRA_10..1,
  // 15 SPECIAL, 16 ABSOLUTE, 17 UNLIMITED, 18 SET, 19 ULTIMATE,
  // 20 N (Nx/非規格), 21 P (costume P/Plus), 22 NT (unused in 2.4)
  var ICON_BADGE_CELL_W = 15, ICON_BADGE_CELL_H = 11, ICON_BADGE_FRAMES = 21, ICON_BADGE_ROWS = 23;
  var EXTRA_BADGE_NAMES = ['Rank10', 'Rank9', 'Rank8', 'Rank7', 'Rank6', 'Rank5', 'Rank4', 'Rank3', 'Rank2', 'Rank1', '特等', '最上', '至高'];
  var ICON_BADGE_META = {
    0: { w: 9, h: 9, t: 'レア', d: 'レア／リトルグッド扱いの装備' },
    1: { w: 9, h: 9, t: 'ユニーク', d: '+794 オプション（ユニークオプション）を持つ装備' },
    2: { w: 9, h: 9, t: 'スーパーユニーク', d: 'スーパーユニーク／特殊なコスチューム' },
    3: { w: 9, h: 9, t: 'クエスト', d: 'クエスト・ドロップ関連のアイテム' },
    4: { w: 15, h: 9, t: 'DX', d: 'DX 系アイテム' },
    18: { w: 9, h: 9, t: 'セット', d: 'セット装備' },
    19: { w: 15, h: 9, t: 'ULTIMATE', d: 'アルティメット系アイテム' },
    20: { w: 13, h: 11, t: 'N（Nx・非規格）', d: 'Nx 版アイテムまたは非規格装備' },
    21: { w: 9, h: 9, t: 'P（コスチューム）', d: 'P／Plus・プラチナ系コスチューム' },
    22: { w: 15, h: 10, t: 'NT', d: '現在のデータでは使用されていないバッジ' }
  };
  for (var eb = 0; eb < EXTRA_BADGE_NAMES.length; eb++) {
    ICON_BADGE_META[5 + eb] = {
      w: 13, h: 11,
      t: 'エクストラ ' + EXTRA_BADGE_NAMES[eb],
      d: 'エクストラグレード「' + EXTRA_BADGE_NAMES[eb] + '」の装備'
    };
  }

  function iconBadgeHtml(pos, idx, scale) {
    var m = ICON_BADGE_META[idx];
    if (!m) return '';
    var style = 'width:' + (m.w * scale) + 'px;height:' + (m.h * scale) + 'px;' +
      'background-size:' + (ICON_BADGE_FRAMES * ICON_BADGE_CELL_W * scale) + 'px ' + (ICON_BADGE_ROWS * ICON_BADGE_CELL_H * scale) + 'px;' +
      'background-position-y:' + (-idx * ICON_BADGE_CELL_H * scale) + 'px';
    if (pos === 'br') style += ';right:' + scale + 'px;bottom:' + scale + 'px';
    return '<span class="icon-badge badge-' + pos + '" style="' + style + '" data-badge="' + idx + '" role="img" aria-label="' + esc(m.t) + '：' + esc(m.d || '') + '"></span>';
  }

  // ---------------- badge detail tooltip (hover) ----------------
  var badgeTipEl = null;
  function ensureBadgeTip() {
    if (badgeTipEl) return badgeTipEl;
    badgeTipEl = document.createElement('div');
    badgeTipEl.id = 'badgeTip';
    badgeTipEl.className = 'badge-tip';
    badgeTipEl.setAttribute('role', 'tooltip');
    badgeTipEl.hidden = true;
    document.body.appendChild(badgeTipEl);
    return badgeTipEl;
  }

  function showBadgeTip(badge) {
    var tip = ensureBadgeTip();
    if (badge.classList && badge.classList.contains('lbadge')) {
      var lk = badge.getAttribute('data-limit');
      var lm = LIMIT_BADGE_META[lk];
      if (!lm) return;
      tip.innerHTML = '<div class="badge-tip-head"><span class="lbadge lb-' + lk + '">' + esc(lm.t) + '</span></div>' +
        (lm.d ? '<div class="badge-tip-desc">' + esc(lm.d) + '</div>' : '');
    } else {
      var idx = parseInt(badge.getAttribute('data-badge'), 10);
      var m = ICON_BADGE_META[idx];
      if (!m) return;
      var s = 2;
      var iconStyle = 'width:' + (m.w * s) + 'px;height:' + (m.h * s) + 'px;' +
        'background-size:' + (ICON_BADGE_FRAMES * ICON_BADGE_CELL_W * s) + 'px ' + (ICON_BADGE_ROWS * ICON_BADGE_CELL_H * s) + 'px;' +
        'background-position:0 ' + (-idx * ICON_BADGE_CELL_H * s) + 'px';
      tip.innerHTML = '<div class="badge-tip-head"><span class="badge-tip-icon" style="' + iconStyle + '"></span>' +
        '<span class="badge-tip-name">' + esc(m.t) + '</span></div>' +
        (m.d ? '<div class="badge-tip-desc">' + esc(m.d) + '</div>' : '');
    }
    tip.hidden = false;
    var r = badge.getBoundingClientRect();
    var tw = tip.offsetWidth, th = tip.offsetHeight;
    var left = r.left + r.width / 2 - tw / 2;
    left = Math.max(8, Math.min(left, window.innerWidth - tw - 8));
    var top = r.top - th - 8;
    if (top < 8) top = r.bottom + 8;
    if (top + th > window.innerHeight - 8) top = Math.max(8, window.innerHeight - th - 8);
    tip.style.left = Math.round(left) + 'px';
    tip.style.top = Math.round(top) + 'px';
  }

  function hideBadgeTip() {
    if (badgeTipEl) badgeTipEl.hidden = true;
  }

  function bindBadgeTipEvents() {
    var sel = '.icon-badge, .lbadge[data-limit]';
    document.addEventListener('mouseover', function (e) {
      var b = e.target && e.target.closest ? e.target.closest(sel) : null;
      if (b) showBadgeTip(b);
    });
    document.addEventListener('mouseout', function (e) {
      var b = e.target && e.target.closest ? e.target.closest(sel) : null;
      if (b && !(e.relatedTarget && b.contains(e.relatedTarget))) hideBadgeTip();
    });
    window.addEventListener('scroll', hideBadgeTip, true);
    window.addEventListener('resize', hideBadgeTip);
  }

  // ---------------- item icons (sprite sheet from iconItem.smi) ----------------
  function iconHtml(shape, scale, it) {
    scale = scale || 1;
    var ic = META.icons;
    var px = 34 * scale;
    var icon;
    if (!ic || shape == null || shape < 0 || shape >= ic.count) {
      icon = '<span class="item-icon item-icon-empty" style="width:' + px + 'px;height:' + px + 'px" aria-hidden="true"></span>';
    } else {
      var s = ic.size, col = shape % ic.cols, row = Math.floor(shape / ic.cols);
      var cell = s * scale;
      var style;
      if (ic.tile && ic.url && ic.url.indexOf('{x}') !== -1) {
        // Icons are stored in small tile PNGs; only the tiles used by visible
        // icons are decoded (a single full-sheet PNG was ~135ms on every load).
        var tc = Math.floor(col / ic.tile), tr = Math.floor(row / ic.tile);
        var lc = col % ic.tile, lr = row % ic.tile;
        var tw = Math.min(ic.tile, ic.cols - tc * ic.tile) * cell;
        var th = Math.min(ic.tile, ic.rows - tr * ic.tile) * cell;
        style = 'width:' + cell + 'px;height:' + cell + 'px;' +
          'background-image:url(' + ic.url.replace('{x}', tc).replace('{y}', tr) + ');' +
          'background-size:' + tw + 'px ' + th + 'px;' +
          'background-position:' + (-lc * cell) + 'px ' + (-lr * cell) + 'px';
      } else {
        style = 'width:' + cell + 'px;height:' + cell + 'px;' +
          'background-image:url(' + ic.url + ');' +
          'background-size:' + (ic.cols * cell) + 'px ' + (ic.rows * cell) + 'px;' +
          'background-position:' + (-col * cell) + 'px ' + (-row * cell) + 'px';
      }
      icon = '<span class="item-icon" style="' + style + '" aria-hidden="true"></span>';
    }
    var badges = '';
    if (it && it.iconBadges) {
      if (it.iconBadges.tl != null) badges += iconBadgeHtml('tl', it.iconBadges.tl, scale);
      if (it.iconBadges.br != null) badges += iconBadgeHtml('br', it.iconBadges.br, scale);
    }
    return '<span class="icon-wrap' + (scale > 1 ? ' icon-wrap-2' : '') + '" style="width:' + px + 'px;height:' + px + 'px">' + icon + badges + '</span>';
  }

  // ---------------- badge animation: only for badges near the viewport ----------------
  // Animating background-position-x repaints on the main thread every frame.
  // With hundreds of badges per page that keeps the browser busy even for rows
  // far outside the viewport, so `.badge-anim` is toggled via IntersectionObserver.
  var badgeObserver = null;
  var badgeTargets = [];
  function ensureBadgeObserver() {
    if (badgeObserver || typeof IntersectionObserver === 'undefined') return badgeObserver;
    badgeObserver = new IntersectionObserver(function (entries) {
      for (var i = 0; i < entries.length; i++) {
        var en = entries[i];
        en.target.classList.toggle('badge-anim', en.isIntersecting);
      }
    }, { rootMargin: '120px 0px 120px 0px' });
    return badgeObserver;
  }
  // Observe newly inserted badges and release ones that left the DOM.
  function syncBadges() {
    var badges = document.querySelectorAll('.icon-badge');
    if (!ensureBadgeObserver()) {
      for (var i = 0; i < badges.length; i++) badges[i].classList.add('badge-anim');
      return;
    }
    var keep = [];
    for (var k = 0; k < badgeTargets.length; k++) {
      var old = badgeTargets[k];
      if (old.isConnected) keep.push(old);
      else badgeObserver.unobserve(old);
    }
    for (var j = 0; j < badges.length; j++) {
      var b = badges[j];
      if (b.__badgeObserved) continue;
      b.__badgeObserved = true;
      b.classList.remove('badge-anim');
      badgeObserver.observe(b);
      keep.push(b);
    }
    badgeTargets = keep;
  }

  // ---------------- state ----------------
  var state = {
    items: [], byId: {}, filtered: [],
    page: 1, pageSize: 50, view: 'list', tab: 'item',
    sort: { key: 'id', asc: true },
    quick: '', limit: '', hreq: null, umu: false, modalId: null, compare: null, bfuCompare: null, filterDesc: []
  };
  var opsState = { all: [], filtered: [], page: 1, pageSize: 50, view: 'table' };
  var suppressSync = false;

  // ---------------- URL state (shareable filters / view / item) ----------------
  function readUrlParams() {
    var out = {};
    function parse(str) {
      str = String(str || '').replace(/^[?#]/, '');
      if (!str) return;
      str.split('&').forEach(function (kv) {
        if (!kv) return;
        var i = kv.indexOf('=');
        var k = i === -1 ? kv : kv.slice(0, i);
        var v = i === -1 ? '' : kv.slice(i + 1);
        try {
          k = decodeURIComponent(k.replace(/\+/g, ' '));
          v = decodeURIComponent(v.replace(/\+/g, ' '));
        } catch (e) { return; }
        if (k) out[k] = v;
      });
    }
    parse(location.search);
    parse(location.hash);
    return out;
  }

  function currentUrlParams() {
    var parts = [];
    function add(k, v) { if (v !== '' && v != null) parts.push(encodeURIComponent(k) + '=' + encodeURIComponent(String(v))); }
    var qFull = $('qFull').value.trim();
    if (qFull) add('q', qFull);
    if ($('qType').value !== '') add('type', $('qType').value);
    if ($('qJob').value !== '') {
      add('job', $('qJob').value);
      if ($('qJobAll').checked) add('jobAll', '1');
    }
    if ($('qGender').value !== '') add('gender', $('qGender').value);
    var reqRaw = $('qReq').value.trim();
    var req = reqRaw === '' ? NaN : parseInt(reqRaw, 10);
    if (!isNaN(req)) {
      add('req', req);
      if ($('qReqMin').checked) add('reqMin', '1');
    }
    var dropRaw = $('qDrop').value.trim();
    var drop = dropRaw === '' ? NaN : parseInt(dropRaw, 10);
    if (!isNaN(drop)) add('drop', drop);
    if ($('qExcludeQuest').checked) add('xq', '1');
    if (state.limit) add('lim', state.limit);
    if (state.quick) add('quick', state.quick);
    if (state.quick === 'hikikaku' && state.hreq != null) add('hreq', state.hreq);
    if (state.quick === 'lv775' && state.umu) add('umu', '1');
    if (state.view !== 'list') add('view', state.view);
    if (state.sort.key !== 'id' || !state.sort.asc) {
      add('sort', state.sort.key);
      if (!state.sort.asc) add('order', 'desc');
    }
    if (state.page > 1) add('p', state.page);
    if (state.pageSize !== 50) add('ps', state.pageSize);
    if (state.tab === 'ops') {
      add('tab', 'ops');
      var oq = $('opsSearch').value.trim();
      if (oq) add('oq', oq);
      if (opsState.view !== 'table') add('ov', opsState.view);
      if (opsState.page > 1) add('op', opsState.page);
    }
    if (state.bfuCompare != null) add('bfu', state.bfuCompare);
    else if (state.compare) add('cmp', state.compare.baseId + '-' + state.compare.nxId);
    else if (state.modalId != null) add('item', state.modalId);
    return parts.join('&');
  }

  function writeUrlState() {
    if (suppressSync) return;
    var qs = currentUrlParams();
    var query = qs ? '?' + qs : '';
    // Prefer a query string for clean share URLs. Some file:// environments reject
    // history.replaceState with a query, so fall back to the hash fragment there.
    try {
      if (location.search !== query || location.hash) {
        history.replaceState(null, '', location.pathname + query);
      }
      return;
    } catch (e) { /* try hash fallback */ }
    try {
      var hash = qs ? '#' + qs : '';
      if (location.hash !== hash || location.search) {
        history.replaceState(null, '', location.pathname + hash);
      }
    } catch (e2) {
      if (qs && location.hash !== '#' + qs) location.hash = qs;
    }
  }

  function selectHasOption(sel, val) {
    for (var i = 0; i < sel.options.length; i++) {
      if (sel.options[i].value === val) return true;
    }
    return false;
  }

  function applyUrlState() {
    var p = readUrlParams();
    showTab(p.tab === 'ops' ? 'ops' : 'item', true);

    if (p.q != null) $('qFull').value = p.q;
    if (p.type != null && selectHasOption($('qType'), p.type)) $('qType').value = p.type;
    if (p.job != null && /^\d+$/.test(p.job)) {
      var ji = parseInt(p.job, 10);
      if (ji >= 0 && ji < (META.jobs || []).length) {
        $('qJob').value = String(ji);
        $('qJobAll').checked = p.jobAll === '1';
      }
    }
    if (p.gender != null && (META.genders || []).some(function (g) { return g[0] === p.gender; })) {
      $('qGender').value = p.gender;
    }
    if (p.req != null && /^\d+$/.test(p.req)) {
      $('qReq').value = String(parseInt(p.req, 10));
      $('qReqMin').checked = p.reqMin === '1';
    }
    if (p.drop != null && /^\d+$/.test(p.drop)) $('qDrop').value = String(parseInt(p.drop, 10));
    $('qExcludeQuest').checked = p.xq === '1';
    state.limit = (p.lim && LIMIT_BADGE_META[p.lim]) ? p.lim : '';
    syncLegendButtons();
    state.quick = '';
    if (p.quick && (META.quickFilters || []).some(function (f) { return f.id === p.quick; })) state.quick = p.quick;
    state.hreq = null;
    if (state.quick === 'hikikaku') {
      if (p.hreq != null && /^\d+$/.test(p.hreq)) state.hreq = parseInt(p.hreq, 10);
      else if (p.req != null && /^\d+$/.test(p.req) && p.reqMin !== '1') {
        // 旧共有URL（?quick=hikikaku&req=1250）は非規格の要求Lv条件として扱い、入力欄には入れない
        state.hreq = parseInt(p.req, 10);
        $('qReq').value = '';
        $('qReqMin').checked = false;
      }
    }
    state.umu = false;
    if (state.quick === 'lv775') {
      if (p.umu === '1') state.umu = true;
      else if (p.drop === '775') {
        // 旧共有URL（?quick=lv775&drop=775）は775UMU条件として扱い、DropLv欄には入れない
        state.umu = true;
        $('qDrop').value = '';
      }
    }
    syncQuickButtons();

    state.view = p.view === 'card' ? 'card' : 'list';
    applyViewUi(state.view);

    state.sort.key = 'id';
    state.sort.asc = true;
    if (p.sort && ['id', 'name', 'type', 'req', 'drop'].indexOf(p.sort) !== -1) {
      state.sort.key = p.sort;
      state.sort.asc = p.order !== 'desc';
    }
    if (p.ps != null && selectHasOption($('pageSize'), p.ps)) $('pageSize').value = p.ps;

    $('opsSearch').value = (p.oq != null ? p.oq : '');
    opsState.view = p.ov === 'name' ? 'name' : 'table';
    applyOpsViewUi(opsState.view);

    var page = /^\d+$/.test(p.p || '') ? parseInt(p.p, 10) : 1;
    var opsPage = /^\d+$/.test(p.op || '') ? parseInt(p.op, 10) : 1;
    var item = /^\d+$/.test(p.item || '') ? parseInt(p.item, 10) : null;
    var bfu = /^\d+$/.test(p.bfu || '') ? parseInt(p.bfu, 10) : null;
    var cmp = null;
    if (p.cmp && /^\d+-\d+$/.test(p.cmp)) {
      var ab = p.cmp.split('-');
      cmp = [parseInt(ab[0], 10), parseInt(ab[1], 10)];
    }
    return { page: page, opsPage: opsPage, item: item, cmp: cmp, bfu: bfu };
  }

  // ---------------- init ----------------
  function init() {
    // header
    if (META.title) document.title = META.title;
    $('siteTitle').textContent = META.title || 'RSCopy アイテムデータ';
    $('versionBadge').textContent = META.display_version || 'version -';
    $('generatedAt').textContent = META.generated_at ? ('生成日時: ' + META.generated_at) : '';
    var c = META.counts || {};
    $('headerCounts').innerHTML =
      '<div class="pill"><b>' + (c.items || 0) + '</b>アイテム</div>' +
      '<div class="pill"><b>' + (c.prefixes || 0) + '</b>オプション</div>' +
      '<div class="pill"><b>' + ((META.jobs || []).length) + '</b>職業</div>';

    // footer
    var src = META.source || {};
    var lines = [];
    lines.push('対象: ' + (META.display_version || 'RSCopy') + (META.patch_date ? '（Patch ' + META.patch + ' / ' + META.patch_date + '）' : ''));
    if (src.item_utf8_dat) lines.push('item_utf8.dat: ' + src.item_utf8_dat.size.toLocaleString() + ' bytes, sha256 ' + String(src.item_utf8_dat.sha256 || '').slice(0, 16) + '…');
    if (src.japanese_llt) lines.push('japanese.llt: ' + src.japanese_llt.size.toLocaleString() + ' bytes');
    if (src.catalog_json) lines.push('catalog.json: ' + src.catalog_json.size.toLocaleString() + ' bytes');
    $('footerInfo').textContent = lines.join(' ／ ');

    // tabs
    Array.prototype.forEach.call(document.querySelectorAll('.main-tab-btn'), function (btn) {
      btn.addEventListener('click', function () { showTab(btn.getAttribute('data-tab')); });
    });

    // item data
    state.items = RAW_ITEMS.map(function (raw) {
      var tn = typeName(raw.type);
      var g = raw.gender || 'shared';
      var textParts = [raw.name || '', tn];
      if (genderRestriction(g)) textParts.push(genderLabel(g));
      (raw.sections || []).forEach(function (sec) {
        textParts.push(sec[0]);
        (sec[1] || []).forEach(function (l) { textParts.push(l); });
      });
      (raw.limits || []).forEach(function (k) {
        var lm = LIMIT_BADGE_META[k];
        if (lm) textParts.push(lm.t + ' ' + lm.d);
      });
      return {
        id: raw.id, name: raw.name || '', type: raw.type, req: raw.req || 0, drop: raw.drop || 0,
        dropCoef: raw.dropCoef || 0, costumeId: (raw.costumeId == null ? null : raw.costumeId),
        jobMask: raw.jobMask >>> 0, sections: raw.sections || [], basicGroups: raw.basicGroups || [0, 0, 0],
        gender: g, icon: (raw.shape == null ? -1 : raw.shape),
        nxBase: (raw.nxBase == null ? null : raw.nxBase), nxIds: raw.nxIds || [],
        isNx: raw.nxBase != null || String(raw.name || '').indexOf('[Nx]') !== -1,
        relic: !!raw.relic,
        nonstandard: !!raw.nonstandard,
        limits: raw.limits || [],
        iconBadges: raw.iconBadges || null,
        bfuVariants: (raw.bfuVariants && raw.bfuVariants.length ? raw.bfuVariants : null),
        nameColor: raw.nameColor || 'normal',
        coloredName: raw.coloredName || null,
        colored: raw.colored || null,
        q: raw.q || [],
        _type: tn,
        _search: textParts.join(' ').toLowerCase(),
        _nameLc: String(raw.name || '').toLowerCase()
      };
    });
    state.byId = {};
    state.items.forEach(function (it) { state.byId[it.id] = it; });

    opsState.all = RAW_PREFIXES.map(function (p) {
      return {
        id: p.id, name: p.name || '', effect: p.effect || '', type: p.type,
        typeText: (p.typeText == null ? null : p.typeText), typeRef: p.typeRef || null,
        code: p.code, price: p.price || 0, dropLv: (p.dropLv == null ? null : p.dropLv),
        _search: ([p.id, p.name || '', p.effect || '', p.code, p.type].join(' ')).toLowerCase()
      };
    });

    buildTypeSelect();
    buildJobSelect();
    buildGenderSelect();
    buildQuickButtons();
    buildLimitLegend();
    bindItemEvents();
    bindOpsEvents();
    bindModalEvents();
    bindBadgeTipEvents();

    suppressSync = true;
    var initState = applyUrlState();
    state.pageSize = parseInt($('pageSize').value, 10) || 50;
    runFilter();
    if (initState.page > 1) { state.page = initState.page; render(); }
    runOpsFilter();
    if (initState.opsPage > 1) { opsState.page = initState.opsPage; renderOps(); }
    suppressSync = false;
    writeUrlState();
    if (initState.bfu != null) openBfuCompare(initState.bfu);
    else if (initState.cmp) openCompare(initState.cmp[0], initState.cmp[1]);
    else if (initState.item != null) openItemModal(initState.item);
    writeUrlState();
  }

  function showTab(name, skipSync) {
    state.tab = name === 'ops' ? 'ops' : 'item';
    Array.prototype.forEach.call(document.querySelectorAll('.main-tab-btn'), function (b) {
      b.classList.toggle('active', b.getAttribute('data-tab') === name);
    });
    Array.prototype.forEach.call(document.querySelectorAll('.tab-panel'), function (p) {
      p.classList.toggle('active', p.id === 'tab-' + name);
    });
    if (!skipSync) writeUrlState();
  }

  // ---------------- selects ----------------
  function buildTypeSelect() {
    var sel = $('qType');
    var html = '<option value="">(すべて)</option>';
    (META.typeGroups || []).forEach(function (g) {
      html += '<optgroup label="' + esc(g.label) + '">';
      g.types.forEach(function (t) {
        html += '<option value="' + t + '">' + esc(typeName(t)) + '</option>';
      });
      html += '</optgroup>';
    });
    sel.innerHTML = html;
  }

  function buildJobSelect() {
    var sel = $('qJob');
    var html = '<option value="">(すべて)</option>';
    (META.jobs || []).forEach(function (name, i) {
      html += '<option value="' + i + '">' + esc(name) + '</option>';
    });
    sel.innerHTML = html;
  }

  function buildGenderSelect() {
    var sel = $('qGender');
    var html = '<option value="">(すべて)</option>';
    (META.genders || []).forEach(function (g) {
      html += '<option value="' + esc(g[0]) + '">' + esc(g[1]) + '</option>';
    });
    sel.innerHTML = html;
  }

  function buildQuickButtons() {
    var wrap = $('quickButtons');
    var note = $('quickNote');
    var defs = META.quickFilters || [];
    if (!defs.length) {
      wrap.innerHTML = '';
      if (note) note.hidden = false;
      return;
    }
    if (note) note.hidden = true;
    wrap.innerHTML = defs.map(function (f) {
      return '<button type="button" data-quick="' + esc(f.id) + '"' +
        (f.title ? ' title="' + esc(f.title) + '"' : '') + '>' + esc(f.label) + '</button>';
    }).join('');
  }

  function syncQuickButtons() {
    Array.prototype.forEach.call(document.querySelectorAll('#quickButtons button'), function (b) {
      b.classList.toggle('active', b.getAttribute('data-quick') === state.quick);
    });
  }

  function setQuickFilter(id) {
    state.quick = (state.quick === id) ? '' : id;
    if (state.quick !== 'hikikaku') state.hreq = null;
    if (state.quick !== 'lv775') state.umu = false;
    syncQuickButtons();
    runFilter();
  }

  // ---------------- item events ----------------
  function bindItemEvents() {
    var t;
    $('qFull').addEventListener('input', function () { clearTimeout(t); t = setTimeout(runFilter, 120); });
    ['qType', 'qJob', 'qJobAll', 'qGender', 'qReq', 'qReqMin', 'qDrop', 'qExcludeQuest', 'pageSize'].forEach(function (id) {
      $(id).addEventListener('change', runFilter);
      if (id === 'qReq' || id === 'qDrop') $(id).addEventListener('input', function () { clearTimeout(t); t = setTimeout(runFilter, 200); });
    });
    $('btnList').addEventListener('click', function () { setView('list'); });
    $('btnCard').addEventListener('click', function () { setView('card'); });
    $('btnReset').addEventListener('click', resetFilters);
    // URLコピー・名称のみコピーは HTML 側で一時非表示（コメントアウト）中。再有効化時も安全に動くよう null チェック付き。
    if ($('btnCopyNames')) $('btnCopyNames').addEventListener('click', function () { copyNames('btnCopyNames'); });
    if ($('btnCopyUrl')) $('btnCopyUrl').addEventListener('click', function () {
      writeUrlState();
      copyText(location.href, $('btnCopyUrl'), 'コピー完了!');
    });

    $('quickButtons').addEventListener('click', function (e) {
      var b = e.target.closest('button[data-quick]');
      if (b) setQuickFilter(b.getAttribute('data-quick'));
    });

    // Clicking a restriction badge in the legend filters to items with that badge (toggle).
    $('limitLegendItems').addEventListener('click', function (e) {
      var b = e.target && e.target.closest ? e.target.closest('button[data-legend-limit]') : null;
      if (b) setLimitFilter(b.getAttribute('data-legend-limit'));
    });

    // Clickable req-level links in the quick hint (非規格 + 要求Lv 1250/1500/1750)
    $('quickHint').addEventListener('click', function (e) {
      var b = e.target && e.target.closest ? e.target.closest('button[data-req]') : null;
      if (!b) return;
      var lv = parseInt(b.getAttribute('data-req'), 10);
      if (state.quick === 'lv775') state.umu = !state.umu;
      else state.hreq = (state.hreq === lv) ? null : lv;
      runFilter();
    });

    Array.prototype.forEach.call(document.querySelectorAll('#listView th.sortable'), function (th) {
      th.addEventListener('click', function () { doSort(th.getAttribute('data-sort')); });
    });

    $('tableBody').addEventListener('click', function (e) {
      var tr = e.target.closest('tr.item-row');
      if (!tr) return;
      tr.classList.toggle('open');
      var detail = tr.nextElementSibling;
      if (!detail || !detail.classList.contains('detail-row')) return;
      if (detail.classList.toggle('open')) {
        var box = detail.querySelector('.detail-box');
        if (box && !box.firstChild) {
          // Build the detail lazily on first open; generating detailHtml for
          // every collapsed row up front made large pages slow to render.
          var it = state.byId[parseInt(tr.getAttribute('data-id'), 10)];
          if (it) box.innerHTML = detailHtml(it);
          syncBadges();
        }
      }
    });
  }

  function clearManualFields() {
    $('qFull').value = '';
    $('qType').value = '';
    $('qJob').value = '';
    $('qJobAll').checked = false;
    $('qGender').value = '';
    $('qReq').value = '';
    $('qReqMin').checked = false;
    $('qDrop').value = '';
    $('qExcludeQuest').checked = false;
    state.limit = '';
    syncLegendButtons();
  }

  function resetFilters() {
    clearManualFields();
    state.quick = '';
    state.hreq = null;
    state.umu = false;
    syncQuickButtons();
    runFilter();
  }

  function clearManualFilters() {
    clearManualFields();
    runFilter();
  }

  function clearQuickFilter() {
    state.quick = '';
    state.hreq = null;
    state.umu = false;
    syncQuickButtons();
    runFilter();
  }

  function applyViewUi(mode) {
    $('btnList').classList.toggle('active', mode === 'list');
    $('btnCard').classList.toggle('active', mode === 'card');
    $('listView').style.display = mode === 'list' ? '' : 'none';
    $('cardView').style.display = mode === 'card' ? 'grid' : 'none';
  }

  function setView(mode) {
    state.view = mode;
    applyViewUi(mode);
    render();
    writeUrlState();
  }

  // ---------------- filtering / sorting ----------------
  function runFilter() {
    var qFull = $('qFull').value.trim().toLowerCase();
    var qType = $('qType').value;
    var qJob = $('qJob').value;
    var qGender = $('qGender').value;
    var qReqRaw = $('qReq').value.trim();
    var qReq = qReqRaw === '' ? null : parseInt(qReqRaw, 10);
    var qReqMin = $('qReqMin').checked;
    var qDropRaw = $('qDrop').value.trim();
    var qDrop = qDropRaw === '' ? null : parseInt(qDropRaw, 10);
    var quick = state.quick;
    var hreq = (quick === 'hikikaku') ? state.hreq : null;
    var umu = (quick === 'lv775') ? !!state.umu : false;
    var limit = state.limit;
    var qJobAll = $('qJobAll').checked;
    var qExcludeQuest = $('qExcludeQuest').checked;
    var ALL_JOBS = 0x3FFFFFF;
    state.pageSize = parseInt($('pageSize').value, 10) || 50;

    state.filtered = state.items.filter(function (it) {
      if (qFull && it._search.indexOf(qFull) === -1) return false;
      if (qType !== '' && String(it.type) !== qType) return false;
      if (qGender !== '' && it.gender !== qGender) return false;
      if (qJob !== '') {
        var j = parseInt(qJob, 10);
        var m = it.jobMask;
        // mask 0 = 制限なし扱い, それ以外はビットで判定
        var allJobs = (m === 0) || ((m & ALL_JOBS) === ALL_JOBS);
        if (!allJobs && ((m >>> j) & 1) === 0) return false;
        // 職業を選んだときは、既定では「全職業」のアイテムを除外して
        // その職業が条件に含まれる（制限付きの）アイテムだけを表示する
        if (!qJobAll && allJobs) return false;
      }
      if (qReq !== null && !isNaN(qReq)) {
        if (qReqMin ? it.req < qReq : it.req !== qReq) return false;
      }
      if (qDrop !== null && !isNaN(qDrop) && it.drop !== qDrop) return false;
      if (qExcludeQuest && it.limits && it.limits.indexOf('quest') !== -1) return false;
      if (limit && (!it.limits || it.limits.indexOf(limit) === -1)) return false;
      if (quick) {
        if (!it.q.length || it.q.indexOf(quick) === -1) return false;
      }
      if (hreq != null && it.req !== hreq) return false;
      if (umu && it.drop !== 775) return false;
      return true;
    });
    // 適用中の絞り込みを stats バーに表示するための説明
    var desc = [];
    if (qFull) desc.push('キーワード=' + $('qFull').value.trim());
    if (qType !== '') desc.push('種別=' + typeName(parseInt(qType, 10)));
    if (qJob !== '') desc.push('職業=' + ((META.jobs || [])[parseInt(qJob, 10)] || qJob) + (qJobAll ? '（全職業含む）' : '（全職業を除く）'));
    if (qGender !== '') desc.push('性別=' + genderLabel(qGender));
    if (qReq !== null && !isNaN(qReq)) desc.push('要求Lv' + (qReqMin ? '≥' : '=') + qReq);
    if (qDrop !== null && !isNaN(qDrop)) desc.push('DropLv=' + qDrop);
    if (qExcludeQuest) desc.push('クエスト関連を除く');
    if (limit) desc.push('制限=' + (LIMIT_BADGE_META[limit] ? LIMIT_BADGE_META[limit].t : limit));
    if (hreq != null) desc.push('要求Lv=' + hreq);
    if (umu) desc.push('DropLv=775');
    if (quick) {
      var qf = (META.quickFilters || []).filter(function (f) { return f.id === quick; })[0];
      desc.push('クイック=' + (qf ? qf.label : quick));
    }
    state.filterDesc = desc;
    state.page = 1;
    sortItems();
    render();
    writeUrlState();
  }

  function doSort(key) {
    if (state.sort.key === key) state.sort.asc = !state.sort.asc;
    else { state.sort.key = key; state.sort.asc = true; }
    sortItems();
    state.page = 1;
    render();
    writeUrlState();
  }

  function sortItems() {
    var key = state.sort.key, dir = state.sort.asc ? 1 : -1;
    state.filtered.sort(function (a, b) {
      var va, vb;
      if (key === 'name') { va = a._nameLc; vb = b._nameLc; return va < vb ? -dir : (va > vb ? dir : a.id - b.id); }
      if (key === 'type') { va = a._type; vb = b._type; return va < vb ? -dir : (va > vb ? dir : a.id - b.id); }
      va = a[key]; vb = b[key];
      if (va === vb) return a.id - b.id;
      return (va < vb ? -1 : 1) * dir;
    });
    Array.prototype.forEach.call(document.querySelectorAll('#listView th.sortable'), function (th) {
      th.querySelector('.arrow').textContent = th.getAttribute('data-sort') === key ? (state.sort.asc ? '▲' : '▼') : '';
    });
  }

  // ---------------- Nx (base <-> Nx versions) ----------------
  function lcsDiff(a, b) {
    var n = a.length, m = b.length, i, j;
    var dp = [];
    for (i = 0; i <= n; i++) { dp.push(new Array(m + 1)); for (j = 0; j <= m; j++) dp[i][j] = 0; }
    for (i = n - 1; i >= 0; i--) {
      for (j = m - 1; j >= 0; j--) {
        dp[i][j] = (a[i] === b[j]) ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
      }
    }
    var out = [];
    i = 0; j = 0;
    while (i < n && j < m) {
      if (a[i] === b[j]) { out.push({ t: '=', v: a[i] }); i++; j++; }
      else if (dp[i + 1][j] >= dp[i][j + 1]) { out.push({ t: '-', v: a[i] }); i++; }
      else { out.push({ t: '+', v: b[j] }); j++; }
    }
    while (i < n) { out.push({ t: '-', v: a[i] }); i++; }
    while (j < m) { out.push({ t: '+', v: b[j] }); j++; }
    return out;
  }

  function nxDiffHtml(it) {
    var b = state.byId[it.nxBase];
    if (!b) return '';
    var rows = [];
    // 要求Lv は「要求能力値」セクションの「レベル」行として差分に出る
    if ((it.drop || 0) !== (b.drop || 0)) {
      rows.push('<li class="nx-fld"><span class="nx-fname">DropLv</span> <span class="nx-del-t">' + dropLabel(b.drop) + '</span> → <span class="nx-add-t">' + dropLabel(it.drop) + '</span></li>');
    }
    if ((it.dropCoef || 0) !== (b.dropCoef || 0)) {
      rows.push('<li class="nx-fld"><span class="nx-fname">ドロップ係数</span> <span class="nx-del-t">' + (b.dropCoef || 0) + '</span> → <span class="nx-add-t">' + (it.dropCoef || 0) + '</span></li>');
    }
    var bm = {}, nm = {}, titles = [];
    (b.sections || []).forEach(function (s) { bm[s[0]] = s[1] || []; if (titles.indexOf(s[0]) === -1) titles.push(s[0]); });
    (it.sections || []).forEach(function (s) { nm[s[0]] = s[1] || []; if (titles.indexOf(s[0]) === -1) titles.push(s[0]); });
    titles.forEach(function (t) {
      var bl = bm[t] || [], nl = nm[t] || [];
      if (bl.join('\n') === nl.join('\n')) return;
      var d = lcsDiff(bl, nl).filter(function (x) { return x.t !== '='; });
      if (!d.length) return;
      rows.push('<li class="nx-sec">' + esc(t) + '</li>');
      d.forEach(function (x) {
        rows.push('<li class="' + (x.t === '-' ? 'nx-del' : 'nx-add') + '">' + (x.t === '-' ? '− ' : '＋ ') + esc(x.v) + '</li>');
      });
    });
    if (!rows.length) return '<div class="nx-diff"><div class="nx-diff-title">ベースとの差分</div><div class="muted">差分はありません。</div></div>';
    return '<div class="nx-diff"><div class="nx-diff-title">ベースとの差分</div><ul class="nx-diff-list">' + rows.join('') + '</ul></div>';
  }

  function nxBoxHtml(it, withDiff) {
    var parts = [];
    var actions = [];
    if (it.nxBase != null && state.byId[it.nxBase]) {
      var b = state.byId[it.nxBase];
      parts.push('<div class="nx-line"><span class="nx-label">ベース:</span> <a href="#" class="item-link ' + nameColorClass(b) + '" data-item="' + b.id + '" data-nx="' + it.id + '">' + nameHtml(b) + '</a> <span class="muted">ID ' + b.id + '</span></div>');
      actions.push('<button type="button" class="btn-compare" data-cmp-base="' + b.id + '" data-cmp-nx="' + it.id + '">ベースと並べて比較</button>');
    }
    var nxIds = it.nxIds || [];
    if (nxIds.length) {
      var links = nxIds.map(function (id) {
        var n = state.byId[id];
        return n ? '<a href="#" class="item-link ' + nameColorClass(n) + '" data-item="' + n.id + '">' + nameHtml(n) + '</a> <span class="muted">ID ' + n.id + '</span>' : '';
      }).filter(Boolean);
      if (links.length) parts.push('<div class="nx-line"><span class="nx-label">Nx版:</span> ' + links.join(' ／ ') + '</div>');
      var firstNx = state.byId[nxIds[0]];
      if (firstNx) actions.push('<button type="button" class="btn-compare" data-cmp-base="' + it.id + '" data-cmp-nx="' + firstNx.id + '">Nx版と並べて比較</button>');
    }
    var diff = (withDiff !== false && it.nxBase != null) ? nxDiffHtml(it) : '';
    if (!parts.length && !diff) return '';
    return '<div class="nx-box">' + parts.join('') + (actions.length ? '<div class="nx-actions">' + actions.join('') + '</div>' : '') + diff + '</div>';
  }

  // BFU family box: normal / [遺物] / [遺物][Nx] (51 records, 17 groups of 3)
  function bfuBoxHtml(it) {
    var ids = it.bfuVariants || [];
    if (!ids.length) return '';
    var labels = ['ノーマル', '遺物', '遺物Nx'];
    var links = [];
    ids.forEach(function (id, idx) {
      var n = state.byId[id];
      if (!n) return;
      if (n.id === it.id) {
        links.push('<span class="bfu-current">' + labels[idx] + '・表示中</span>');
      } else {
        links.push('<a href="#" class="item-link ' + nameColorClass(n) + '" data-item="' + n.id + '">' + nameHtml(n) + '</a>');
      }
    });
    if (!links.length) return '';
    return '<div class="nx-box bfu-box"><div class="nx-line"><span class="nx-label">BFU 3種:</span> ' + links.join(' ／ ') + '</div>' +
      '<div class="nx-actions"><button type="button" class="btn-compare" data-bfu3="' + ids[0] + '">ノーマル・遺物・Nxを並べて比較</button></div></div>';
  }

  function familyBoxHtml(it, withDiff) {
    if (it.bfuVariants && it.bfuVariants.length) return bfuBoxHtml(it);
    return nxBoxHtml(it, withDiff);
  }

  // ---------------- rendering ----------------
  // ID の横に並べる補足情報（サイト側で追加したドロップ情報）。
  // 要求Lv・種別・性別などゲーム内ツールチップにもある項目は通常のセクション／バッジで表示する。
  function metaLineHtml(it, other, side) {
    function val(text, changed) {
      if (!other || !changed) return esc(text);
      return '<span class="' + (side === 'nx' ? 'cmp-add-t' : 'cmp-del-t') + '">' + esc(text) + '</span>';
    }
    var parts = ['<span>ID ' + it.id + '</span>'];
    var dropDiff = !!other && (it.drop || 0) !== (other.drop || 0);
    var dcDiff = !!other && (it.dropCoef || 0) !== (other.dropCoef || 0);
    var cosDiff = !!other && it.costumeId !== other.costumeId;
    parts.push('<span>DropLv ' + val(dropLabel(it.drop), dropDiff) + '</span>');
    parts.push('<span>ドロップ係数 ' + val(String(it.dropCoef || 0), dcDiff) + '</span>');
    if (it.costumeId != null || (other && other.costumeId != null)) {
      parts.push('<span>コスチュームID ' + val(it.costumeId == null ? '—' : String(it.costumeId), cosDiff) + '</span>');
    }
    return parts.join('<span class="meta-sep">・</span>');
  }

  function sectionTitleHtml(title) {
    // RSCopy 2.4 generates tooltip section headings as "<c:LTCYAN><%s><n>".
    return '&lt;' + esc(title) + '&gt;';
  }

  function sectionLineHtml(it, secIndex, lineIndex, title, line) {
    var colored = it && it.colored;
    var raw = colored ? colored[secIndex + ':' + lineIndex] : null;
    return richTextHtml(raw != null ? raw : line, title, raw != null);
  }

  function sectionHtml(sec, it, si) {
    var title = sec[0], lines = sec[1] || [];
    var lis = lines.map(function (l, li) {
      return '<li>' + sectionLineHtml(it, si, li, title, l) + '</li>';
    }).join('');
    return '<div class="detail-sec"><div class="sec-title">' + sectionTitleHtml(title) + '</div><ul>' + lis + '</ul></div>';
  }

  function detailHtml(it, opts) {
    var head = '<div class="detail-head">' + iconHtml(it.icon, 2, it) +
      '<div class="detail-title">' +
      '<div class="d-name ' + nameColorClass(it) + '">' + nameHtml(it) + badgesHtml(it) + '</div>' +
      '<div class="d-badges">' + genderBadge(it.gender) + '<span class="type-tag">' + esc(it._type) + '</span></div>' +
      '<div class="d-meta">' + metaLineHtml(it) + '</div>' +
      '</div></div>';
    var secs = (it.sections || []).map(function (s, i) { return sectionHtml(s, it, i); }).join('');
    return head + familyBoxHtml(it, true) + '<div class="detail-grid">' + secs + '</div>' + limitBadgesBar(it);
  }

  // Hint text with clickable requirement-level links (e.g. 非規格: 1250 / 1500 / 1750).
  function quickHintHtml(hint, links) {
    var html = esc(hint);
    var isUmu = state.quick === 'lv775';
    (links || []).forEach(function (n) {
      var active = isUmu ? !!state.umu : (state.quick === 'hikikaku' && state.hreq != null && Number(state.hreq) === Number(n));
      var tip = isUmu ? '775UMUのみ表示（DXU・ドロップ無しを除外）' : ('非規格かつ要求Lv ' + n + ' で絞り込む');
      var label = isUmu ? ('DropLv' + n) : String(n);
      var btn = '<button type="button" class="hint-link' + (active ? ' active' : '') + '" data-req="' + n + '"' +
        ' title="' + tip + (active ? '（クリックで解除）' : '') + '">' + esc(label) + '</button>';
      var re = isUmu
        ? new RegExp('(^|[^0-9A-Za-z])DropLv' + n + '(?=$|[^0-9A-Za-z])')
        : new RegExp('(^|[^0-9A-Za-z])' + n + '(?=$|[^0-9A-Za-z])');
      html = html.replace(re, function (m, pre) { return pre + btn; });
    });
    return html;
  }

  function updateQuickHint() {
    var el = $('quickHint');
    if (!el) return;
    var hint = '', links = null;
    if (state.quick) {
      var qf = (META.quickFilters || []).filter(function (f) { return f.id === state.quick; })[0];
      if (qf && qf.hint) { hint = qf.hint; links = qf.reqLinks || qf.dropLinks || null; }
    }
    if (hint) {
      el.innerHTML = links ? quickHintHtml(hint, links) : esc(hint);
      el.hidden = false;
    } else {
      el.innerHTML = '';
      el.hidden = true;
    }
  }

  // Shown in both list and card views when the filters match 0 items.
  function updateEmptyMessage(total) {
    var box = $('emptyMessage');
    if (!box) return;
    if (total !== 0) { box.hidden = true; box.innerHTML = ''; return; }
    var quickLabel = '';
    if (state.quick) {
      var qf = (META.quickFilters || []).filter(function (f) { return f.id === state.quick; })[0];
      quickLabel = qf ? qf.label : state.quick;
    }
    var hasQuick = !!state.quick;
    var hreqDesc = (state.quick === 'hikikaku' && state.hreq != null) ? ('要求Lv=' + state.hreq) : null;
    var umuDesc = (state.quick === 'lv775' && state.umu) ? 'DropLv=775' : null;
    var manual = (state.filterDesc || []).filter(function (d) {
      return d.indexOf('クイック=') !== 0 && d !== hreqDesc && d !== umuDesc;
    });
    var hasManual = $('qFull').value.trim() !== '' || $('qType').value !== '' || $('qJob').value !== '' ||
      $('qGender').value !== '' || $('qReq').value.trim() !== '' || $('qDrop').value.trim() !== '' ||
      $('qExcludeQuest').checked || !!state.limit;
    var html = '<div class="empty-title">該当するアイテムがありません。</div>';
    if (hasQuick && hasManual) {
      html += '<div class="empty-note">クイック絞り込み「' + esc(quickLabel) + '」と手動フィルタ（' + esc(manual.join(' ／ ')) +
        '）は AND で併用されます。下のボタンで片方ずつ解除できます。</div>';
    } else if (hasManual) {
      html += '<div class="empty-note">絞り込み条件: ' + esc(manual.join(' ／ ')) + '</div>';
    } else if (hasQuick) {
      html += '<div class="empty-note">クイック絞り込み「' + esc(quickLabel) + '」に一致するアイテムがありません。</div>';
    }
    var actions = [];
    if (hasQuick && hasManual) {
      actions.push('<button type="button" class="empty-clear" data-empty-action="quick">クイックのみ解除</button>');
      actions.push('<button type="button" class="empty-clear" data-empty-action="manual">詳細条件のみ解除</button>');
      actions.push('<button type="button" class="empty-clear primary" data-empty-action="all">すべて解除</button>');
    } else if (hasQuick) {
      actions.push('<button type="button" class="empty-clear primary" data-empty-action="quick">クイックを解除</button>');
    } else if (hasManual) {
      actions.push('<button type="button" class="empty-clear primary" data-empty-action="manual">詳細条件を解除</button>');
    }
    if (actions.length) html += '<div class="empty-actions">' + actions.join('') + '</div>';
    box.innerHTML = html;
    box.hidden = false;
    Array.prototype.forEach.call(box.querySelectorAll('[data-empty-action]'), function (b) {
      b.addEventListener('click', function () {
        var act = b.getAttribute('data-empty-action');
        if (act === 'quick') clearQuickFilter();
        else if (act === 'manual') clearManualFilters();
        else resetFilters();
      });
    });
  }

  function render() {
    var total = state.filtered.length;
    var size = state.pageSize;
    var pages = Math.max(1, Math.ceil(total / size));
    if (state.page > pages) state.page = pages;
    var start = (state.page - 1) * size;
    var pageData = state.filtered.slice(start, start + size);

    var fdesc = (state.filterDesc && state.filterDesc.length)
      ? '<span class="stats-filter">絞り込み: ' + esc(state.filterDesc.join(' ／ ')) + '</span>'
      : '';
    $('itemStats').innerHTML = '表示中: <b>' + total.toLocaleString() + '</b> / 全 <b>' + state.items.length.toLocaleString() + '</b> 件' +
      '　（' + state.page + ' / ' + pages + ' ページ）' + fdesc;
    updateQuickHint();
    syncLegendButtons();
    updateEmptyMessage(total);
    var isEmpty = total === 0;

    if (state.view === 'list') {
      $('listView').style.display = isEmpty ? 'none' : '';
      var html = pageData.map(function (it) {
        return '<tr class="item-row" data-id="' + it.id + '">' +
          '<td class="col-id">' + it.id + '</td>' +
          '<td class="name-cell"><div class="name-line"><span class="caret">▸</span>' + iconHtml(it.icon, 1, it) + '<span class="name-text">' + esc(it.name) + '</span>' + badgesHtml(it) + '</div>' + limitBadgesBar(it) + '</td>' +
          '<td class="col-type"><span class="type-tag">' + esc(it._type) + '</span></td>' +
          '<td class="col-gender">' + genderBadge(it.gender) + '</td>' +
          '<td class="col-num">' + (it.req || '-') + '</td>' +
          '<td class="col-num">' + dropLabel(it.drop) + '</td>' +
          '</tr>' +
          '<tr class="detail-row" data-detail="' + it.id + '"><td colspan="6"><div class="detail-box"></div></td></tr>';
      }).join('');
      $('tableBody').innerHTML = html;
      syncBadges();
    } else {
      $('cardView').style.display = isEmpty ? 'none' : 'grid';
      $('cardView').innerHTML = pageData.map(function (it) {
        var textOnly = (it.sections || []).map(function (s, i) { return sectionHtml(s, it, i); }).join('');
        return '<div class="item-card">' +
          '<div class="c-head">' + iconHtml(it.icon, 2, it) +
          '<div class="c-headtext"><div class="c-title ' + nameColorClass(it) + '">' + nameHtml(it) + badgesHtml(it) + '</div>' +
          '<div class="c-badges">' + genderBadge(it.gender) + '<span class="c-type">' + esc(it._type) + '</span></div></div></div>' +
          '<div class="c-sub">' + metaLineHtml(it) + '</div>' +
          familyBoxHtml(it, false) +
          '<div class="c-sections">' + textOnly + '</div>' +
          limitBadgesBar(it) +
          '</div>';
      }).join('');
      syncBadges();
    }
    renderPager($('pagination'), total, state.page, size, function (p) { state.page = p; render(); writeUrlState(); window.scrollTo({ top: 0, behavior: 'smooth' }); });
  }

  function renderPager(nav, total, page, size, go) {
    var pages = Math.max(1, Math.ceil(total / size));
    if (pages <= 1) { nav.innerHTML = ''; return; }
    var html = '';
    html += '<button type="button" data-go="' + (page - 1) + '"' + (page <= 1 ? ' disabled' : '') + '>‹ 前へ</button>';
    var last = 0;
    for (var i = 1; i <= pages; i++) {
      if (i === 1 || i === pages || Math.abs(i - page) <= 2) {
        if (last && i - last > 1) html += '<span class="dots">…</span>';
        html += '<button type="button" data-go="' + i + '"' + (i === page ? ' class="active"' : '') + '>' + i + '</button>';
        last = i;
      }
    }
    html += '<button type="button" data-go="' + (page + 1) + '"' + (page >= pages ? ' disabled' : '') + '>次へ ›</button>';
    html += '<span class="page-info">' + total.toLocaleString() + ' 件 / ' + pages + ' ページ</span>';
    nav.innerHTML = html;
    Array.prototype.forEach.call(nav.querySelectorAll('button[data-go]'), function (b) {
      b.addEventListener('click', function () {
        var p = parseInt(b.getAttribute('data-go'), 10);
        if (p >= 1 && p <= pages && p !== page) go(p);
      });
    });
  }

  // ---------------- Nx comparison (base and Nx side by side) ----------------
  function diffFlags(aLines, bLines) {
    // true = the line has no counterpart on the other side
    var d = lcsDiff(aLines, bLines);
    var a = [], b = [], ia = 0, ib = 0;
    d.forEach(function (x) {
      if (x.t === '=') { a[ia++] = false; b[ib++] = false; }
      else if (x.t === '-') { a[ia++] = true; }
      else { b[ib++] = true; }
    });
    while (a.length < aLines.length) a.push(true);
    while (b.length < bLines.length) b.push(true);
    return { a: a, b: b };
  }

  function compareColumnHtml(it, other, side, flagsByTitle, titles) {
    var isNx = side === 'nx';
    var genderDiff = genderRestriction(it.gender) !== genderRestriction(other.gender);
    var gbadge = genderBadge(it.gender);
    if (genderDiff && gbadge) gbadge = '<span class="cmp-gender-diff">' + gbadge + '</span>';

    var html = '<div class="cmp-col ' + (isNx ? 'cmp-nx' : 'cmp-base') + '">' +
      '<div class="cmp-col-top"><span class="cmp-tag ' + (isNx ? 'cmp-tag-nx' : 'cmp-tag-base') + '">' + (isNx ? 'Nx版' : 'ベース') + '</span></div>' +
      '<div class="detail-head">' + iconHtml(it.icon, 2, it) +
      '<div class="detail-title"><div class="d-name ' + nameColorClass(it) + '">' + nameHtml(it) + '</div>' +
      '<div class="d-badges">' + gbadge + '<span class="type-tag">' + esc(it._type) + '</span></div>' +
      '<div class="d-meta">' + metaLineHtml(it, other, side) + '</div></div>' +
      '</div>';

    var secMap = {}, secIdx = {};
    (it.sections || []).forEach(function (s, si) { secMap[s[0]] = s[1] || []; secIdx[s[0]] = si; });
    html += '<div class="cmp-sections">';
    titles.forEach(function (t) {
      var lines = secMap[t];
      if (lines == null) {
        html += '<div class="detail-sec cmp-missing"><div class="sec-title">' + sectionTitleHtml(t) + '</div><div class="cmp-missing-text">（なし）</div></div>';
        return;
      }
      var flags = (flagsByTitle[t] || {})[side] || [];
      var lis = lines.map(function (l, i) {
        var hl = flags[i] ? (isNx ? ' class="cmp-add-li"' : ' class="cmp-del-li"') : '';
        return '<li' + hl + '>' + sectionLineHtml(it, secIdx[t], i, t, l) + '</li>';
      }).join('');
      html += '<div class="detail-sec"><div class="sec-title">' + sectionTitleHtml(t) + '</div><ul>' + lis + '</ul></div>';
    });
    html += '</div>' + limitBadgesBar(it) + '</div>';
    return html;
  }

  function compareHtml(base, nx) {
    var bm = {}, nm = {}, titles = [];
    (base.sections || []).forEach(function (s) { bm[s[0]] = s[1] || []; if (titles.indexOf(s[0]) === -1) titles.push(s[0]); });
    (nx.sections || []).forEach(function (s) { nm[s[0]] = s[1] || []; if (titles.indexOf(s[0]) === -1) titles.push(s[0]); });
    var flagsByTitle = {};
    var diffSections = [];
    titles.forEach(function (t) {
      var bl = bm[t] || [], nl = nm[t] || [];
      var f = diffFlags(bl, nl);
      flagsByTitle[t] = { base: f.a, nx: f.b };
      if (bl.join('\n') !== nl.join('\n')) diffSections.push(t);
    });

    var summary = [];
    if ((base.req || 0) !== (nx.req || 0)) summary.push('要求Lv ' + (base.req || 0) + ' → ' + (nx.req || 0));
    if ((base.drop || 0) !== (nx.drop || 0)) summary.push('DropLv ' + dropLabel(base.drop) + ' → ' + dropLabel(nx.drop));
    if ((base.dropCoef || 0) !== (nx.dropCoef || 0)) summary.push('ドロップ係数 ' + (base.dropCoef || 0) + ' → ' + (nx.dropCoef || 0));
    if (base.type !== nx.type) summary.push('種別 ' + base._type + ' → ' + nx._type);
    var bg = genderRestriction(base.gender), ng = genderRestriction(nx.gender);
    if (bg !== ng) summary.push('性別 ' + (bg ? genderLabel(bg) : '指定なし') + ' → ' + (ng ? genderLabel(ng) : '指定なし'));
    diffSections.forEach(function (t) { summary.push(t); });

    var variants = (base.nxIds || []).filter(function (id) { return !!state.byId[id]; });
    var selector = '';
    if (variants.length > 1) {
      selector = '<div class="cmp-variants"><span class="cmp-variants-label">比較するNx版:</span>' + variants.map(function (id) {
        var n = state.byId[id];
        return '<button type="button" class="cmp-variant' + (id === nx.id ? ' active' : '') + '" data-cmp-base="' + base.id + '" data-cmp-nx="' + n.id + '"><span class="' + nameColorClass(n) + '">' + nameHtml(n) + '</span> <span class="muted">ID ' + n.id + '</span></button>';
      }).join('') + '</div>';
    }
    // (legend is rendered in the summary bar below)
    var legend = '<span class="cmp-legend"><span class="cmp-lg cmp-lg-del">ベースだけの内容</span><span class="cmp-lg cmp-lg-add">Nx版だけの内容</span></span>';
    var sumText = summary.length
      ? summary.map(function (s) { return esc(s); }).join('<span class="cmp-sep">／</span>')
      : '差分はありません';
    var sumHtml = '<div class="cmp-summary"><span class="cmp-sum-main"><span class="cmp-sum-title">差分</span>' + sumText + '</span>' + legend + '</div>';

    return '<div class="cmp-wrap">' +
      '<div class="cmp-top"><div class="cmp-title"><span class="' + nameColorClass(base) + '">' + nameHtml(base) + '</span> <span class="cmp-vs">vs</span> <span class="' + nameColorClass(nx) + '">' + nameHtml(nx) + '</span></div>' + selector + '</div>' +
      sumHtml +
      '<div class="cmp-grid">' +
      compareColumnHtml(base, nx, 'base', flagsByTitle, titles) +
      compareColumnHtml(nx, base, 'nx', flagsByTitle, titles) +
      '</div></div>';
  }

  // ---------------- BFU 3-variant comparison (normal / relic / relic Nx) ----------------
  var CMP3_COLS = [
    { key: 'normal', label: 'ノーマル', col: 'cmp-normal', tag: 'cmp-tag-base', hl: 'cmp-del-li' },
    { key: 'relic', label: '遺物', col: 'cmp-relic', tag: 'cmp-tag-relic', hl: 'cmp-mid-li' },
    { key: 'nx', label: '遺物Nx', col: 'cmp-nx', tag: 'cmp-tag-nx', hl: 'cmp-add-li' }
  ];

  function compareColumn3Html(it, side, flagsByTitle, titles) {
    var col = CMP3_COLS.filter(function (c) { return c.key === side; })[0];
    var html = '<div class="cmp-col ' + col.col + '">' +
      '<div class="cmp-col-top"><span class="cmp-tag ' + col.tag + '">' + col.label + '</span></div>' +
      '<div class="detail-head">' + iconHtml(it.icon, 2, it) +
      '<div class="detail-title"><div class="d-name ' + nameColorClass(it) + '">' + nameHtml(it) + badgesHtml(it) + '</div>' +
      '<div class="d-badges">' + genderBadge(it.gender) + '<span class="type-tag">' + esc(it._type) + '</span></div>' +
      '<div class="d-meta">' + metaLineHtml(it) + '</div></div>' +
      '</div>';
    var secMap = {}, secIdx = {};
    (it.sections || []).forEach(function (s, si) { secMap[s[0]] = s[1] || []; secIdx[s[0]] = si; });
    html += '<div class="cmp-sections">';
    titles.forEach(function (t) {
      var lines = secMap[t];
      if (lines == null) {
        html += '<div class="detail-sec cmp-missing"><div class="sec-title">' + sectionTitleHtml(t) + '</div><div class="cmp-missing-text">（なし）</div></div>';
        return;
      }
      var flags = (flagsByTitle[t] || {})[side] || [];
      var lis = lines.map(function (l, i) {
        return '<li' + (flags[i] ? ' class="' + col.hl + '"' : '') + '>' + sectionLineHtml(it, secIdx[t], i, t, l) + '</li>';
      }).join('');
      html += '<div class="detail-sec"><div class="sec-title">' + sectionTitleHtml(t) + '</div><ul>' + lis + '</ul></div>';
    });
    html += '</div>' + limitBadgesBar(it) + '</div>';
    return html;
  }

  function pairSummary(a, b, changedSections) {
    var s = [];
    if ((a.req || 0) !== (b.req || 0)) s.push('要求Lv ' + (a.req || 0) + ' → ' + (b.req || 0));
    if ((a.drop || 0) !== (b.drop || 0)) s.push('DropLv ' + dropLabel(a.drop) + ' → ' + dropLabel(b.drop));
    if ((a.dropCoef || 0) !== (b.dropCoef || 0)) s.push('ドロップ係数 ' + (a.dropCoef || 0) + ' → ' + (b.dropCoef || 0));
    if (a.type !== b.type) s.push('種別 ' + a._type + ' → ' + b._type);
    var ag = genderRestriction(a.gender), bg = genderRestriction(b.gender);
    if (ag !== bg) s.push('性別 ' + (ag ? genderLabel(ag) : '指定なし') + ' → ' + (bg ? genderLabel(bg) : '指定なし'));
    changedSections.forEach(function (t) { s.push(t); });
    return s;
  }

  function compareThreeHtml(normal, relic, nx) {
    var levels = [normal, relic, nx];
    var titles = [];
    levels.forEach(function (it) {
      (it.sections || []).forEach(function (s) { if (titles.indexOf(s[0]) === -1) titles.push(s[0]); });
    });
    var maps = levels.map(function (it) {
      var m = {};
      (it.sections || []).forEach(function (s) { m[s[0]] = s[1] || []; });
      return m;
    });
    var flagsByTitle = {};
    var changedNR = [], changedRX = [];
    titles.forEach(function (t) {
      var n = maps[0][t] || [], r = maps[1][t] || [], x = maps[2][t] || [];
      var fNR = diffFlags(n, r);
      var fRX = diffFlags(r, x);
      var rflags = [];
      for (var i = 0; i < r.length; i++) rflags[i] = !!(fNR.b[i] || fRX.a[i]);
      flagsByTitle[t] = { normal: fNR.a, relic: rflags, nx: fRX.b };
      if (n.join('\n') !== r.join('\n')) changedNR.push(t);
      if (r.join('\n') !== x.join('\n')) changedRX.push(t);
    });
    var sumNR = pairSummary(normal, relic, changedNR);
    var sumRX = pairSummary(relic, nx, changedRX);
    function sumLine(label, arr, extraCls) {
      return '<div class="cmp-sum-main"><span class="cmp-sum-title' + (extraCls || '') + '">' + label + '</span>' +
        (arr.length ? arr.map(function (x) { return esc(x); }).join('<span class="cmp-sep">／</span>') : '差分はありません') + '</div>';
    }
    var legend = '<span class="cmp-legend"><span class="cmp-lg cmp-lg-del">ノーマルだけ</span><span class="cmp-lg cmp-lg-mid">遺物が異なる</span><span class="cmp-lg cmp-lg-add">遺物Nxだけ</span></span>';
    var sumHtml = '<div class="cmp-summary cmp-summary-3">' +
      sumLine('ノーマル→遺物', sumNR, '') +
      sumLine('遺物→遺物Nx', sumRX, ' cmp-sum-title-nx') +
      legend + '</div>';

    return '<div class="cmp-wrap cmp-wrap-3">' +
      '<div class="cmp-top"><div class="cmp-title"><span class="' + nameColorClass(normal) + '">' + nameHtml(normal) + '</span> <span class="cmp-vs">BFU 3種比較</span></div></div>' +
      sumHtml +
      '<div class="cmp-grid cmp-grid-3">' +
      compareColumn3Html(normal, 'normal', flagsByTitle, titles) +
      compareColumn3Html(relic, 'relic', flagsByTitle, titles) +
      compareColumn3Html(nx, 'nx', flagsByTitle, titles) +
      '</div></div>';
  }

  // ---------------- item detail modal (single / Nx comparison / BFU 3-way) ----------------
  function openCompare(baseId, nxId) {
    var base = state.byId[baseId], nx = state.byId[nxId];
    if (!base || !nx) return;
    var modal = $('itemModal');
    var body = modal.querySelector('.modal-body');
    body.innerHTML = compareHtml(base, nx);
    syncBadges();
    modal.classList.remove('compare3');
    modal.classList.add('compare');
    modal.hidden = false;
    document.body.classList.add('modal-open');
    body.scrollTop = 0;
    state.modalId = nxId;
    state.compare = { baseId: baseId, nxId: nxId };
    state.bfuCompare = null;
    writeUrlState();
  }

  function openBfuCompare(id) {
    var it = state.byId[id];
    if (!it || !it.bfuVariants) return;
    var ids = it.bfuVariants;
    var normal = state.byId[ids[0]], relic = state.byId[ids[1]], nx = state.byId[ids[2]];
    if (!normal || !relic || !nx) return;
    var modal = $('itemModal');
    var body = modal.querySelector('.modal-body');
    body.innerHTML = compareThreeHtml(normal, relic, nx);
    syncBadges();
    modal.classList.add('compare', 'compare3');
    modal.hidden = false;
    document.body.classList.add('modal-open');
    body.scrollTop = 0;
    state.modalId = ids[0];
    state.compare = null;
    state.bfuCompare = ids[0];
    writeUrlState();
  }

  function openItemModal(id, otherNxId) {
    var it = state.byId[id];
    if (!it) return;
    // BFU (normal / relic / relic Nx) -> show all 3 variants side by side
    if (it.bfuVariants && it.bfuVariants.length) { openBfuCompare(it.bfuVariants[0]); return; }
    // Nx item -> compare with its base
    if (it.nxBase != null && state.byId[it.nxBase]) { openCompare(it.nxBase, id); return; }
    // base item with Nx versions -> compare with the Nx version (prefer the one we came from)
    if (it.nxIds && it.nxIds.length) {
      var pick = (otherNxId != null && it.nxIds.indexOf(otherNxId) !== -1) ? otherNxId : it.nxIds[0];
      if (state.byId[pick]) { openCompare(it.id, pick); return; }
    }
    var modal = $('itemModal');
    var body = modal.querySelector('.modal-body');
    body.innerHTML = detailHtml(it, { modal: true });
    syncBadges();
    modal.classList.remove('compare', 'compare3');
    modal.hidden = false;
    document.body.classList.add('modal-open');
    body.scrollTop = 0;
    state.modalId = id;
    state.compare = null;
    state.bfuCompare = null;
    writeUrlState();
  }

  function closeItemModal() {
    var modal = $('itemModal');
    if (modal.hidden) return;
    modal.hidden = true;
    modal.classList.remove('compare', 'compare3');
    document.body.classList.remove('modal-open');
    state.modalId = null;
    state.compare = null;
    state.bfuCompare = null;
    writeUrlState();
  }

  function bindModalEvents() {
    document.addEventListener('click', function (e) {
      if (!e.target.closest) return;
      var bfu = e.target.closest('button[data-bfu3]');
      if (bfu) {
        e.preventDefault();
        openBfuCompare(parseInt(bfu.getAttribute('data-bfu3'), 10));
        return;
      }
      var cmp = e.target.closest('button.btn-compare, button[data-cmp-nx]');
      if (cmp) {
        e.preventDefault();
        openCompare(parseInt(cmp.getAttribute('data-cmp-base'), 10), parseInt(cmp.getAttribute('data-cmp-nx'), 10));
        return;
      }
      var a = e.target.closest('a.item-link');
      if (a) {
        e.preventDefault();
        var nxHint = a.getAttribute('data-nx');
        openItemModal(parseInt(a.getAttribute('data-item'), 10), nxHint ? parseInt(nxHint, 10) : null);
        return;
      }
      var c = e.target.closest('[data-close]');
      if (c) closeItemModal();
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && !$('itemModal').hidden) closeItemModal();
    });
  }

  // ---------------- clipboard ----------------
  function copyText(text, btn, doneLabel) {
    function ok() {
      if (!btn) return;
      var old = btn.textContent;
      btn.textContent = doneLabel || 'コピー完了!';
      setTimeout(function () { btn.textContent = old; }, 1600);
    }
    function fallback() {
      var ta = document.createElement('textarea');
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      var done = false;
      try { done = document.execCommand('copy'); } catch (e) { done = false; }
      document.body.removeChild(ta);
      if (done) ok(); else alert('コピーに失敗しました。');
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(ok).catch(fallback);
    } else {
      fallback();
    }
  }

  function copyNames(btnId) {
    var names = state.filtered.map(function (it) { return it.name; }).join('\n');
    copyText(names, $(btnId), 'コピー完了!');
  }

  // ---------------- options tab ----------------
  function bindOpsEvents() {
    var t;
    $('opsSearch').addEventListener('input', function () { clearTimeout(t); t = setTimeout(runOpsFilter, 120); });
    $('btnOpsTable').addEventListener('click', function () { setOpsView('table'); });
    $('btnOpsName').addEventListener('click', function () { setOpsView('name'); });
    $('btnOpsCopy').addEventListener('click', function () {
      copyText(opsState.filtered.map(function (o) { return o.name; }).join('\n'), $('btnOpsCopy'), 'コピー完了!');
    });
  }

  function applyOpsViewUi(mode) {
    $('btnOpsTable').classList.toggle('active', mode === 'table');
    $('btnOpsName').classList.toggle('active', mode === 'name');
    $('opsTableView').style.display = mode === 'table' ? '' : 'none';
    $('opsNameListView').hidden = mode !== 'name';
  }

  function setOpsView(mode) {
    opsState.view = mode;
    applyOpsViewUi(mode);
    renderOps();
    writeUrlState();
  }

  function runOpsFilter() {
    var q = $('opsSearch').value.trim().toLowerCase();
    opsState.filtered = opsState.all.filter(function (o) {
      return !q || o._search.indexOf(q) !== -1;
    });
    opsState.page = 1;
    renderOps();
    writeUrlState();
  }

  function renderOps() {
    var total = opsState.filtered.length;
    var size = opsState.pageSize;
    var pages = Math.max(1, Math.ceil(total / size));
    if (opsState.page > pages) opsState.page = pages;
    var start = (opsState.page - 1) * size;
    var pageData = opsState.filtered.slice(start, start + size);
    $('opsStats').innerHTML = '表示中: <b>' + total.toLocaleString() + '</b> / 全 <b>' + opsState.all.length.toLocaleString() + '</b> 件';

    $('opsBody').innerHTML = pageData.map(function (o) {
      var tlabel = (o.typeText != null) ? String(o.typeText) : String(o.type);
      var ttip = 'タイプ ' + o.type + (o.typeRef ? '（テンプレート ' + o.typeRef + '）' : '');
      var effHtml = o.effect
        ? esc(o.effect)
        : '<span class="muted" title="RSCopy 2.4 で効果テキストを生成できません（テンプレート未収録）">—</span>';
      return '<tr>' +
        '<td class="col-id">' + o.id + '</td>' +
        '<td class="name-cell"><strong>' + esc(o.name) + '</strong></td>' +
        '<td class="ops-effect">' + effHtml + '</td>' +
        '<td class="col-num" title="' + esc(ttip) + '">' + esc(tlabel) + '</td>' +
        '<td class="col-num">' + o.code + '</td>' +
        '<td class="col-num">' + (o.price ? o.price.toLocaleString() : '-') + '</td>' +
        '</tr>';
    }).join('');

    $('opsNameListView').textContent = opsState.filtered.map(function (o) { return o.name; }).join('\n');
    renderPager($('opsPagination'), total, opsState.page, size, function (p) { opsState.page = p; renderOps(); writeUrlState(); window.scrollTo({ top: 0, behavior: 'smooth' }); });
  }

  // ---------------- boot ----------------
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
