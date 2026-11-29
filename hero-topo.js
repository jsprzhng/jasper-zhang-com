// Hero contour background: picks a random hike from topo/manifest.json, inlines its SVG
// behind the hero text, and draws it in. Any failure leaves the hero as plain text.
(function () {
    "use strict";

    var hero = document.querySelector(".hero[data-topo-manifest]");
    if (!hero || !window.fetch || !window.DOMParser) return;

    var layer = hero.querySelector(".topo");
    var tag = hero.querySelector(".topo-tag");
    var tagText = hero.querySelector(".topo-tag-text");
    var another = hero.querySelector(".topo-another");
    var marker = hero.querySelector(".topo-marker");
    var card = hero.querySelector(".topo-card");
    var cardImg = card.querySelector("img");
    var cardCap = card.querySelector("figcaption");
    var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

    var LAST_KEY = "topo:last", SESSION_KEY = "topo:drawn";
    var hikes = [], current = null, loadToken = 0, markerPoint = null;

    // ---- storage can throw (private mode, disabled cookies), so wrap every access
    function store(kind, key, value) {
        try {
            var s = window[kind];
            if (value === undefined) return s.getItem(key);
            s.setItem(key, value);
        } catch (e) { /* storage unavailable: behave as a first visit */ }
        return null;
    }

    function pick(exclude) {
        var pool = hikes.filter(function (h) { return h.slug !== exclude; });
        if (!pool.length) pool = hikes;
        return pool[Math.floor(Math.random() * pool.length)];
    }

    // ---- draw-in: delay = normalised elevation × 0.6 s, +0.25 s for minor lines
    function setDelays(svg) {
        var paths = svg.querySelectorAll("path[data-elev]");
        var lo = Infinity, hi = -Infinity;
        paths.forEach(function (p) {
            var e = +p.getAttribute("data-elev");
            if (e < lo) lo = e;
            if (e > hi) hi = e;
        });
        paths.forEach(function (p) {
            var n = hi > lo ? (p.getAttribute("data-elev") - lo) / (hi - lo) : 0;
            var d = n * 0.6 + (p.classList.contains("minor") ? 0.25 : 0);
            p.style.setProperty("--d", d.toFixed(3) + "s");
        });
    }

    function show(hike, mode) {
        var token = ++loadToken;
        return fetch(hike.svg).then(function (r) {
            if (!r.ok) throw new Error("svg " + r.status);
            return r.text();
        }).then(function (text) {
            if (token !== loadToken) return;                 // a newer request won
            var doc = new DOMParser().parseFromString(text, "image/svg+xml");
            var svg = doc.documentElement;
            if (!svg || svg.nodeName.toLowerCase() !== "svg" || doc.querySelector("parsererror")) {
                throw new Error("bad svg");
            }
            svg = document.importNode(svg, true);
            svg.setAttribute("focusable", "false");
            setDelays(svg);

            hideCard();
            layer.classList.remove("is-drawing", "is-fading");
            layer.replaceChildren(svg);
            void layer.offsetWidth;                          // restart animations on swap
            var animate = !reduceMotion.matches;
            if (animate && mode === "draw") layer.classList.add("is-drawing");
            else if (animate && mode === "fade") layer.classList.add("is-fading");

            current = hike;
            store("localStorage", LAST_KEY, hike.slug);
            tagText.textContent = hike.name + " · " + hike.coords + " · elev. " + hike.elev;
            tag.classList.toggle("is-delayed", animate && mode === "draw");
            tag.hidden = false;
            another.hidden = hikes.length < 2;
            setupMarker(svg, hike);
        });
    }

    // ---- photo marker
    function setupMarker(svg, hike) {
        var g = svg.querySelector(".photo-marker");
        markerPoint = g && hike.photo ? g : null;
        marker.hidden = !markerPoint;
        if (!markerPoint) { fitView(); return; }
        marker.setAttribute("aria-label", "Photo taken at " + hike.name);
        cardImg.alt = "Photo taken at " + hike.name;
        cardImg.removeAttribute("src");                       // set when the card first opens
        cardImg.dataset.src = hike.photo;
        // The caption links to the hike's photo gallery when it has one.
        cardCap.textContent = "";
        if (hike.gallery) {
            var a = document.createElement("a");
            a.className = "topo-card-link";
            a.href = hike.gallery;
            a.textContent = hike.name;
            var arrow = document.createElement("span");
            arrow.setAttribute("aria-hidden", "true");
            arrow.textContent = " →";
            a.appendChild(arrow);
            cardCap.appendChild(a);
        } else {
            cardCap.textContent = hike.name;
        }
        preloadPhoto(hike.photo);
        placeMarker();
    }

    // The card takes the photo's own shape (tall, wide or square) so the whole image shows.
    // Fetch it quietly once the draw-in has finished (and the browser is idle), so its size is
    // known before anyone hovers without competing with the animation.
    var photo = { url: null, w: 4, h: 3, ready: false };
    function preloadPhoto(url) {
        photo = { url: url, w: 4, h: 3, ready: false };
        var idle = window.requestIdleCallback || function (f) { return setTimeout(f, 0); };
        setTimeout(function () { idle(function () {
            if (photo.url !== url) return;
            var im = new Image();
            im.decoding = "async";
            if ("fetchPriority" in im) im.fetchPriority = "low";
            im.onload = function () {
                if (photo.url !== url || !im.naturalWidth) return;
                photo.w = im.naturalWidth; photo.h = im.naturalHeight; photo.ready = true;
                if (!card.hidden) layoutCard();
            };
            im.src = url;
        }, { timeout: 1000 }); }, 2200);
    }

    // How big can the card's image be inside a w x h box, keeping the photo's own shape?
    // `cap` is the caption's height (it wraps on narrow cards, so callers re-measure it).
    function fitIn(w, h, cap) {
        var chrome = 18;                                          // 8px padding each side + borders
        if (cap == null) cap = cardCap.offsetHeight + 6;          // caption + its top margin
        var aw = Math.min(440, w - chrome), ah = Math.min(440, h - chrome - cap);
        if (aw <= 0 || ah <= 0) return null;
        var s = Math.min(aw / photo.w, ah / photo.h);
        if (photo.ready) s = Math.min(s, 1);                      // never enlarge past the photo's own pixels
        var iw = Math.round(photo.w * s), ih = Math.round(photo.h * s);
        return { iw: iw, ih: ih, cw: iw + chrome, ch: ih + chrome + cap };
    }

    function captionHeightAt(cardWidth) {
        card.style.width = cardWidth + "px";
        return cardCap.offsetHeight + 6;
    }

    function textRect() {
        // Measure the glyphs themselves (a Range), not the element boxes: with line-height 1
        // the big serif's ascenders and descenders overhang the h1's box.
        var u = null;
        [hero.querySelector("h1"), hero.querySelector(".hero > p")].forEach(function (el) {
            var r = document.createRange();
            r.selectNodeContents(el);
            var b = r.getBoundingClientRect(), e = el.getBoundingClientRect();
            var l = Math.min(b.left, e.left), t = Math.min(b.top, e.top), rt = Math.max(b.right, e.left), bt = Math.max(b.bottom, e.bottom);
            u = u ? { left: Math.min(u.left, l), top: Math.min(u.top, t), right: Math.max(u.right, rt), bottom: Math.max(u.bottom, bt) }
                  : { left: l, top: t, right: rt, bottom: bt };
        });
        return u;
    }

    // 'slice' crops the map to the hero's shape around its centre. When that would crop the
    // photo marker away (e.g. a tall phone screen), shift the crop just enough to keep it in view.
    // Also publishes --topo-px (SVG units per CSS pixel) so line widths stay constant on screen
    // without vector-effect: non-scaling-stroke, which breaks pathLength dashes in Chrome
    // (the draw-in stopped part-way whenever the map was drawn larger than its viewBox).
    function fitView() {
        var svg = layer.querySelector("svg");
        if (!svg) return;
        if (!svg.dataset.vb) svg.dataset.vb = svg.getAttribute("viewBox");
        var vb = svg.dataset.vb.split(/[\s,]+/).map(Number), W = vb[2], H = vb[3];
        var cw = layer.clientWidth, ch = layer.clientHeight;
        if (!cw || !ch) return;
        var s = Math.max(cw / W, ch / H), vw = cw / s, vh = ch / s;
        layer.style.setProperty("--topo-px", (1 / s).toFixed(4));
        var g = markerPoint && markerPoint.getAttribute("transform");
        var m = g && /translate\(\s*([-\d.]+)[\s,]+([-\d.]+)/.exec(g);
        if (!m) { svg.setAttribute("viewBox", svg.dataset.vb); return; }
        var x0 = (W - vw) / 2, y0 = (H - vh) / 2, mx = +m[1], my = +m[2];
        var mxm = vw * 0.12, mym = vh * 0.15;
        if (mx < x0 + mxm) x0 = mx - mxm;
        if (mx > x0 + vw - mxm) x0 = mx - vw + mxm;
        if (my < y0 + mym) y0 = my - mym;
        if (my > y0 + vh - mym) y0 = my - vh + mym;
        x0 = Math.max(0, Math.min(x0, W - vw));
        y0 = Math.max(0, Math.min(y0, H - vh));
        svg.setAttribute("viewBox", [x0, y0, vw, vh].map(function (v) { return +v.toFixed(1); }).join(" "));
    }

    function placeMarker() {
        fitView();
        if (!markerPoint) return;
        var h = hero.getBoundingClientRect();
        var m = markerPoint.getBoundingClientRect();         // the SVG circle, wherever 'slice' put it
        var x = m.left + m.width / 2, y = m.top + m.height / 2;
        var t = textRect(), pad = 20;
        var offscreen = x < h.left + 16 || x > h.right - 16 || y < h.top + 16 || y > h.bottom - 56;
        var underText = x > t.left - pad && x < t.right + pad && y > t.top - pad && y < t.bottom + pad;
        marker.hidden = offscreen || underText;
        // snap to whole device pixels so the pulse ring isn't resampled between pixels
        var dpr = window.devicePixelRatio || 1;
        var px = function (v) { return Math.round(v * dpr) / dpr; };
        marker.style.transform = "translate(" + px(x - h.left) + "px," + px(y - h.top) + "px)";
        if (!card.hidden) layoutCard();
    }

    // Lay the card out next to the marker, never covering it.
    // Landscape screens (laptops, monitors): use the clear space right of, above or below the
    // name + tagline, split around the marker, whichever shows the photo biggest; only fall back
    // to overlapping the text if none can show it at a usable size.
    // Portrait screens (phones, upright tablets): the text spans the width, so text-free space
    // is far from the marker. There the card opens right beside the marker, like on a monitor,
    // and may cover the name while it's open.
    var portrait = window.matchMedia("(max-width: 700px), (max-aspect-ratio: 1/1)");
    function layoutCard() {
        var h = hero.getBoundingClientRect(), t = textRect(), m = marker.getBoundingClientRect();
        var E = 12, P = 12, G = 10, MIN = 110;
        var R = Math.min(h.right, document.documentElement.clientWidth) - E;
        var hero_ = { l: h.left + E, t: h.top + E, r: R, b: h.bottom - E };
        var clear = [
            { l: t.right + P, t: hero_.t, r: R, b: hero_.b },                 // right of the text
            { l: hero_.l, t: hero_.t, r: R, b: t.top - P },                   // above it
            { l: hero_.l, t: t.bottom + P, r: R, b: hero_.b }                 // below it
        ];
        function aroundMarker(rg) {                                         // pieces of rg that avoid the marker
            var out = [];
            var hitsMarker = rg.l < m.right + G && rg.r > m.left - G && rg.t < m.bottom + G && rg.b > m.top - G;
            if (!hitsMarker) return [rg];
            out.push({ l: Math.max(rg.l, m.right + G), t: rg.t, r: rg.r, b: rg.b });   // right of marker
            out.push({ l: rg.l, t: rg.t, r: Math.min(rg.r, m.left - G), b: rg.b });    // left of marker
            out.push({ l: rg.l, t: Math.max(rg.t, m.bottom + G), r: rg.r, b: rg.b });  // below marker
            out.push({ l: rg.l, t: rg.t, r: rg.r, b: Math.min(rg.b, m.top - G) });     // above marker
            return out;
        }
        function pick(regions, minSide) {
            var best = null;
            regions.forEach(function (big) {
                aroundMarker(big).forEach(function (rg) {
                    if (rg.r - rg.l < 60 || rg.b - rg.t < 60) return;
                    var f = fitIn(rg.r - rg.l, rg.b - rg.t);
                    if (f && Math.min(f.iw, f.ih) >= minSide && (!best || f.iw * f.ih > best.f.iw * best.f.ih)) best = { rg: rg, f: f };
                });
            });
            return best;
        }
        var best = (portrait.matches ? null : pick(clear, MIN)) || pick([hero_], 0);
        if (!best) return;
        var rg = best.rg, f = best.f;
        // the caption may wrap at this width: re-measure it and refit until the size settles
        for (var k = 0; k < 3; k++) {
            var f2 = fitIn(rg.r - rg.l, rg.b - rg.t, captionHeightAt(f.cw));
            if (!f2 || (f2.iw === f.iw && f2.ih === f.ih)) break;
            f = f2;
        }
        cardImg.style.width = f.iw + "px";
        cardImg.style.height = f.ih + "px";
        card.style.width = f.cw + "px";
        var cw = f.cw, ch = card.offsetHeight || f.ch;
        // as close to the marker as the space allows
        var x = Math.max(rg.l, Math.min(m.left + m.width / 2 - cw / 2, rg.r - cw));
        var y = Math.max(rg.t, Math.min(m.top + m.height / 2 - ch / 2, rg.b - ch));
        card.style.transform = "translate(" + Math.round(x - h.left) + "px," + Math.round(y - h.top) + "px)";
    }

    function showCard() {
        if (!card.hidden) return;
        if (cardImg.dataset.src && !cardImg.getAttribute("src")) {
            cardImg.src = cardImg.dataset.src;
            if (!photo.ready) {                                   // opened before the preload finished
                cardImg.onload = function () {
                    if (!cardImg.naturalWidth || cardImg.getAttribute("src") !== photo.url) return;
                    photo.w = cardImg.naturalWidth; photo.h = cardImg.naturalHeight; photo.ready = true;
                    if (!card.hidden) layoutCard();
                };
            }
        }
        card.hidden = false;
        marker.setAttribute("aria-expanded", "true");
        layoutCard();
    }

    function hideCard() {
        openedByHover = false;
        if (card.hidden) return;
        card.hidden = true;
        marker.setAttribute("aria-expanded", "false");
    }

    var hoverTimer = 0, openedByHover = false;
    function isMouse(e) { return e.pointerType === "mouse"; }
    marker.addEventListener("pointerenter", function (e) {
        if (!isMouse(e)) return;
        clearTimeout(hoverTimer);
        if (card.hidden) { showCard(); openedByHover = true; }
    });
    marker.addEventListener("pointerleave", function (e) { if (isMouse(e)) hoverTimer = setTimeout(hideCard, 150); });
    card.addEventListener("pointerenter", function (e) { if (isMouse(e)) clearTimeout(hoverTimer); });
    card.addEventListener("pointerleave", function (e) { if (isMouse(e)) hoverTimer = setTimeout(hideCard, 150); });
    // Tap / click / Enter toggles; but a click on a card that hover just opened keeps it open.
    marker.addEventListener("click", function () {
        if (openedByHover) { openedByHover = false; return; }
        card.hidden ? showCard() : hideCard();
    });
    marker.addEventListener("focus", function () { if (marker.matches(":focus-visible")) showCard(); });
    marker.addEventListener("blur", function () { setTimeout(function () {
        if (!card.contains(document.activeElement) && document.activeElement !== marker) hideCard();
    }, 0); });
    // Keyboard: focus can move from the marker into the card (its gallery link); close the card
    // once focus leaves both.
    card.addEventListener("focusout", function () { setTimeout(function () {
        var a = document.activeElement;
        if (!card.contains(a) && a !== marker) hideCard();
    }, 0); });
    document.addEventListener("keydown", function (e) {
        if (e.key === "Escape" && !card.hidden) { hideCard(); marker.focus({ preventScroll: true }); }
    });
    document.addEventListener("pointerdown", function (e) {
        if (!card.hidden && !card.contains(e.target) && !marker.contains(e.target)) hideCard();
    });

    another.addEventListener("click", function () {
        if (hikes.length < 2) return;
        show(pick(current && current.slug), "draw").catch(function () { /* keep the current map */ });
    });

    // Re-place the marker when the hero OR the text changes size. The text also changes when
    // the web font finishes loading (the fallback serif is wider), which used to leave the
    // marker hidden as "under the text" on short screens like phones held sideways.
    if (window.ResizeObserver) {
        var ro = new ResizeObserver(placeMarker);
        ro.observe(hero);
        ro.observe(hero.querySelector("h1"));
        ro.observe(hero.querySelector(".hero > p"));
    } else {
        window.addEventListener("resize", placeMarker);
    }
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(placeMarker);

    // ---- start
    fetch(hero.getAttribute("data-topo-manifest")).then(function (r) {
        if (!r.ok) throw new Error("manifest " + r.status);
        return r.json();
    }).then(function (list) {
        hikes = (Array.isArray(list) ? list : []).filter(function (h) { return h && h.slug && h.svg; });
        if (!hikes.length) return;
        var firstInSession = store("sessionStorage", SESSION_KEY) !== "1";
        store("sessionStorage", SESSION_KEY, "1");
        return show(pick(store("localStorage", LAST_KEY)), firstInSession ? "draw" : "fade");
    }).catch(function () {
        layer.replaceChildren();       // fail quietly: the hero is fine without a background
        tag.hidden = true;
        marker.hidden = true;
    });
})();
