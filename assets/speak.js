/* Reading the lesson aloud, with the browser's own speech (no server, nothing sent anywhere).
 *
 * A button in the unit's bar starts at the first paragraph on screen. While it reads, a small bar
 * at the foot of the page pauses, steps a paragraph back or forward, changes the speed and the
 * voice, and a click on any paragraph jumps there. The paragraph being read is marked and kept
 * in view. Read in order: the unit's title and goal, the thread, each card (title, essence,
 * explanation, analogy, implication) and the recap. Code, tables, drawings and closed folds are
 * left out; open a fold and it is read with the rest.
 *
 * The voice is the device's: it differs from phone to computer, and a browser without speech
 * gets no button. Speed and voice are remembered in this browser.
 */
(function () {
    'use strict';
    var synth = window.speechSynthesis, nav = document.querySelector('.unit-nav'), page = document.querySelector('.item-page');
    // The browser's speech belongs to the whole browser, not to a page: what the page before was saying goes on
    // unless someone stops it. Every page that loads this file stops it, whether or not it has anything to read.
    if (synth) { try { synth.cancel(); } catch (e) { /* no speech after all */ } }
    if (!synth || !window.SpeechSynthesisUtterance || !nav || !page) return;
    var root = document.documentElement;
    var EN = /^en/i.test(root.getAttribute('lang') || '') || root.getAttribute('data-edition') === 'en';
    var T = EN
        ? { read: 'Read aloud', stop: 'Stop reading', title: 'Read this unit aloud, from the first paragraph on screen', pause: 'Pause', play: 'Go on',
            here: 'Read aloud from this card', hint: 'Tap any paragraph to read from there', prev: 'Previous paragraph', next: 'Next paragraph', speed: 'Speed', voice: 'Voice', close: 'Stop', none: 'This device has no voice for this language.', end: 'End of the unit.' }
        : { read: '朗读', stop: '停止朗读', title: '朗读这一单元，从屏幕上的第一段开始', pause: '暂停', play: '继续',
            here: '从这一条开始朗读', hint: '点任何一段，从那里接着读', prev: '上一段', next: '下一段', speed: '语速', voice: '声音', close: '停止', none: '这台设备没有这种语言的朗读声音。', end: '这一单元读完了。' };
    var LANG = EN ? 'en' : 'zh', RATES = [0.8, 1, 1.2, 1.5, 1.8];
    var SELECTOR = 'h1, .goal, .story p, .story li, .i-lead, .icard h3, .i-essence, .i-detail p, .i-detail li, .i-detail h4, '
                 + '.i-analogy, .i-impl, .recap p, .recap li';
    var SAID = EN ? [[/\s*→\s*/g, ', then '], [/×/g, ' times '], [/÷/g, ' divided by '], [/−∞/g, 'minus infinity'], [/≈/g, ' about '], [/≤/g, ' at most '], [/≥/g, ' at least ']]
                  : [[/\s*→\s*/g, '，然后'], [/×/g, '乘'], [/÷/g, '除以'], [/−∞/g, '负无穷'], [/≈/g, '约等于'], [/≤/g, '小于等于'], [/≥/g, '大于等于']];

    function get(key, fallback) { try { return localStorage.getItem(key) || fallback; } catch (e) { return fallback; } }
    function put(key, value) { try { localStorage.setItem(key, value); } catch (e) { /* private window */ } }

    var blocks = [], at = -1, pieces = [], piece = 0, playing = false, paused = false, token = 0;
    var rate = parseFloat(get('ka-speak-rate', '1')) || 1, voiceName = get('ka-speak-voice-' + LANG, '');
    var button = null, bar = null, playBtn = null, voiceSel = null;

    function readable(el) {
        if (!el.offsetParent && el.tagName !== 'H1') return false;                    // hidden, or inside a closed fold
        if (el.closest('pre, table, figure, .demo, form, .icard-edit, details:not([open]), .i-anchors, .i-builds')) return false;
        if (el.tagName === 'P' && el.parentNode.tagName === 'LI' && el.closest('.i-detail, .story, .recap')) return false;       // its list item is read as a whole
        return !!text(el);
    }
    function text(el) {
        var copy = el.cloneNode(true);
        Array.prototype.forEach.call(copy.querySelectorAll('pre, table, figure, sup, button, .i-num, .i-level, .origin, .pill, ul, ol'), function (n) { n.remove(); });
        if (el.tagName === 'H1') Array.prototype.forEach.call(copy.querySelectorAll('span'), function (n) { n.textContent += EN ? '. ' : '。'; });
        var s = (copy.textContent || '').replace(/\s+/g, ' ').trim();
        SAID.forEach(function (pair) { s = s.replace(pair[0], pair[1]); });
        return s;
    }
    function collect() { blocks = Array.prototype.filter.call(page.querySelectorAll(SELECTOR), readable); }

    // A long paragraph is said sentence by sentence: some browsers cut an utterance off after about 15 seconds.
    function split(s) {
        var limit = EN ? 220 : 90, parts = [], out = [], cur = '';
        (s.match(EN ? /[^.!?]+[.!?]+["')\]]*\s*|[^.!?]+$/g : /[^。！？；]+[。！？；]+[”’）]*|[^。！？；]+$/g) || [s]).forEach(function (sentence) {
            if (sentence.length <= limit * 1.5) parts.push(sentence);
            else parts = parts.concat(sentence.match(EN ? /[^,;:]+[,;:]*\s*/g : /[^，、：]+[，、：]*/g) || [sentence]);     // a very long sentence: at its commas
        });
        parts.forEach(function (p) {
            if ((cur + p).length > limit && cur) { out.push(cur); cur = p; } else cur += p;
        });
        if (cur.trim()) out.push(cur);
        return out;
    }

    // The voices of this language, the pleasanter ones first (the same liking as the math lessons' player, mathlesson.js).
    var LIKED = EN ? [/Natasha/i, /Karen/i, /Catherine/i, /Sonia/i, /Libby/i, /Aria/i, /Jenny/i, /Samantha/i, /Zira/i, /Hazel/i, /Female/i]
                   : [/Xiaoxiao/i, /Xiaoyi/i, /Ting-?Ting/i, /Huihui/i, /Yaoyao/i, /Meijia/i, /Female|女/i];
    function rank(v) {
        var code = (v.lang || '').replace('_', '-').toLowerCase(), score = 0;
        if (code.indexOf(LANG) !== 0) return -1;
        LIKED.forEach(function (name, i) { if (name.test(v.name)) score = Math.max(score, 30 - i); });
        if (/natural|online|enhanced|premium|neural/i.test(v.name)) score += 6;
        if (code === 'en-au' || code === 'zh-cn') score += 4;
        if (code === 'en-gb') score += 2;
        return score;
    }
    function voices() {
        return synth.getVoices().filter(function (v) { return rank(v) >= 0; }).sort(function (a, b) { return rank(b) - rank(a); });
    }
    function voice() {
        var list = voices();
        return list.filter(function (v) { return v.name === voiceName; })[0] || list[0] || null;
    }
    function escAttr(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;'); }
    function fillVoices() {
        if (!voiceSel) return;
        var list = voices(), now = voice();
        voiceSel.innerHTML = list.length
            ? list.map(function (v) {
                return '<option value="' + escAttr(v.name) + '"' + (now && v.name === now.name ? ' selected' : '') + '>'
                    + escAttr(v.name.replace(/^Microsoft |^Google /, '')) + ' · ' + escAttr(v.lang) + '</option>';
            }).join('')
            : '<option>' + T.none + '</option>';
        voiceSel.disabled = list.length < 2;
    }

    function mark() {
        blocks.forEach(function (b, k) { b.classList.toggle('speaking', k === at && playing); });
        if (playing && blocks[at]) {
            var r = blocks[at].getBoundingClientRect();
            if (r.top < 70 || r.bottom > window.innerHeight - 90) blocks[at].scrollIntoView({ behavior: 'smooth', block: 'center' });
        }
    }
    function controls() {
        if (button) { button.textContent = playing ? T.stop : T.read; button.classList.toggle('on', playing); }
        if (bar) bar.classList.toggle('on', playing);
        if (playBtn) { playBtn.textContent = paused ? '▶' : '❚❚'; playBtn.title = paused ? T.play : T.pause; }
    }

    function say() {
        if (!playing) return;
        if (piece >= pieces.length) { go(at + 1); return; }
        var mine = ++token, u = new SpeechSynthesisUtterance(pieces[piece]), v = voice();
        if (v) { u.voice = v; u.lang = v.lang; } else u.lang = EN ? 'en-US' : 'zh-CN';
        u.rate = rate;
        u.onend = function () { if (mine === token && playing && !paused) { piece++; say(); } };
        u.onerror = function (e) { if (mine === token && playing && e.error !== 'interrupted' && e.error !== 'canceled') { piece++; say(); } };
        synth.speak(u);
    }
    function go(k) {
        token++;
        synth.cancel();
        collect();
        if (k >= blocks.length) { stop(); return; }
        at = Math.max(0, k);
        pieces = split(text(blocks[at]));
        piece = 0;
        paused = false;
        mark();
        controls();
        setTimeout(say, 60);                     // some browsers drop an utterance spoken right after cancel()
    }
    // Where to begin: the paragraph asked for; else the one holding the reader's selection; else the first one on screen.
    function start(from) {
        if (!voices().length && synth.getVoices().length) { window.alert(T.none); return; }
        collect();
        if (!blocks.length) return;
        var first = from ? blocks.indexOf(from) : -1, sel = window.getSelection && window.getSelection();
        if (first < 0 && sel && sel.rangeCount && String(sel).trim()) {
            for (var node = sel.getRangeAt(0).startContainer; node && node !== page && first < 0; node = node.parentNode) first = blocks.indexOf(node);
        }
        if (first < 0) {
            first = 0;
            for (var k = 0; k < blocks.length; k++) { if (blocks[k].getBoundingClientRect().bottom > 80) { first = k; break; } }
        }
        playing = true;
        build();
        go(first);
    }
    function stop() {
        token++;
        playing = paused = false;
        synth.cancel();
        mark();
        controls();
    }
    function toggle() {
        if (!playing) return;
        if (paused) { paused = false; controls(); say(); }           // say the interrupted sentence again from its start: resume() is unreliable on phones
        else { paused = true; token++; synth.cancel(); controls(); }
    }

    function build() {
        if (bar) return;
        bar = document.createElement('div');
        bar.className = 'speak-bar';
        bar.setAttribute('role', 'toolbar');
        bar.innerHTML = '<button type="button" data-do="prev" title="' + T.prev + '">⏮</button>'
            + '<button type="button" data-do="toggle" class="speak-play"></button>'
            + '<button type="button" data-do="next" title="' + T.next + '">⏭</button>'
            + '<button type="button" data-do="rate" title="' + T.speed + '"></button>'
            + '<button type="button" data-do="stop" title="' + T.close + '">✕</button>'
            + '<label class="speak-voice">' + T.voice + ' <select aria-label="' + T.voice + '"></select></label>'
            + '<span class="speak-hint">' + T.hint + '</span>';
        document.body.appendChild(bar);
        playBtn = bar.querySelector('.speak-play');
        voiceSel = bar.querySelector('select');
        var rateBtn = bar.querySelector('[data-do=rate]');
        rateBtn.textContent = rate + '×';
        fillVoices();
        bar.addEventListener('click', function (e) {
            var act = e.target.getAttribute && e.target.getAttribute('data-do');
            if (act === 'prev') go(at - 1);
            else if (act === 'next') go(at + 1);
            else if (act === 'toggle') toggle();
            else if (act === 'stop') stop();
            else if (act === 'rate') {
                rate = RATES[(RATES.indexOf(rate) + 1) % RATES.length] || 1;
                put('ka-speak-rate', String(rate));
                rateBtn.textContent = rate + '×';
                if (playing && !paused) { token++; synth.cancel(); setTimeout(say, 60); }
            }
        });
        voiceSel.addEventListener('change', function () {
            voiceName = voiceSel.value;
            put('ka-speak-voice-' + LANG, voiceName);
            if (playing && !paused) { token++; synth.cancel(); setTimeout(say, 60); }
        });
    }

    button = document.createElement('button');
    button.type = 'button';
    button.className = 'speak-toggle';
    button.title = T.title;
    button.textContent = T.read;
    button.addEventListener('click', function () { if (playing) stop(); else start(); });

    // Every card has its own small button: read from this card on.
    Array.prototype.forEach.call(page.querySelectorAll('.icard h3'), function (h) {
        var here = document.createElement('button');
        here.type = 'button';
        here.className = 'speak-here';
        here.title = T.here;
        here.setAttribute('aria-label', T.here);
        here.innerHTML = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2 6h3l4-3v10l-4-3H2z" fill="currentColor"/><path d="M11.2 5.2a4 4 0 0 1 0 5.6M12.9 3.4a6.5 6.5 0 0 1 0 9.2" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/></svg>';
        here.addEventListener('click', function (e) { e.stopPropagation(); if (playing) { collect(); go(Math.max(0, blocks.indexOf(h))); } else start(h); });
        h.appendChild(here);
    });
    var before = nav.querySelector('.theme-toggle') || nav.querySelector('.read-toggle');
    if (before) nav.insertBefore(button, before); else nav.appendChild(button);

    // While it reads, a click on a paragraph jumps there (links, buttons and folds keep their own click).
    page.addEventListener('click', function (e) {
        if (!playing || e.target.closest('a, button, summary, input, textarea, select, .demo, figure')) return;
        if (String(window.getSelection && window.getSelection()) !== '') return;
        collect();
        for (var el = e.target; el && el !== page; el = el.parentNode) {
            var k = blocks.indexOf(el);
            if (k >= 0) { go(k); return; }
        }
    });
    if (synth.addEventListener) synth.addEventListener('voiceschanged', fillVoices);
    // Leaving the page stops the reading. Not every browser tells a page in time that it is going, so this listens
    // for each of the ways it may be told, and a click on a link that leads elsewhere stops it at once.
    function leave() { if (playing) stop(); else { token++; synth.cancel(); } }
    ['pagehide', 'beforeunload', 'unload'].forEach(function (name) { window.addEventListener(name, leave); });
    document.addEventListener('click', function (e) {
        var link = playing && e.target.closest && e.target.closest('a[href]');
        if (!link || link.target === '_blank' || e.metaKey || e.ctrlKey || e.shiftKey) return;
        var href = link.getAttribute('href') || '';
        if (href.charAt(0) !== '#' && href.indexOf('javascript:') !== 0) leave();
    }, true);
})();
